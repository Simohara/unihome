"""One persistent TCP connection to a ZhongHong gateway: push reader, idle probe, reconnect.

The gateway takes one client at a time and pushes a status frame whenever a unit changes,
so this client keeps exactly one socket open and never polls units. On connect it asks
for the bus list and every unit's status once. When nothing arrived for
``probe_interval`` seconds it sends one "every unit" status query as a health probe;
``max_probe_failures`` unanswered probes in a row close the socket. Reconnects back off
with :class:`unihome.net.backoff.Backoff` (1 s doubling to 60 s, reset after a stable
session).
"""
from __future__ import annotations

import asyncio
import contextlib
import time
from collections.abc import Callable
from dataclasses import dataclass
from typing import Any

from unihome.net.backoff import Backoff, after_session, stable_after
from unihome.net.engine import cancel_task, configure_tcp_socket, finish_cleanup, safe_close_writer

from . import protocol as P

READ_CHUNK = 4096


@dataclass(slots=True)
class ZhongHongConfig:
    host: str
    port: int = P.DEFAULT_PORT
    gateway_addr: int = P.DEFAULT_GATEWAY_ADDR
    name: str = ""
    key: str = ""                       # stable id used in device ids; default host_gw
    connect_timeout: float = 5.0
    probe_interval: float = 60.0        # idle seconds before a health probe
    probe_timeout: float = 10.0         # wait for any frame after a probe
    max_probe_failures: int = 3
    ack_timeout: float = 3.0            # wait for the echo of a write
    stall_timeout: float = 2.0          # a half frame idle this long is skipped
    backoff_min: float = 1.0
    backoff_max: float = 60.0

    @property
    def gateway_key(self) -> str:
        return self.key or f"{self.host}_{self.gateway_addr}"


