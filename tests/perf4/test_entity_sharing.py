"""perf4: entities of one device share one DeviceInfo, same-shaped entities share their ref sets.

The shared objects hold exactly what each entity used to build for itself.
"""
from __future__ import annotations

import pytest

from custom_components.unihome import entity as E


async def _home(tmp_path, tag, n=6, opts=None):
    from homeassistant.core import HomeAssistant

    from tests.ha.conftest import FakeConfigEntries, FakeHttp, Harness, light_info, load_doc, plug_info
    from unihome.core.spec import SpecLoader
    from unihome.core.types import TransportKind

    hass = HomeAssistant(str(tmp_path / tag))
    hass.config_entries = FakeConfigEntries(hass)
    hass.http = FakeHttp()
    loader = SpecLoader(None, None)
    loader.add(load_doc("light"), model="fake.light.v1")
    loader.add(load_doc("plug"), model="fake.plug.v1")
    h = Harness(hass, loader)
    devs, state = [], {}
    for i in range(n):
        did = f"9{i:05d}"
        if i % 2:
            devs.append(light_info(did=did, name=f"lamp {i}", ip=None))
            state[(did, 2, 1)], state[(did, 2, 2)] = False, 10
        else:
            devs.append(plug_info(did=did, name=f"plug {i}"))
            state[(did, 2, 1)] = False
    h.add(TransportKind.XIAOMIHUB, devs, state=state)
    h.probe_open.add(("127.0.0.1", 1883))
    entry = await h.setup(options=opts or {"link_stats": True})
    return h, entry


def _rows(h, entry):
    return {u: (e._attr_device_info, e._refs, e._sorted_refs) for u, e in h.entities(entry).items()}


async def test_shared_objects_equal_what_each_entity_built_itself(tmp_path, monkeypatch):
    h, entry = await _home(tmp_path, "new")
    new = _rows(h, entry)
    ents = h.entities(entry)
    await h.hass.config_entries.async_unload(entry.entry_id)

    with monkeypatch.context() as m:
        m.setattr(E.EntityManager, "device_info_for", lambda self, info: self.rt.device_info(info))
        m.setattr(E, "_shared_refs", lambda refs: (set(refs), refs))
        h2, entry2 = await _home(tmp_path, "old")
        old = _rows(h2, entry2)
        await h2.hass.config_entries.async_unload(entry2.entry_id)
    assert new == old and len(new) >= 6 * 3

    # the sharing is real: one DeviceInfo object per device, ref sets shared across devices
    by_dev = {}
    for e in ents.values():
        by_dev.setdefault(e.did, set()).add(id(e._attr_device_info))
    assert all(len(ids) == 1 for ids in by_dev.values())
    assert len({id(e._attr_device_info) for e in ents.values()}) == len(by_dev)
    per_key: dict[str, set[int]] = {}
    for uid, e in ents.items():
        per_key.setdefault(uid.split("_", 1)[1], set()).add(id(e._refs))
    assert all(len(ids) == 1 for ids in per_key.values())       # one ref set per entity kind, 3 devices each
    assert len(per_key) < len(ents)
    assert all(isinstance(e._refs, frozenset) for e in ents.values())


async def test_device_info_is_not_shared_outside_one_device_scope(tmp_path):
    h, entry = await _home(tmp_path, "scope", n=2)
    rt = entry.runtime_data
    info = rt.hub.device("900000")
    mgr = rt.manager
    assert mgr._dinfo is None                                   # scope closed after every add
    a, b = mgr.device_info_for(info), mgr.device_info_for(info)
    assert a == b and a is not b                                # outside a scope: a fresh dict each call
    with mgr._one_device():
        c, d = mgr.device_info_for(info), mgr.device_info_for(info)
        with mgr._one_device():                                 # nested scope joins the outer one
            assert mgr.device_info_for(info) is c
        assert c is d
    assert mgr._dinfo is None
    await h.hass.config_entries.async_unload(entry.entry_id)


def test_shared_refs_cache_returns_equal_frozenset_and_tuple():
    refs = ((2, 1), (2, 2))
    fs, tup = E._shared_refs(refs)
    assert fs == frozenset(refs) and tup == refs
    assert E._shared_refs(((2, 1), (2, 2))) is E._shared_refs(refs)
    assert E._shared_refs(()) == (frozenset(), ())


@pytest.mark.parametrize("payload,hit", [((2, 1), True), ((9, 9), False)])
async def test_push_filter_still_uses_the_ref_set(tmp_path, payload, hit):
    h, entry = await _home(tmp_path, f"push{hit}", n=2)
    ent = next(e for e in h.entities(entry).values() if (2, 1) in e._refs)
    assert (payload in ent._refs) is hit
    await h.hass.config_entries.async_unload(entry.entry_id)
