"""Real transports against loopback fakes that drop and return for hours of virtual time:
tasks, timers, sockets and the transports' own containers stay flat."""
from __future__ import annotations

import asyncio
import random

from unihome.core.bus import EventBus
from unihome.core.types import DeviceInfo, PropKey

from .rig import FlakyBroker, Snap, free_port, real_pause, settle
from .sizes import grown, sizes
from .vclock import run


async def _until(pred, limit: float = 600.0, step: float = 1.0) -> bool:
    loop = asyncio.get_running_loop()
    end = loop.time() + limit
    while not pred() and loop.time() < end:
        await asyncio.sleep(step)
    return bool(pred())


def test_central_mips_hours_of_hub_flaps(monkeypatch):
    from unihome.transports.central_mips import CentralMipsTransport, StaticCertProvider

    from ..central.fakes import FakeHub as CentralHub
    from ..central.fakes import Pki

    pki = Pki()

    async def main(loop):
        rnd = random.Random(3)
        hub = CentralHub(pki.server_context())
        hub.port = free_port()
        await hub.start()
        base = Snap.take(loop)
        t = CentralMipsTransport(EventBus(), {"host": "127.0.0.1", "port": hub.port},
                                 cert_provider=StaticCertProvider(pki.client_bundle()))
        await t.start()
        snaps = []
        up = True
        for i in range(240):
            r = rnd.random()
            if r < 0.2 and up:
                await hub.kick()
            elif r < 0.3 and up:
                await hub.stop()
                up = False
            elif r < 0.6 and not up:
                await hub.start()
                up = True
            if t.state == "connected":
                try:
                    await t.get_props([PropKey("1001", 2, 1)])
                except Exception:  # noqa: BLE001
                    pass
            await asyncio.sleep(rnd.uniform(1, 200))
            if i in (80, 239):
                if not up:
                    await hub.start()
                    up = True
                ok = await _until(lambda: t.state == "connected", 900)
                await asyncio.sleep(30)
                snaps.append((ok, Snap.take(loop), sizes(("t", t))))
        await t.stop()
        await hub.stop()
        await settle()
        await real_pause(0.2)
        await settle()
        return base, snaps, Snap.take(loop)

    base, (mid, last), end = run(main, monkeypatch=monkeypatch)
    assert mid[0] and last[0]
    assert last[1].within(mid[1]), (mid[1], last[1])
    assert not grown(mid[2], last[2], slack=4), grown(mid[2], last[2], slack=4)
    assert end.within(base, timers=1), (base, end)


def test_gateway_root_hours_of_broker_flaps(monkeypatch):
    from unihome.transports.gateway_root import GatewayRootConfig
    from unihome.transports.gateway_root.mqtt_bridge import GatewayRootTransport

    async def main(loop):
        rnd = random.Random(9)
        br = await FlakyBroker().up()
        base = Snap.take(loop)
        cfg = GatewayRootConfig(port=br.port, devices=[DeviceInfo(did="lumi.1", model="lumi.plug")])
        t = GatewayRootTransport(EventBus(), cfg)
        await t.start()
        snaps = []
        for i in range(300):
            r = rnd.random()
            if r < 0.2:
                br.kick()
            elif r < 0.3 and br.is_up:
                await br.down()
            elif r < 0.6 and not br.is_up:
                await br.up()
            await asyncio.sleep(rnd.uniform(1, 200))
            if i in (100, 299):
                await br.up()
                ok = await _until(lambda: t.health.connected, 900)
                await asyncio.sleep(30)
                snaps.append((ok, Snap.take(loop), sizes(("t", t))))
        await t.stop()
        await br.down()
        await settle()
        return base, snaps, Snap.take(loop)

    base, (mid, last), end = run(main, monkeypatch=monkeypatch)
    assert mid[0] and last[0]
    assert last[1].within(mid[1]), (mid[1], last[1])
    assert not grown(mid[2], last[2], slack=4), grown(mid[2], last[2], slack=4)
    assert end.within(base), (base, end)
