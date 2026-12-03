"""The shared MQTT client (unihome.net.mqtt) on a virtual clock against a broker that flaps."""
from __future__ import annotations

import asyncio
import random

from unihome.net.mqtt import MqttClient

from .rig import FlakyBroker, Snap, settle
from .vclock import run


def test_client_with_broker_down_backs_off_and_connects_when_it_returns(monkeypatch):
    async def main(loop):
        br = FlakyBroker()
        base = Snap.take(loop)
        c = MqttClient("127.0.0.1", br.port, client_id="soak", keepalive=30, name="soak")
        c.add_subscription("a/#", 0)
        await c.start()
        it0 = loop.iterations
        await asyncio.sleep(2 * 3600)                       # two hours with nothing listening
        tries = c.reconnects
        iters = loop.iterations - it0
        await br.up()
        t_up = loop.time()
        while not c.connected and loop.time() - t_up < 120:
            await asyncio.sleep(0.5)
        waited = loop.time() - t_up
        await c.stop()
        await br.down()
        await settle()
        return tries, iters, waited, c.connected, base, Snap.take(loop)

    tries, iters, waited, connected, base, end = run(main, monkeypatch=monkeypatch)
    # equal jitter on 0.5..60 s: at least 30 s between tries once capped
    assert 2 * 3600 / 60 <= tries <= 2 * 3600 / 30 + 12, tries
    assert iters < tries * 20, (iters, tries)          # no busy loop between tries
    assert waited <= 61, waited
    assert end.within(base), (base, end)


def test_hours_of_broker_flaps_leave_nothing_behind(monkeypatch):
    async def main(loop):
        rnd = random.Random(7)
        br = await FlakyBroker().up()
        base = Snap.take(loop)
        got = []
        c = MqttClient("127.0.0.1", br.port, client_id="soak", keepalive=30, name="soak",
                       on_message=got.append)
        c.add_subscription("a/#", 0)
        await c.start()
        await asyncio.sleep(5)
        mid = None
        for i in range(400):                           # ~ 8 hours
            r = rnd.random()
            if r < 0.15:
                br.kick()
            elif r < 0.25 and br.is_up:
                await br.down()
            elif r < 0.5 and not br.is_up:
                await br.up()
            if c.connected:
                try:
                    await c.publish("a/x", b"1", qos=rnd.choice((0, 1)), timeout=5)
                except Exception:  # noqa: BLE001
                    pass
            await asyncio.sleep(rnd.uniform(1, 140))
            if i == 100:
                await br.up()
                await asyncio.sleep(130)
                mid = (Snap.take(loop), len(c._acks), len(c._inflight), len(c._subs))
        await br.up()
        await asyncio.sleep(130)
        last = (Snap.take(loop), len(c._acks), len(c._inflight), len(c._subs))
        connected = c.connected
        await c.stop()
        await br.down()
        await settle()
        return base, mid, last, connected, Snap.take(loop)

    base, mid, last, connected, end = run(main, monkeypatch=monkeypatch)
    assert connected
    assert last[0].within(mid[0]), (mid, last)
    assert last[1:] == mid[1:] == (0, 0, 1)
    assert end.within(base), (base, end)
