"""Tests for central_mips long-offline backoff escalation and reconnect log throttling."""
from __future__ import annotations

import asyncio
import logging

import pytest

from unihome.core.bus import EventBus
from unihome.transports.base import TransportError
from unihome.transports.central_mips import CentralMipsTransport, StaticCertProvider
from unihome.transports.central_mips import transport as cm_mod

from .dnsbuild import FakeBrowser
from .fakes import Pki


@pytest.fixture(scope="module")
def pki():
    return Pki()


def _make_transport(pki: Pki, *, reconnect_min: float = 0.01, reconnect_max: float = 0.05) -> CentralMipsTransport:
    return CentralMipsTransport(
        EventBus(),
        {
            "host": "127.0.0.1",
            "port": 18883,
            "reconnect_min": reconnect_min,
            "reconnect_max": reconnect_max,
            "keepalive": 0,
        },
        cert_provider=StaticCertProvider(pki.client_bundle()),
        browser=FakeBrowser([]),
    )


async def test_reconnect_logs_throttled_and_reset_on_recovery(pki, caplog, monkeypatch):
    t = _make_transport(pki)
    attempts = 0
    succeed_from = 13  # 12 consecutive failures, then 13th succeeds

    async def fake_connect_once():
        nonlocal attempts
        attempts += 1
        if attempts < succeed_from:
            raise TransportError("hub unreachable")
        t.state = "connected"

    orig_sleep = asyncio.sleep

    async def fake_sleep(_delay: float) -> None:
        await orig_sleep(0)

    monkeypatch.setattr(t, "_connect_once", fake_connect_once)
    monkeypatch.setattr(cm_mod.asyncio, "sleep", fake_sleep)

    caplog.set_level(logging.DEBUG, logger=cm_mod._LOG.name)

    # First connect fails (failure #1), then supervisor runs failures #2..#12 and succeeds on #13.
    await t.start()
    try:
        for _ in range(50):
            if t.state == "connected":
                break
            await orig_sleep(0)
        assert t.state == "connected"
        assert t._consec_fails == 0
    finally:
        t._stopping = True
        if t._supervisor is not None:
            t._supervisor.cancel()
            try:
                await t._supervisor
            except asyncio.CancelledError:
                pass

    warn_msgs = [
        r for r in caplog.records
        if r.name == cm_mod._LOG.name and r.levelno == logging.WARNING
    ]
    debug_msgs = [
        r for r in caplog.records
        if r.name == cm_mod._LOG.name and r.levelno == logging.DEBUG and "failed" in r.getMessage()
    ]
    recovery_msgs = [
        r for r in caplog.records
        if r.name == cm_mod._LOG.name and r.levelno == logging.INFO and "recovered" in r.getMessage()
    ]
    # Failures 1, 2, 3, 10 -> 4 WARNING logs; failures 4..9, 11..12 -> 8 DEBUG logs
    assert len(warn_msgs) == 4
    assert len(debug_msgs) == 8
    assert len(recovery_msgs) == 1

    # After recovery, a new failure logs at WARNING again (counter was reset).
    caplog.clear()
    t._on_connect_failure("reconnect failed", TransportError("down again"))
    new_warns = [r for r in caplog.records if r.name == cm_mod._LOG.name and r.levelno == logging.WARNING]
    assert len(new_warns) == 1
    assert "(1)" in new_warns[0].getMessage()


async def test_backoff_escalates_for_large_reconnect_max(pki, monkeypatch):
    t = _make_transport(pki, reconnect_min=6.0, reconnect_max=60.0)
    sleeps: list[float] = []
    attempts = 0

    async def fake_connect_once():
        nonlocal attempts
        attempts += 1
        if attempts >= 10:
            t._stopping = True
        raise TransportError("offline")

    async def record_sleep(delay: float) -> None:
        sleeps.append(delay)

    monkeypatch.setattr(t, "_connect_once", fake_connect_once)
    monkeypatch.setattr(cm_mod.asyncio, "sleep", record_sleep)

    await t._supervise()
    # After >= 5 consecutive failures, sleep escalates above 60.0 up to 300.0s.
    assert any(s > 60.0 for s in sleeps)
    assert max(sleeps) <= 300.0
    assert sleeps[-1] == 300.0


async def test_backoff_stays_bounded_for_small_test_reconnect_max(pki, monkeypatch):
    t = _make_transport(pki, reconnect_min=0.01, reconnect_max=0.05)
    sleeps: list[float] = []
    attempts = 0

    async def fake_connect_once():
        nonlocal attempts
        attempts += 1
        if attempts >= 10:
            t._stopping = True
        raise TransportError("offline")

    async def record_sleep(delay: float) -> None:
        sleeps.append(delay)

    monkeypatch.setattr(t, "_connect_once", fake_connect_once)
    monkeypatch.setattr(cm_mod.asyncio, "sleep", record_sleep)

    await t._supervise()
    # Spread jitter max is 1.2 * reconnect_max = 0.06
    assert sleeps
    assert max(sleeps) <= 0.05 * 1.2 + 1e-9
