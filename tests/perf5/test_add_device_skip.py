"""perf5: a second ``EntityManager.async_add_device`` call whose inputs did not change builds nothing.

At start-up every device is added twice (the hub's device event and ``async_add_all``); the
second call used to build the whole description list again just to find every key known.
The skip must leave exactly the state the full build left, whatever changed in between.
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
    entry = await h.setup(options=opts or {})
    return h, entry


def _snap(h, entry):
    m = entry.runtime_data.manager
    return {
        "known": sorted(m.known),
        "by_device": dict(sorted(m.by_device.items())),
        "descs": {d: sorted(x.key for x in v) for d, v in sorted(m.descs.items())},
        "objects": sorted(m.objects),
        "ha": sorted(h.entities(entry)),
    }


async def _scenario(h, entry):
    """Change every input of a build in turn, adding every device after each change."""
    from tests.ha.conftest import load_doc
    from unihome.core.spec import parse_spec

    rt = entry.runtime_data
    dids = sorted(rt.hub.devices)
    out: list = [_snap(h, entry)]

    async def again(label):
        adds = [await rt.manager.async_add_device(d) for d in dids]
        out.append((label, adds, _snap(h, entry)))

    await again("repeat")
    entry.options = {**entry.options, "link_stats": True}
    await again("link_stats on")
    rt.hub.device(dids[1]).extra = {**(rt.hub.device(dids[1]).extra or {}), "rssi": -61}
    await again("rssi shows up")
    rt.hub.set_spec(dids[0], parse_spec(load_doc("light")))     # a plug gets a different spec
    await again("spec replaced")
    entry.options = {**entry.options, "hide_non_standard": False}
    await again("hide_non_standard off")
    entry.options = {**entry.options, "display": {f"{dids[2]}_x": {"binary": "text"}}}
    await again("display options")
    out.append(("rebuild", await rt._rebuild_entities(dids[3]), _snap(h, entry)))
    await again("after rebuild")
    return out


async def test_skip_leaves_exactly_the_state_of_the_full_build(tmp_path, monkeypatch):
    h, entry = await _home(tmp_path, "new")
    new = await _scenario(h, entry)
    await h.hass.config_entries.async_unload(entry.entry_id)

    with monkeypatch.context() as m:
        m.setattr(E.EntityManager, "_build_inputs", lambda self, did, info: None)    # never skip
        h2, entry2 = await _home(tmp_path, "old")
        old = await _scenario(h2, entry2)
        await h2.hass.config_entries.async_unload(entry2.entry_id)
    assert new == old
    # the scenario really added entities in the later steps, so the comparison is not empty
    sizes = [len(x[2]["known"]) for x in new[1:]]
    assert sizes[1] > sizes[0] and sizes[-1] >= sizes[1], sizes


async def test_repeat_call_does_not_build_again(tmp_path):
    h, entry = await _home(tmp_path, "calls")
    rt = entry.runtime_data
    calls = []
    real = rt.hub.entities

    async def counted(did):
        calls.append(did)
        return await real(did)

    rt.hub.entities = counted
    dids = sorted(rt.hub.devices)
    assert [await rt.manager.async_add_device(d) for d in dids] == [0] * len(dids)
    assert calls == []                                    # nothing built
    entry.options = {**entry.options, "link_stats": True}
    assert all([await rt.manager.async_add_device(d) > 0 for d in dids])
    assert sorted(calls) == dids                          # a changed input builds once each
    calls.clear()
    assert [await rt.manager.async_add_device(d) for d in dids] == [0] * len(dids)
    assert calls == []
    rt.manager.forget(dids[0])                            # forgotten devices build again
    assert await rt.manager.async_add_device(dids[0]) > 0 and calls == [dids[0]]
    await h.hass.config_entries.async_unload(entry.entry_id)


async def test_device_without_spec_is_retried(tmp_path):
    """No spec yet: the diagnostic entity is added, and the call that follows the spec still builds."""
    h, entry = await _home(tmp_path, "nospec")
    rt = entry.runtime_data
    did = sorted(rt.hub.devices)[0]
    rt.manager.forget(did)
    spec = rt.hub.spec_for(did)
    rt.hub._dev_specs.pop(did)
    real = rt.hub.ensure_spec

    async def no_spec(d):
        return None

    rt.hub.ensure_spec = no_spec
    assert await rt.manager.async_add_device(did) == 1            # spec_missing diagnostic
    assert rt.manager._built.get(did) is None                     # not remembered
    rt.hub.ensure_spec = real
    rt.hub.set_spec(did, spec)
    assert await rt.manager.async_add_device(did) > 0              # the real entities arrive
    await h.hass.config_entries.async_unload(entry.entry_id)


@pytest.mark.parametrize("gone", ["info", "excluded"])
async def test_missing_or_excluded_device_still_adds_nothing(tmp_path, gone):
    h, entry = await _home(tmp_path, "gone", n=2)
    rt = entry.runtime_data
    did = sorted(rt.hub.devices)[0]
    if gone == "excluded":
        rt.excluded.add(did)
        assert await rt.manager.async_add_device(did) == 0
    else:
        assert await rt.manager.async_add_device("nope") == 0
    await h.hass.config_entries.async_unload(entry.entry_id)
