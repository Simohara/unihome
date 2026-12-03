"""50 config-entry reloads and unloads of the fake home leave nothing behind."""
from __future__ import annotations

import asyncio
import gc

from ..te2e.home import Home
from .rig import Snap
from .test_soak_home import FAST_ROUTER, _hass
from .vclock import run


def test_fifty_reloads_leave_no_task_timer_or_socket(tmp_path, spec_loader, monkeypatch):
    async def main(loop):
        hass = _hass(tmp_path)
        before = Snap.take(loop)
        home = Home(hass, spec_loader, router=FAST_ROUTER)
        entry = await home.boot()
        await asyncio.sleep(60)
        after_boot = Snap.take(loop)
        runtimes = []
        for i in range(50):
            if i % 7 == 3:                   # some paths down across a reload
                home.paths["gateway_root"].drop()
            if i % 7 == 5:
                home.paths["gateway_root"].up()
            assert await hass.config_entries.async_reload(entry.entry_id)
            runtimes.append(entry.runtime_data)
            await asyncio.sleep(30)
        await asyncio.sleep(60)
        after_reloads = Snap.take(loop)
        await hass.config_entries.async_unload(entry.entry_id)
        await asyncio.sleep(60)
        gc.collect()
        end = Snap.take(loop)
        names = sorted(t.get_name() + ":" + getattr(t.get_coro(), "__qualname__", "?")
                       for t in loop.live_tasks())
        stopped = [r for r in runtimes[:-1] if getattr(r.stack, "started", False)]
        return before, after_boot, after_reloads, end, names, len(stopped), home.build_count

    before, after_boot, after_reloads, end, names, still_started, builds = run(main, monkeypatch=monkeypatch)
    assert builds == 51
    assert still_started == 0
    assert after_reloads.within(after_boot), (after_boot, after_reloads)
    assert end.within(before, tasks=1), (before, end, names)