class ZhongHongClient:
    """Async gateway session. Callbacks run on the event loop and must not block.

    ``on_frame(frame)`` gets every checked frame; ``on_state(connected, error)`` fires on
    every connect and disconnect; ``on_rtt(ms)`` after each answered health probe.
    """

    def __init__(self, cfg: ZhongHongConfig, *,
                 on_frame: Callable[[P.Frame], None],
                 on_state: Callable[[bool, str], None] | None = None,
                 on_rtt: Callable[[float], None] | None = None,
                 clock: Callable[[], float] = time.monotonic,
                 open_connection: Callable[..., Any] | None = None) -> None:
        self.cfg = cfg
        self._on_frame = on_frame
        self._on_state = on_state or (lambda _c, _e: None)
        self._on_rtt = on_rtt or (lambda _ms: None)
        self._clock = clock
        self._open = open_connection or asyncio.open_connection
        self._backoff = Backoff(cfg.backoff_min, cfg.backoff_max, jitter="spread")
        self._reader: asyncio.StreamReader | None = None
        self._writer: asyncio.StreamWriter | None = None
        self._task: asyncio.Task[None] | None = None
        self._stopped = True
        self._send_lock = asyncio.Lock()
        self._acks: dict[bytes, asyncio.Future[None]] = {}
        self._rx = asyncio.Event()
        self.connected = False
        self.last_rx: float | None = None
        self.sessions = 0
        self.frames = 0
        self.probes = 0
        self.probe_failures = 0
        self.last_probe_rtt_ms: float | None = None
        self.decoder = P.FrameReader(cfg.gateway_addr)

    # -------------------------------------------------------------- lifecycle

    @property
    def running(self) -> bool:
        return self._task is not None and not self._task.done()

    async def start(self) -> None:
        if not self._stopped:
            return
        self._stopped = False
        self._task = asyncio.get_running_loop().create_task(
            self._run(), name=f"zhonghong:{self.cfg.gateway_key}")

    async def stop(self) -> None:
        self._stopped = True
        task, self._task = self._task, None
        await finish_cleanup(self._shutdown(task))

    async def _shutdown(self, task: asyncio.Task[None] | None) -> None:
        await cancel_task(task)
        await self._close_with("")

    # -------------------------------------------------------------- session loop

    async def _run(self) -> None:
        while not self._stopped:
            t0 = self._clock()
            err = ""
            try:
                await self._session()
            except asyncio.CancelledError:
                raise
            except Exception as exc:     # every failure ends the session; we retry below
                err = f"{type(exc).__name__}: {exc}" if str(exc) else type(exc).__name__
            await self._close_with(err)
            if self._stopped:
                break
            lasted = self._clock() - t0
            delay = after_session(self._backoff, lasted,
                                  stable_s=stable_after(self.cfg.backoff_max),
                                  settle_s=self.cfg.backoff_min)
            await asyncio.sleep(delay)

    async def _close_with(self, err: str) -> None:
        was = self.connected
        self.connected = False
        if was:
            self._on_state(False, err or "closed")
        elif err:
            self._on_state(False, err)
        writer, self._writer = self._writer, None
        self._reader = None
        for fut in self._acks.values():
            if not fut.done():
                fut.set_exception(ConnectionError(err or "zhonghong gateway connection closed"))
        self._acks.clear()
        await safe_close_writer(writer)

    async def _session(self) -> None:
        cfg = self.cfg
        reader, writer = await asyncio.wait_for(self._open(cfg.host, cfg.port),
                                                cfg.connect_timeout)
        self._reader, self._writer = reader, writer
        configure_tcp_socket(writer)
        self.decoder = P.FrameReader(cfg.gateway_addr)
        self.sessions += 1
        self.probe_failures = 0
        self.last_rx = self._clock()
        self.connected = True
        self._on_state(True, "")
        await self._write(P.query_bus(cfg.gateway_addr))
        await self._write(P.query_all(cfg.gateway_addr))
        reader_task = asyncio.ensure_future(self._read_loop(reader))
        probe_task = asyncio.ensure_future(self._probe_loop())
        try:
            done, _ = await asyncio.wait({reader_task, probe_task},
                                         return_when=asyncio.FIRST_COMPLETED)
            for t in done:
                exc = t.exception()
                if exc is not None:
                    raise exc
            raise ConnectionError("zhonghong session ended")
        finally:
            await cancel_task(reader_task)
            await cancel_task(probe_task)

    async def _read_loop(self, reader: asyncio.StreamReader) -> None:
        while True:
            if self.decoder.pending:
                try:
                    chunk = await asyncio.wait_for(reader.read(READ_CHUNK), self.cfg.stall_timeout)
                except TimeoutError:
                    self._deliver(self.decoder.resync())
                    continue
            else:
                chunk = await reader.read(READ_CHUNK)
            if not chunk:
                raise ConnectionResetError("gateway closed the connection")
            self.last_rx = self._clock()
            self._rx.set()
            self._deliver(self.decoder.feed(chunk))

    def _deliver(self, frames: list[P.Frame]) -> None:
        for f in frames:
            self.frames += 1
            if f.function in P.CONTROL_FUNCTIONS:
                fut = self._acks.pop(f.raw, None)
                if fut is not None and not fut.done():
                    fut.set_result(None)
            try:
                self._on_frame(f)
            except Exception:            # a consumer bug must not kill the socket
                continue

    async def _probe_loop(self) -> None:
        cfg = self.cfg
        while True:
            idle = self._clock() - (self.last_rx or 0.0)
            if idle < cfg.probe_interval:
                await asyncio.sleep(cfg.probe_interval - idle)
                continue
            sent = self._clock()
            self.probes += 1
            self._rx.clear()
            await self._write(P.query_all(cfg.gateway_addr))
            try:
                await asyncio.wait_for(self._rx.wait(), cfg.probe_timeout)
            except TimeoutError:
                self.probe_failures += 1
                if self.probe_failures >= cfg.max_probe_failures:
                    raise TimeoutError(
                        f"no answer to {self.probe_failures} health probes") from None
                continue                 # last_rx is still old: the next probe goes at once
            self.probe_failures = 0
            self.last_probe_rtt_ms = max(0.0, (self._clock() - sent) * 1000.0)
            self._on_rtt(self.last_probe_rtt_ms)

    # -------------------------------------------------------------- sending

    async def _write(self, data: bytes) -> None:
        writer = self._writer
        if writer is None:
            raise ConnectionError("zhonghong gateway not connected")
        async with self._send_lock:
            writer.write(data)
            await asyncio.wait_for(writer.drain(), self.cfg.ack_timeout)

    async def send_command(self, function: int, value: int, outdoor: int, indoor: int) -> float:
        """Write one value and wait for the gateway's echo. Returns the round trip in ms.

        Raises ``ConnectionError`` when not connected and ``TimeoutError`` when no echo came.
        """
        if not self.connected or self._writer is None:
            raise ConnectionError("zhonghong gateway not connected")
        frame = P.command(self.cfg.gateway_addr, function, value, outdoor, indoor)
        loop = asyncio.get_running_loop()
        fut = self._acks.get(frame)
        if fut is None or fut.done():
            fut = loop.create_future()
            self._acks[frame] = fut
        t0 = self._clock()
        await self._write(frame)
        try:
            await asyncio.wait_for(asyncio.shield(fut), self.cfg.ack_timeout)
        except TimeoutError:
            if self._acks.get(frame) is fut:
                del self._acks[frame]
            with contextlib.suppress(asyncio.InvalidStateError):
                fut.cancel()
            raise TimeoutError("zhonghong gateway did not echo the write") from None
        return max(0.0, (self._clock() - t0) * 1000.0)

    async def query_unit(self, outdoor: int, indoor: int) -> None:
        """One status query for one unit (used only for a unit with no state yet)."""
        await self._write(P.query_one(self.cfg.gateway_addr, outdoor, indoor))

    def stats(self) -> dict[str, Any]:
        return {"sessions": self.sessions, "frames": self.frames, "probes": self.probes,
                "probe_failures": self.probe_failures, "dropped_bytes": self.decoder.dropped,
                "connected": self.connected}
