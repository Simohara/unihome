"""Tests for unified connection engine primitives in unihome.net.engine."""
from __future__ import annotations

import asyncio
import contextlib
from types import SimpleNamespace

import pytest

from unihome.net import (
    Backoff,
    ReconnectingRunner,
    cancel_task,
    cancel_tasks,
    chunked,
    extended_delay,
    record_connected,
    record_error,
    record_rtt,
    safe_close_writer,
    tcp_probe,
)


def test_record_rtt_and_error() -> None:
    health = SimpleNamespace(
        connected=False,
        rtt_ms_ewma=None,
        errors=0,
        last_error="",
        last_ok=None,
        state="idle",
    )
    record_rtt(health, 10.0, alpha=0.5, clock=lambda: 100.0, update_state=True)
    assert health.rtt_ms_ewma == 10.0
    assert health.last_ok == 100.0
    assert health.connected is True
    assert health.state == "connected"

    # preserve_existing=True does not overwrite populated EWMA
    record_rtt(health, 500.0, preserve_existing=True, clock=lambda: 105.0)
    assert health.rtt_ms_ewma == 10.0
    assert health.last_ok == 105.0

    # Normal smoothing
    record_rtt(health, 20.0, alpha=0.5, clock=lambda: 110.0)
    assert health.rtt_ms_ewma == 15.0

    record_error(health, RuntimeError("boom"), count=True, disconnect=True)
    assert health.errors == 1
    assert health.last_error == "boom"
    assert health.connected is False
    assert health.state == "error"


@pytest.mark.asyncio
async def test_tcp_probe_and_cancel_task() -> None:
    async def _close_conn(_r, w) -> None:
        w.close()
        with contextlib.suppress(Exception):
            await w.wait_closed()

    srv = await asyncio.start_server(_close_conn, "127.0.0.1", 0)
    port = srv.sockets[0].getsockname()[1]
    try:
        rtt = await tcp_probe("127.0.0.1", port, timeout=1.0)
        assert rtt is not None and rtt >= 0.0
    finally:
        srv.close()
        await asyncio.wait_for(srv.wait_closed(), timeout=2.0)

    assert await tcp_probe("127.0.0.1", port, timeout=0.2) is None

    t = asyncio.get_running_loop().create_task(asyncio.sleep(10))
    await cancel_task(t)
    assert t.cancelled() or t.done()


@pytest.mark.asyncio
async def test_reconnecting_runner_recovers_and_stops() -> None:
    attempts = 0
    errors: list[str] = []
    ready = asyncio.Event()

    async def session() -> None:
        nonlocal attempts
        attempts += 1
        if attempts == 1:
            raise OSError("transient")
        runner.reset_backoff()
        ready.set()
        await asyncio.sleep(5)

    runner = ReconnectingRunner(
        session,
        backoff=Backoff(0.02, 0.05, jitter="none"),
        on_error=lambda e: errors.append(str(e)),
    )
    await runner.start()
    await asyncio.wait_for(ready.wait(), timeout=1.0)
    assert attempts == 2
    assert errors == ["transient"]
    assert runner.running is True
    await runner.stop()
    assert runner.running is False


def test_extended_delay_chunked_and_record_connected() -> None:
    b = Backoff(1.0, 60.0, jitter="none")
    b.attempt = 10
    assert extended_delay(b, 4) == 60.0
    assert extended_delay(b, 5) == 60.0
    assert extended_delay(b, 6) == 120.0
    assert extended_delay(b, 8) == 300.0
    assert extended_delay(b, 20) == 300.0
    # Small max_s stays bounded
    small = Backoff(0.01, 0.05, jitter="none")
    assert extended_delay(small, 10) == 0.01

    assert list(chunked([1, 2, 3, 4, 5], 2)) == [[1, 2], [3, 4], [5]]
    assert list(chunked([], 3)) == []

    h = SimpleNamespace(connected=False, state="idle", last_error="err", last_ok=None)
    record_connected(h, clock=lambda: 42.0)
    assert h.connected is True and h.state == "connected" and h.last_error == "" and h.last_ok == 42.0


@pytest.mark.asyncio
async def test_safe_close_writer_and_cancel_tasks() -> None:
    closed = []

    class _FakeWriter:
        def close(self) -> None:
            closed.append("close")

        async def wait_closed(self) -> None:
            await asyncio.sleep(10)

    await safe_close_writer(_FakeWriter(), timeout=0.02)  # type: ignore[arg-type]
    assert closed == ["close"]
    await safe_close_writer(None)

    t1 = asyncio.get_running_loop().create_task(asyncio.sleep(10))
    t2 = asyncio.get_running_loop().create_task(asyncio.sleep(10))
    await cancel_tasks([t1, None, t2], exclude_current=False)
    assert t1.done() and t2.done()


@pytest.mark.asyncio
async def test_mqtt_client_unsubscribe_many() -> None:
    from unihome.net.mqtt import MqttClient

    sent_batches: list[list[str]] = []

    class _FakeSession:
        connected = True

        async def unsubscribe(self, filters: list[str]) -> None:
            sent_batches.append(list(filters))

    c = MqttClient("127.0.0.1", client_id="cid", subscribe_chunk=2)
    for t in ("t/1", "t/2", "t/3", "t/4", "t/5"):
        c.add_subscription(t, 1)
    c._connected.set()
    c.session = _FakeSession()  # type: ignore[assignment]
    await c.unsubscribe_many(["t/1", "t/2", "t/3", "t/4", "t/5", "t/1"])
    assert sent_batches == [["t/1", "t/2"], ["t/3", "t/4"], ["t/5"]]
    assert c._subs == {}
