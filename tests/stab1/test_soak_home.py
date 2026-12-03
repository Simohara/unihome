"""Soak: the fake home on a virtual clock, paths dropping and returning in random order.

Hours of simulated time; nothing may grow with time (tasks, timers, sockets, router state,
caches, queues)."""
from __future__ import annotations

import asyncio
import random
import time

from homeassistant.core import HomeAssistant

from unihome.core.types import PropKey

from ..ha.conftest import FakeConfigEntries, FakeHttp
from ..te2e.home import Home
from .sizes import grown, sizes
from .vclock import open_fds, run

FAST_ROUTER = {"attempt_timeout": 0.3, "breaker_cooldown": 0.2, "breaker_max_cooldown": 0.4,
               "latency_window": 16}
#: containers that may still be filling up after the warm-up; each has its own cap in the code
CAPPED = {"rt.supervisor.events._recent": "custom_components.unihome.supervisor:EVENT_KEEP",
          "rt.supervisor.events._seen": "custom_components.unihome.supervisor:EVENT_KEEP"}
LOCAL = ["xiaomihub", "gateway_root", "gateway_root#2", "central_mips", "miio_lan", "miio_lan#2",
         "cloud_http", "cloud_mqtt"]


def _hass(tmp_path) -> HomeAssistant:
    h = HomeAssistant(str(tmp_path))
    h.config_entries = FakeConfigEntries(h)
    h.http = FakeHttp()
    return h


async def _churn(loop, home, rt, rnd: random.Random, hours: float) -> None:
    """Random drops and returns plus reads and writes, ``hours`` of simulated time."""
    end = loop.time() + hours * 3600
    i = 0
    while loop.time() < end:
        i += 1
        name = rnd.choice(LOCAL)
        p = home.paths[name]
        r = rnd.random()
        if r < 0.3:
            p.drop()
        elif r < 0.6:
            p.up()
        elif r < 0.7:
            p.fail_next = rnd.randint(1, 3)
        did = rnd.choice(home.dids)
        try:
            if rnd.random() < 0.5:
                await rt.hub.get_props([PropKey(did, 2, 1)])
            else:
                await rt.async_set(did, {(2, 1): bool(i % 2)})
        except Exception:  # noqa: BLE001  (a path being down is the point)
            pass
        if rnd.random() < 0.2:
            for n in LOCAL:
                path = home.paths[n]
                if did in path.devices and rnd.random() < 0.5:
                    path.emit(did, 2, 1, bool(i % 3))
                    path.event(did, 3, 1, [{"piid": 1, "value": i}])
        if rnd.random() < 0.1:
            home.ble_beacon(rt, temp_c10=200 + i % 50)
        await asyncio.sleep(rnd.uniform(1, 20))


def _metrics(loop, rt) -> dict:
    return {"tasks": len(loop.live_tasks()), "timers": loop.pending_timers(), "fds": open_fds()}


def test_hours_of_flapping_grow_nothing(tmp_path, spec_loader, monkeypatch):
    async def main(loop):
        hass = _hass(tmp_path)
        home = Home(hass, spec_loader, router=FAST_ROUTER)
        entry = await home.boot()
        rt = entry.runtime_data
        rnd = random.Random(1234)
        await _churn(loop, home, rt, rnd, 4.0)
        for n in LOCAL:
            home.paths[n].up()
        await asyncio.sleep(600)
        m1 = _metrics(loop, rt)
        s1 = sizes(("rt", rt), ("hass", hass))
        t0 = time.perf_counter()
        await _churn(loop, home, rt, rnd, 6.0)
        for n in LOCAL:
            home.paths[n].up()
        await asyncio.sleep(600)
        m2 = _metrics(loop, rt)
        s2 = sizes(("rt", rt), ("hass", hass))
        real = time.perf_counter() - t0
        await hass.config_entries.async_unload(entry.entry_id)
        return m1, m2, grown(s1, s2), real

    m1, m2, g, real = run(main, monkeypatch=monkeypatch)
    print(m1, m2, real)
    for k, v in sorted(g.items()):
        print("GROWN", k, v)
    assert real < 30
    assert m2["tasks"] <= m1["tasks"] + 2, (m1, m2)
    assert m2["timers"] <= m1["timers"] + 4, (m1, m2)
    assert m2["fds"] <= m1["fds"] + 2, (m1, m2)
    for path, ref in CAPPED.items():
        if path in g:
            mod, name = ref.split(":")
            assert g.pop(path)[1] <= getattr(__import__(mod, fromlist=[name]), name) + 1, path
    assert not g, g
