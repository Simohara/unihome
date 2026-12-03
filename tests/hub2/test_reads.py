"""R12 hub2 item 4: read concurrency on the central hub. Reads stay serialised per device and
capped by ``_read_inflight`` in total, but a read slot is only taken by a read that can run now
(not by one waiting for its device's lock), so several devices are read side by side."""
from __future__ import annotations

import asyncio
import time

import pytest

from unihome.core.bus import EventBus
from unihome.core.types import PropKey
from unihome.transports.central_mips import CentralMipsTransport, StaticCertProvider

from ..central.fakes import Pki
from .realhub import RealisticHub, layout

LINK = {"request_timeout": 5.0, "connect_timeout": 2.0, "reconnect_min": 0.05,
        "reconnect_max": 0.2, "keepalive": 0}


@pytest.fixture(scope="module")
def pki():
    return Pki()


@pytest.fixture
async def rig(pki):
    devs = layout(6, no_push=0, sleepy=0, mesh_share=0.0)
    for d in devs:
        d.base_ms = 40.0
    hub = RealisticHub(pki.server_context(), devs, workers=16)
    await hub.start()
    t = CentralMipsTransport(EventBus(), {**LINK, "host": "127.0.0.1", "port": hub.port},
                             cert_provider=StaticCertProvider(pki.client_bundle()))
    await t.start()
    assert t.connected
    yield hub, t, [d.did for d in devs]
    await t.stop()
    await hub.stop()


def keys(did: str, n: int = 4) -> list[PropKey]:
    return [PropKey(did, 2, 1), PropKey(did, 2, 2), PropKey(did, 3, 1), PropKey(did, 3, 2)][:n]


async def test_devices_are_read_side_by_side(rig):
    hub, t, dids = rig
    hub.peak = 0
    t0 = time.perf_counter()
    res = await asyncio.gather(*(t.get_props(keys(d)) for d in dids[:3]))
    ms = (time.perf_counter() - t0) * 1000.0
    assert all(pv.code == 0 for r in res for pv in r)
    assert max(hub.per_did_peak.values()) == 1         # still one read at a time per device
    assert hub.peak == 3                                 # three devices at once (the cap)
    # 3 devices x 4 reads x 40 ms: one device at a time would take about 480 ms
    assert ms < 400.0, ms


async def test_total_reads_stay_capped(rig):
    hub, t, dids = rig
    hub.peak = 0
    await asyncio.gather(*(t.get_props(keys(d)) for d in dids))
    assert hub.peak == 3                                 # never more than the cap in flight


# ---------------------------------------------------------------- full refresh batches

async def test_hub_refresh_honours_a_smaller_read_batch():
    """``Transport.read_batch`` is "keys per get_props call"; a path that reads one key per
    round trip anyway (central hub, serialised per device) asks for 1, and Hub.refresh now
    honours values below its default too (it only raised the size before)."""
    from unihome.core.bus import EventBus as Bus
    from unihome.core.hub import Hub
    from unihome.core.spec import SpecLoader
    from unihome.core.types import DeviceInfo, PropValue, TransportKind

    from ..ha.conftest import LIGHT_URN, load_doc

    calls: list[int] = []

    class Router:
        def __init__(self, n: int) -> None:
            self.n = n

        def read_batch_size(self, did, default):
            return self.n

        async def get_props(self, keys):
            calls.append(len(keys))
            return [PropValue(key=k, value=0, code=0) for k in keys]

    loader = SpecLoader(None, None)
    loader.add(load_doc("light"), model="fake.light.v1")
    for n, want in ((1, [1] * 9), (100, [9])):
        calls.clear()
        hub = Hub(Bus(), Router(n), spec_loader=loader)
        hub.merge_devices(TransportKind.CENTRAL_MIPS,
                          [DeviceInfo(did="1", model="fake.light.v1", urn=LIGHT_URN)])
        await hub.refresh("1")
        assert calls == want, (n, calls)


def test_central_reads_one_key_per_call():
    assert CentralMipsTransport.read_batch == 1


async def test_slow_device_full_refresh_fits_the_attempt_cap(hass, spec_loader, pki):
    """A slow Mesh/BLE device (300 ms per read, 7 reads): one get_props call for the whole
    device took 2.1 s and ran past a 1 s attempt cap, so the full read failed every time.
    One key per call keeps each call at one round trip."""
    from ..te2e.helpers import until
    from .realhub import HubHome

    devs = layout(2, no_push=0, sleepy=0, mesh_share=0.0)
    for d in devs:
        d.base_ms = 300.0
    hub = RealisticHub(pki.server_context(), devs)
    await hub.start()
    try:
        home = HubHome(hass, spec_loader, hub, pki, router={"attempt_timeout": 1.0})
        entry = await home.boot()
        rt = entry.runtime_data
        assert await until(lambda: len(rt.hub.devices) == 2, 5.0)
        res = await rt.hub.refresh(devs[1].did)
        assert res and all(pv.code == 0 for pv in res)
    finally:
        await hub.stop()
