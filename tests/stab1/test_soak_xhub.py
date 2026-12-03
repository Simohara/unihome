"""xiaomihub transport (MQTT side) on a virtual clock: boot with the hub down, flaps, stop."""
from __future__ import annotations

import asyncio
import random

from unihome.core.bus import EventBus
from unihome.transports.xiaomihub import XhubConfig, XiaomiHubTransport

from ..xhub.fakes import FakeBroker, FakeHub
from .rig import Dials, Snap, free_port, settle
from .vclock import run


class Hub:
    def __init__(self, port: int) -> None:
        self.port = port
        self.broker: FakeBroker | None = None

    async def up(self) -> None:
        if self.broker is None:
            self.broker = await FakeBroker().start(self.port)
            hub = FakeHub(self.broker)
            hub.availability(True)
            hub.add_mesh_switch("5001")

    async def down(self) -> None:
        if self.broker is not None:
            b, self.broker = self.broker, None
            await b.stop()

    async def kick(self) -> None:
        if self.broker is not None:
            await self.broker.drop_clients()


def _cfg(port: int) -> XhubConfig:
    return XhubConfig(mqtt_ports=(port,), http_ports=(free_port(),), http_refresh_s=3600.0)


def test_boot_with_hub_down_backs_off_within_bounds_then_connects(monkeypatch):
    async def main(loop):
        dials = Dials(loop, monkeypatch)
        port = free_port()
        hub = Hub(port)
        base = Snap.take(loop)
        t = XiaomiHubTransport(EventBus(), _cfg(port))
        await t.start()
        it0 = loop.iterations
        await asyncio.sleep(3 * 3600)
        iters = loop.iterations - it0
        tries = dials.times(f"127.0.0.1:{port}")
        await hub.up()
        t_up = loop.time()
        while not t.health.connected and loop.time() - t_up < 300:
            await asyncio.sleep(1)
        waited = loop.time() - t_up
        await t.stop()
        await hub.down()
        await settle()
        return tries, iters, waited, base, Snap.take(loop), t.cfg

    tries, iters, waited, base, end, cfg = run(main, monkeypatch=monkeypatch)
    gaps = Dials.gaps(tries)
    assert len(tries) >= 3 * 3600 / (cfg.rediscover_max_s * 1.2), len(tries)
    assert max(gaps) <= cfg.rediscover_max_s * 1.2 + 5, max(gaps)
    assert min(gaps[5:]) >= cfg.rediscover_min_s * 0.8, gaps[:10]
    assert iters < len(tries) * 30, (iters, len(tries))
    assert waited <= cfg.rediscover_max_s * 1.2 + 10, waited
    assert end.within(base), (base, end)


def test_hours_of_hub_flaps_leave_nothing_behind(monkeypatch):
    async def main(loop):
        rnd = random.Random(11)
        port = free_port()
        hub = Hub(port)
        await hub.up()
        base = Snap.take(loop)
        t = XiaomiHubTransport(EventBus(), _cfg(port))
        await t.start()
        snaps = []
        for i in range(300):
            r = rnd.random()
            if r < 0.2:
                await hub.kick()
            elif r < 0.3:
                await hub.down()
            elif r < 0.6:
                await hub.up()
            await asyncio.sleep(rnd.uniform(1, 200))
            if i in (100, 299):
                await hub.up()
                for _ in range(60):
                    if t.health.connected:
                        break
                    await asyncio.sleep(5)
                await asyncio.sleep(30)
                snaps.append((Snap.take(loop), len(t._inflight), len(t._nodes), t.health.connected))
        await t.stop()
        await hub.down()
        await settle()
        return base, snaps, Snap.take(loop)

    base, (mid, last), end = run(main, monkeypatch=monkeypatch)
    assert mid[3] and last[3]
    assert last[0].within(mid[0]), (mid, last)
    assert last[1:] == mid[1:]
    assert end.within(base), (base, end)
