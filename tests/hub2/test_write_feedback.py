"""R12 hub2 item 3: write feedback. The entity shows the new value at once (optimistic), keeps
it while the write is in flight even if an older value is pushed meanwhile, rolls back with an
error when the write fails, and the hub's push echo confirms it (no re-read)."""
from __future__ import annotations

import asyncio
import time

import pytest
from homeassistant.exceptions import HomeAssistantError

from ..central.fakes import Pki
from ..te2e.helpers import until
from . import measure as M
from .realhub import HubHome, RealisticHub, layout


@pytest.fixture(scope="module")
def pki():
    return Pki()


@pytest.fixture
async def rig(hass, spec_loader, pki):
    devs = layout(3, no_push=0, sleepy=0, mesh_share=0.0)
    for d in devs:
        d.base_ms = 120.0            # one round trip is clearly visible
    hub = RealisticHub(pki.server_context(), devs, scale=1.0)
    await hub.start()
    home = HubHome(hass, spec_loader, hub, pki)
    entry = await home.boot()
    rt = entry.runtime_data
    assert await until(lambda: len(rt.hub.devices) == 3 and not rt._refreshing, 10.0)
    plug = next(d for d in devs if not d.light)
    ent = M.on_off_entity(home, entry, plug.did)
    yield hub, rt, ent, plug.did
    await hub.stop()


async def test_new_value_shows_before_the_hub_answers(rig):
    hub, rt, ent, did = rig
    log = M.StateLog(ent)
    assert ent.is_on is False
    t0 = time.perf_counter()
    task = asyncio.ensure_future(ent.async_turn_on())
    await asyncio.sleep(0.03)                 # the hub needs 120 ms
    assert not task.done()
    assert ent.is_on is True
    ms = log.first(True, t0)
    assert ms is not None and ms < 20.0, ms
    await task
    assert ent.is_on is True
    assert rt.value(did, 2, 1) is True


async def test_failed_write_rolls_back_and_raises(rig):
    hub, rt, ent, did = rig
    hub.fail_sets.add(did)
    log = M.StateLog(ent)
    t0 = time.perf_counter()
    with pytest.raises(HomeAssistantError):
        await ent.async_turn_on()
    assert ent.is_on is False
    assert log.first(True, t0) is not None      # it was shown at once ...
    assert log.rows[-1][1] is False             # ... and rolled back, last state written is off
    assert rt.value(did, 2, 1) is False


async def test_stale_push_during_the_write_does_not_flip_back(rig):
    hub, rt, ent, did = rig
    log = M.StateLog(ent)
    t0 = time.perf_counter()
    task = asyncio.ensure_future(ent.async_turn_on())
    await asyncio.sleep(0.03)
    await hub.notify(did, "property", "2.1", {"did": did, "siid": 2, "piid": 1, "value": False})
    await asyncio.sleep(0.03)
    assert ent.is_on is True
    await task
    assert all(v is True for t, v in log.rows if t >= t0)


async def test_echo_confirms_without_a_re_read(rig):
    hub, rt, ent, did = rig
    start = len(hub.log)
    await ent.async_turn_on()
    await asyncio.sleep(0.1)                    # the echo (30 ms) has landed
    assert ent.is_on is True
    ops = [m for m, d, _ in hub.log[start:] if d == did]
    assert ops == ["proxy/rpcReq"]              # one write, no read back
