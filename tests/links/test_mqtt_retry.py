"""R9 links 2: cloud_mqtt keeps retrying after any error and shows it is trying, not "idle"."""
from __future__ import annotations

import asyncio
import socket

from unihome.core.bus import EventBus
from unihome.transports.cloud import CloudMqttTransport

from ..cloud.fakes import FAKE_CLIENT_ID, FakeBroker
from ..cloud.test_oauth_http import logged_in
from .helpers import until


def free_port() -> int:
    s = socket.socket()
    s.bind(("127.0.0.1", 0))
    port = s.getsockname()[1]
    s.close()
    return port


def make(cloud, oauth, port):
    ep = cloud.endpoints().with_overrides(mqtt_port=port)
    return CloudMqttTransport(EventBus(), oauth, endpoints=ep, client_uuid="abc",
                              backoff_min=0.02, backoff_max=0.05)


async def test_refused_connection_shows_connecting_and_recovers_when_the_broker_returns(cloud):
    oauth = await logged_in(cloud)
    port = free_port()
    t = make(cloud, oauth, port)
    states: set[str] = set()
    await t.start()
    try:
        assert await until(lambda: t.client.reconnects >= 3, 5.0)
        for _ in range(20):
            states.add(t.health.state)
            await asyncio.sleep(0.01)
        assert not t.health.connected
        assert states <= {"connecting", "backoff"}, states        # never "idle" while retrying
        assert t.health.errors >= 1 and t.health.last_error
        broker = FakeBroker(username=FAKE_CLIENT_ID, password=cloud.access_token)
        broker.server = await asyncio.start_server(broker._handle, "127.0.0.1", port)
        broker.port = port
        try:
            assert await until(lambda: t.health.connected, 5.0)
            assert t.health.state == "connected"
        finally:
            await broker.close()
    finally:
        await t.stop()
    assert t.health.state == "idle" and not t.health.connected      # idle only after stop()


async def test_an_unexpected_error_does_not_end_the_reconnect_loop(cloud):
    oauth = await logged_in(cloud)
    broker = await FakeBroker(username=FAKE_CLIENT_ID, password=cloud.access_token).start()
    t = make(cloud, oauth, broker.port)
    real = oauth.access_token
    boom = {"n": 2}

    async def flaky(**kw):
        if boom["n"] > 0:
            boom["n"] -= 1
            raise RuntimeError("not a link error")
        return await real(**kw)

    oauth.access_token = flaky                       # type: ignore[method-assign]
    await t.start()
    try:
        assert await until(lambda: t.health.connected, 5.0)
        assert boom["n"] == 0
        assert t.client._run_task is not None and not t.client._run_task.done()
    finally:
        await t.stop()
        await broker.close()


async def test_backoff_stays_bounded(cloud):
    oauth = await logged_in(cloud)
    t = make(cloud, oauth, free_port())
    for attempt in (0, 1, 5, 40, 500):
        assert t.client.backoff.delay(attempt) <= t.client.backoff_max
    from unihome.transports.cloud.mqtt_client import MqttClient

    assert MqttClient("h", 1, client_id="x").backoff_max <= 60.0
