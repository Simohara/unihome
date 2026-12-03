"""R9 links 3: the MQTT ping RTT (the central_mips path latency) measures the link, not our
own queueing: not the wait for the write lock, not the reader busy in a slow message handler."""
from __future__ import annotations

import asyncio

from unihome.net.mqtt import MqttClient

from ..cloud.fakes import FakeBroker
from .helpers import until

HOLD = 0.25


async def connected(handler=None):
    broker = await FakeBroker().start()
    client = MqttClient("127.0.0.1", broker.port, client_id="rtt", on_message=handler,
                        keepalive=60)
    await client.start()
    await client.wait_connected(3)
    return broker, client


async def test_ping_does_not_count_the_wait_for_the_write_lock():
    broker, client = await connected()
    try:
        s = client.session
        async with s._wlock:                       # a large publish holds the writer
            task = asyncio.ensure_future(s.ping(timeout=3))
            await asyncio.sleep(HOLD)
        rtt = await task
        assert rtt < HOLD * 1000 * 0.4, rtt         # loopback: a few ms, not the 250 ms wait
    finally:
        await client.stop()
        await broker.close()


async def test_ping_does_not_count_time_the_reader_spent_in_a_handler():
    seen = []

    async def slow(msg):
        seen.append(msg.topic)
        await asyncio.sleep(HOLD)

    broker, client = await connected(slow)
    try:
        await client.subscribe("t/#", 0)
        await broker.publish("t/x", b"1")
        assert await until(lambda: seen, 2.0)       # the reader is now inside the handler
        rtt = await client.session.ping(timeout=3)
        assert rtt < HOLD * 1000 * 0.4, rtt
    finally:
        await client.stop()
        await broker.close()


async def test_ping_still_measures_a_slow_link():
    from ..cloud.fakes import PINGRESP, packet

    broker, client = await connected()
    try:
        broker.ignore_ping = True                    # the broker answers late, by hand
        task = asyncio.ensure_future(client.session.ping(timeout=3))
        await asyncio.sleep(0.08)
        broker.clients[0]["w"].write(packet(PINGRESP, 0, b""))
        rtt = await task
        assert 70.0 <= rtt < 400.0, rtt
    finally:
        await client.stop()
        await broker.close()
