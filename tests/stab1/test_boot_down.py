"""Startup with the path down, then the path comes up: every transport gets there by itself,
with bounded backoff and no busy loop."""
from __future__ import annotations

import asyncio
import contextlib

from unihome.core.bus import EventBus
from unihome.core.types import DeviceInfo
from unihome.transports.gateway_root import GatewayRootConfig
from unihome.transports.gateway_root.mqtt_bridge import GatewayRootTransport

from .rig import Dials, FlakyBroker, Snap, settle
from .vclock import run


def test_gateway_root_down_at_boot_connects_when_the_broker_comes_up(monkeypatch):
    async def main(loop):
        dials = Dials(loop, monkeypatch)
        br = FlakyBroker()
        base = Snap.take(loop)
        cfg = GatewayRootConfig(port=br.port, devices=[DeviceInfo(did="lumi.1", model="lumi.plug")])
        t = GatewayRootTransport(EventBus(), cfg)
        with contextlib.suppress(OSError, ConnectionError):
            await t.start()                    # the router logs this one failure, as before
        it0 = loop.iterations
        await asyncio.sleep(2 * 3600)
        iters = loop.iterations - it0
        tries = dials.times(f"127.0.0.1:{br.port}")
        await br.up()
        t_up = loop.time()
        while not t.health.connected and loop.time() - t_up < 600:
            await asyncio.sleep(1)
        waited = loop.time() - t_up
        connected = t.health.connected and t.bridge.connected
        await t.stop()
        await br.down()
        await settle()
        return tries, iters, waited, connected, base, Snap.take(loop), cfg

    tries, iters, waited, connected, base, end, cfg = run(main, monkeypatch=monkeypatch)
    assert connected, waited
    gaps = Dials.gaps(tries)
    assert len(tries) >= 2 * 3600 / 300, len(tries)
    assert max(gaps) <= 300 + 1, max(gaps)            # extended_delay never above 300 s
    assert iters < len(tries) * 30, (iters, len(tries))
    assert waited <= 301, waited
    assert end.within(base), (base, end)
