"""R12 hub2 item 1: write -> HA state, hub change -> HA state, refresh of 1 and 54 devices,
measured end to end on a realistic fake hub. A normal run is scaled down (fast); set
``UNIHOME_HUB2_SCALE=1`` and ``UNIHOME_HUB2_TIMINGS=<file>`` for the docs/perf.md numbers."""
from __future__ import annotations

import time

import pytest

from ..central.fakes import Pki
from ..te2e.helpers import until
from . import measure as M
from .realhub import HubHome, RealisticHub, layout


@pytest.fixture(scope="module")
def pki():
    return Pki()


async def test_measure_central_hub_latencies(hass, spec_loader, pki):
    devs = layout(54)
    hub = RealisticHub(pki.server_context(), devs, scale=M.SCALE)
    await hub.start()
    try:
        home = HubHome(hass, spec_loader, hub, pki)
        t_boot = time.perf_counter()
        entry = await home.boot()
        rt = entry.runtime_data
        assert await until(lambda: len(rt.hub.devices) == 54, 10.0)
        await M.settle(rt)
        boot_ms = (time.perf_counter() - t_boot) * 1000.0
        unread = sorted({d.kind for d in devs if d.did not in rt._refreshed})
        M.record("boot_to_all_read", ms=round(boot_ms, 1), read=len(rt._refreshed), unread_kinds=unread)
        wifi = next(d for d in devs if d.kind == "wifi" and d.push and not d.light)
        mesh = next(d for d in devs if d.kind == "mesh" and d.push and not d.light)

        w_ms = await M.write_to_state(home, entry, wifi.did)
        wm_ms = await M.write_to_state(home, entry, mesh.did)
        c_ms = await M.change_to_state(home, entry, wifi.did)
        r1 = await M.refresh_one(rt, wifi.did)
        r1m = await M.refresh_one(rt, mesh.did)
        hub.peak = 0
        b54, b54_failed, b54_bad = await M.refresh_all_bounded(rt, [d.did for d in devs])
        b_peak = hub.peak
        hub.peak = 0
        r54, r54_failed, r54_bad = await M.refresh_all(rt, [d.did for d in devs])
        polled = await rt.async_poll_once()
        no_push = [d.did for d in devs if not d.push]

        M.record("write_to_state_wifi", median_ms=M.med(w_ms), samples=w_ms, device_ms=wifi.base_ms)
        M.record("write_to_state_mesh", median_ms=M.med(wm_ms), samples=wm_ms, device_ms=mesh.base_ms)
        M.record("hub_change_to_state", median_ms=M.med(c_ms), samples=c_ms)
        M.record("refresh_1_wifi", median_ms=M.med(r1), samples=r1, device_ms=wifi.base_ms)
        M.record("refresh_1_mesh", median_ms=M.med(r1m), samples=r1m, device_ms=mesh.base_ms)
        M.record("refresh_54_by_4", ms=round(b54, 1), failed_devices=b54_failed, bad_props=b54_bad,
                 hub_peak_concurrency=b_peak)
        M.record("refresh_54", ms=round(r54, 1), failed_devices=r54_failed, bad_props=r54_bad,
                 hub_peak_concurrency=hub.peak)
        M.record("poll_once", polled=polled, no_push=len(no_push))
        assert all(x != float("inf") for x in c_ms)
    finally:
        await hub.stop()
