"""Regression tests for daemon HTTP, bridge, MQTT, config, and metrics fixes (v0.1.9 audit)."""
from __future__ import annotations

import asyncio
from unittest.mock import patch

import pytest

from unihome.core.bus import EventBus
from unihome.core.types import PropKey, TransportKind
from unihome.daemon.bridge import MqttBridge
from unihome.daemon.config import Config, ConfigError, HttpConfig, parse_config
from unihome.daemon.demo import LAMP, DemoHub
from unihome.daemon.http_api import HttpApi
from unihome.daemon.metrics import Metrics
from unihome.daemon.mqtt import MqttClient


@pytest.mark.asyncio
async def test_http_api_cleans_runner_on_bind_failure_and_counts_set_props_error() -> None:
    hub = DemoHub(EventBus())
    metrics = Metrics()
    api = HttpApi(HttpConfig(port=0, token="tok"), hub, metrics)

    with patch("aiohttp.web.TCPSite.start", side_effect=OSError("port in use")):
        with pytest.raises(OSError, match="port in use"):
            await api.start()
    assert api._runner is None

    # Now start normally and verify set_props exception increments error metric
    await api.start()
    try:
        async def boom(_vals):
            raise RuntimeError("write failed")

        hub.set_props = boom
        import aiohttp

        async with aiohttp.ClientSession(headers={"Authorization": "Bearer tok"}) as s:
            async with s.post(
                f"http://127.0.0.1:{api.port}/api/props",
                json={"props": [{"did": LAMP, "siid": 2, "piid": 1, "value": True}]},
            ) as r:
                assert r.status == 500
        assert metrics.counter_value("unihome_commands_total", {"result": "error"}) == 1
    finally:
        await api.stop()


@pytest.mark.asyncio
async def test_mqtt_bridge_stop_without_bind_and_worker_cleanup() -> None:
    bus = EventBus()
    hub = DemoHub(bus)
    bridge = MqttBridge(Config(), bus, hub)
    bridge._started = True
    # Must not fail even if mqtt was never bound
    await bridge.stop()
    assert bridge._started is False
    assert bridge._unsubs == []

    # Worker cleanup after command & device removal
    class _FakeMqtt:
        def __init__(self) -> None:
            self.published = []

        def subscribe_handler(self, *_a) -> None:
            pass

        async def publish(self, topic, payload=b"", **kw) -> bool:
            self.published.append((topic, payload))
            return True

    mqtt = _FakeMqtt()
    bridge2 = MqttBridge(Config(), bus, hub, mqtt=mqtt)
    bridge2.attach()
    await bridge2.sync()
    from unihome.daemon.mqtt import Message

    topic = f"unihome/unihome/{LAMP.replace('.', '_')}/light/set"
    bridge2._on_command(Message(topic=topic, payload=b"ON"))
    assert LAMP in bridge2._cmd_workers
    await asyncio.sleep(0.05)
    assert LAMP not in bridge2._cmd_workers
    assert LAMP not in bridge2._cmd_queues

    bridge2._queue_state("unihome/unihome/demo_lamp/light/state", "ON")
    await bridge2._remove_device(LAMP)
    assert not any(k.startswith("unihome/unihome/demo_lamp/") for k in bridge2._pending)
    await bridge2.stop()


@pytest.mark.asyncio
async def test_mqtt_client_stop_cancels_pending_handler_tasks_and_dedups_handlers() -> None:
    client = MqttClient("127.0.0.1", 1883)
    cancelled = False

    async def slow_handler(_msg) -> None:
        nonlocal cancelled
        try:
            await asyncio.sleep(10)
        except asyncio.CancelledError:
            cancelled = True
            raise

    client.subscribe_handler("a/b", slow_handler)
    client.subscribe_handler("a/b", slow_handler)
    assert len(client._handlers["a/b"]) == 1

    from unihome.net.mqtt import Publish

    client._deliver(Publish("a/b", b"1", 0, False, False, None))
    await asyncio.sleep(0.01)
    assert len(client._tasks) == 1
    await client.stop()
    assert cancelled is True
    assert client._tasks == set()


def test_metrics_ignores_non_finite_and_skips_broken_gauge_headers() -> None:
    m = Metrics()
    m.inc("c", by=float("nan"))
    assert m.counter_value("c") == 0.0
    m.observe("h", float("nan"))
    m.observe("h", float("inf"))
    assert m.hist_count("h") == 0
    m.observe("h", -0.5)
    assert m.hist_count("h") == 1

    def broken():
        raise RuntimeError("boom")

    m.gauge_fn("broken_gauge", "should not appear", broken)
    rendered = m.render()
    assert "broken_gauge" not in rendered


def test_config_rejects_empty_or_invalid_device_did() -> None:
    with pytest.raises(ConfigError, match="did"):
        parse_config({"devices": [{"did": ""}]})
    with pytest.raises(ConfigError, match="did"):
        parse_config({"devices": [{"did": True}]})
    cfg = parse_config({"transports": {"xiaomihub": {"enabled": True}}})
    assert TransportKind.XIAOMIHUB in cfg.transports
    assert PropKey("d", 1, 1).did == "d"
