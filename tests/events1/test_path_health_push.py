"""R11 events1: Path Health (panel ``status``) follows a health change without the 10 s sample."""
from __future__ import annotations

import asyncio

from custom_components.unihome.const import PUSH_COALESCE_S
from unihome.core.types import TransportKind

from tests.ha.conftest import light_info


async def _until(pred, timeout=5.0):
    end = asyncio.get_running_loop().time() + timeout
    while not pred():
        assert asyncio.get_running_loop().time() < end, "condition not reached"
        await asyncio.sleep(0.01)


async def test_a_drop_reaches_path_health_at_once_and_bursts_coalesce(hass, harness):
    harness.add(TransportKind.XIAOMIHUB, [light_info()])
    harness.probe_open.add(("127.0.0.1", 1883))
    entry = await harness.setup()
    rt = entry.runtime_data
    t = harness.transports[TransportKind.XIAOMIHUB]
    await _until(lambda: rt.supervisor._subs)
    got: list[dict] = []
    unsub = rt.panel_subscribe(got.append)
    t0 = asyncio.get_running_loop().time()
    t._record_error(ConnectionResetError("reset"), disconnect=True)   # 3 field changes
    await _until(lambda: any(m["event"] == "status" for m in got))
    assert asyncio.get_running_loop().time() - t0 < 5.0               # far before SAMPLE_S
    status = [m for m in got if m["event"] == "status"]
    assert len(status) == 1
    row = next(r for r in status[0]["data"]["transports"] if r["kind"] == "xiaomihub")
    assert row["connected"] is False and row["state"] == "error"
    assert row["last_error_type"] == "ConnectionResetError"
    # coming back is pushed too
    t._record_rtt(2.0, update_state=True)
    await _until(lambda: len([m for m in got if m["event"] == "status"]) == 2)
    row = next(r for r in got[-1]["data"]["transports"] if r["kind"] == "xiaomihub")
    assert row["connected"] is True
    # no panel open: no push and no timer
    unsub()
    t._record_error("x", disconnect=True)
    await asyncio.sleep(PUSH_COALESCE_S * 2)
    assert rt._health_handle is None
    await hass.config_entries.async_unload(entry.entry_id)
    assert not rt.supervisor._subs and t.__dict__.get("_health_cbs") == []
