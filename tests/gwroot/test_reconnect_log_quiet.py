"""Tests for gateway_root reconnect log throttling, backoff escalation, and quiet panel detect."""
from __future__ import annotations

import logging

import pytest

from unihome.core.bus import EventBus
from unihome.transports.gateway_root import mqtt_bridge as mb_mod
from unihome.transports.gateway_root import panel as panel_mod
from unihome.transports.gateway_root.mqtt_bridge import GatewayRootConfig, MqttBridge

from .conftest import FakeMqttClient


class FailingConnectClient(FakeMqttClient):
    def __init__(self, fail_times: int) -> None:
        super().__init__()
        self.fail_times = fail_times
        self.attempts = 0

    async def connect(self) -> None:
        self.attempts += 1
        if self.attempts <= self.fail_times:
            raise ConnectionRefusedError("broker down")
        await super().connect()


async def test_reconnect_logs_throttled_and_reset(caplog, monkeypatch):
    bus = EventBus()
    client = FailingConnectClient(fail_times=12)
    cfg = GatewayRootConfig(reconnect_min=0.01, reconnect_max=0.02)
    bridge = MqttBridge(bus, client, cfg)

    async def fast_sleep(_delay: float) -> None:
        return None

    monkeypatch.setattr(mb_mod.asyncio, "sleep", fast_sleep)
    caplog.set_level(logging.DEBUG, logger=mb_mod._LOG.name)

    await bridge._reconnect([])
    assert bridge.connected is True
    assert bridge.reconnects == 1

    fail_info = [
        r for r in caplog.records
        if r.name == mb_mod._LOG.name
        and r.levelno == logging.INFO
        and "gateway_root reconnect failed" in r.getMessage()
    ]
    fail_debug = [
        r for r in caplog.records
        if r.name == mb_mod._LOG.name
        and r.levelno == logging.DEBUG
        and "gateway_root reconnect failed" in r.getMessage()
    ]
    reconnected_info = [
        r for r in caplog.records
        if r.name == mb_mod._LOG.name
        and r.levelno == logging.INFO
        and "gateway_root broker reconnected" in r.getMessage()
    ]
    # Failures 1, 2, 3, 10 -> 4 INFO logs; failures 4..9, 11..12 -> 8 DEBUG logs
    assert len(fail_info) == 4
    assert len(fail_debug) == 8
    assert len(reconnected_info) == 1

    # Next reconnect cycle resets failure counter and logs at INFO again from #1.
    caplog.clear()
    client.attempts = 0
    client.fail_times = 1
    await bridge._reconnect([])
    new_fail_info = [
        r for r in caplog.records
        if r.name == mb_mod._LOG.name
        and r.levelno == logging.INFO
        and "gateway_root reconnect failed" in r.getMessage()
    ]
    assert len(new_fail_info) == 1
    assert "(1)" in new_fail_info[0].getMessage()


async def test_reconnect_backoff_escalates_for_large_max(monkeypatch):
    bus = EventBus()
    client = FailingConnectClient(fail_times=10)
    cfg = GatewayRootConfig(reconnect_min=1.0, reconnect_max=60.0)
    bridge = MqttBridge(bus, client, cfg)
    sleeps: list[float] = []

    async def record_sleep(delay: float) -> None:
        sleeps.append(delay)

    monkeypatch.setattr(mb_mod.asyncio, "sleep", record_sleep)
    await bridge._reconnect([])
    assert any(s > 60.0 for s in sleeps)
    assert max(sleeps) <= 300.0
    assert sleeps[-1] == 300.0


async def test_reconnect_backoff_stays_fast_for_small_max(monkeypatch):
    bus = EventBus()
    client = FailingConnectClient(fail_times=10)
    cfg = GatewayRootConfig(reconnect_min=0.01, reconnect_max=0.05)
    bridge = MqttBridge(bus, client, cfg)
    sleeps: list[float] = []

    async def record_sleep(delay: float) -> None:
        sleeps.append(delay)

    monkeypatch.setattr(mb_mod.asyncio, "sleep", record_sleep)
    await bridge._reconnect([])
    assert sleeps
    assert max(sleeps) <= 0.05 * 1.2 + 1e-9


@pytest.mark.asyncio
async def test_panel_detect_info_fetcher_failure_logged_at_debug(caplog):
    async def failing_fetcher(_host: str) -> dict:
        raise TimeoutError("no response")

    caplog.set_level(logging.DEBUG, logger=panel_mod._LOG.name)
    res = await panel_mod.detect("127.0.0.1", info_fetcher=failing_fetcher)
    assert res["profile"] == "unknown"

    info_or_above = [
        r for r in caplog.records
        if r.name == panel_mod._LOG.name and r.levelno >= logging.INFO
    ]
    debug_msgs = [
        r for r in caplog.records
        if r.name == panel_mod._LOG.name
        and r.levelno == logging.DEBUG
        and "detect: info_fetcher failed" in r.getMessage()
    ]
    assert info_or_above == []
    assert len(debug_msgs) == 1
