"""Loopback fakes that go down and come back on the same port, plus leak snapshots."""
from __future__ import annotations

import asyncio
import socket
from dataclasses import dataclass

from ..dedup.broker import Broker
from .vclock import VirtualLoop, open_fd_set, open_fds


def free_port() -> int:
    s = socket.socket()
    s.bind(("127.0.0.1", 0))
    port = s.getsockname()[1]
    s.close()
    return port


class FlakyBroker(Broker):
    """The shared-client test broker on a fixed port that can be switched off and on."""

    def __init__(self, port: int | None = None) -> None:
        super().__init__()
        self.port = port or free_port()
        self.accepts = 0

    async def up(self) -> FlakyBroker:
        if self.server is None:
            self.server = await asyncio.start_server(self._count, "127.0.0.1", self.port)
        return self

    async def _count(self, r, w) -> None:
        self.accepts += 1
        await self._client(r, w)

    async def down(self) -> None:
        self.kick()
        if self.server is not None:
            self.server.close()
            await self.server.wait_closed()
            self.server = None

    @property
    def is_up(self) -> bool:
        return self.server is not None


@dataclass
class Snap:
    tasks: int
    timers: int
    fds: int

    @classmethod
    def take(cls, loop: VirtualLoop) -> Snap:
        return cls(len(loop.live_tasks()), loop.pending_timers(), open_fds())

    def within(self, other: Snap, *, tasks: int = 0, timers: int = 1, fds: int = 0) -> bool:
        return (self.tasks <= other.tasks + tasks and self.timers <= other.timers + timers
                and self.fds <= other.fds + fds)


async def real_pause(seconds: float) -> None:
    """Let ``seconds`` of real time pass (threads and the kernel catch up)."""
    import time as _t
    await asyncio.get_running_loop().run_in_executor(None, _t.sleep, seconds)


async def settle(seconds: float = 1.0) -> None:
    """Let a few real loop turns pass (I/O lands) and ``seconds`` of virtual time."""
    for _ in range(5):
        await asyncio.sleep(0)
    await asyncio.sleep(seconds)


class Dials:
    """Records every outgoing TCP / Unix connect as ``(virtual time, target)``."""

    def __init__(self, loop: VirtualLoop, monkeypatch) -> None:
        self.loop = loop
        self.log: list[tuple[float, str]] = []
        real_tcp, real_unix = asyncio.open_connection, asyncio.open_unix_connection

        async def tcp(host=None, port=None, *a, **kw):
            self.log.append((loop.time(), f"{host}:{port}"))
            return await real_tcp(host, port, *a, **kw)

        async def unix(path=None, *a, **kw):
            self.log.append((loop.time(), f"unix:{path}"))
            return await real_unix(path, *a, **kw)

        monkeypatch.setattr(asyncio, "open_connection", tcp)
        monkeypatch.setattr(asyncio, "open_unix_connection", unix)

    def times(self, target: str | None = None, since: float = 0.0) -> list[float]:
        return [t for t, g in self.log if t >= since and (target is None or g == target)]

    @staticmethod
    def gaps(times: list[float]) -> list[float]:
        return [b - a for a, b in zip(times, times[1:])]


def task_names(loop: VirtualLoop) -> list[str]:
    return sorted(f"{t.get_name()}:{getattr(t.get_coro(), '__qualname__', '?')}" for t in loop.live_tasks())


async def cancel_sweep(loop: VirtualLoop, make, *, phase: str = "start", max_k: int = 400,
                       done_streak: int = 3, strict: bool = False) -> list[tuple[int, str]]:
    """Cancel ``start()`` (or ``stop()``) after ``k`` loop turns for k = 0, 1, 2, ... until it
    finishes on its own ``done_streak`` times in a row; then ``stop()`` and check that no task
    and no file descriptor is left. ``strict``: no second ``stop()`` after a cancelled one (or
    after a cancelled start): the object must clean up after itself. Returns the problems found
    as ``(k, what)``."""
    problems: list[tuple[int, str]] = []
    await settle()
    base = Snap.take(loop)
    base_names = task_names(loop)
    base_fds = open_fd_set()
    streak = 0
    # strict stop: k = 0 cancels the task before stop() ran at all, which is not a stop
    for k in range(1 if strict and phase == "stop" else 0, max_k):
        t = make()
        if phase == "stop":
            await t.start()
            await settle(0.5)
        task = asyncio.ensure_future(t.start() if phase == "start" else t.stop())
        for _ in range(k):
            if task.done():
                break
            await asyncio.sleep(0)
        finished = task.done()
        task.cancel()
        res = (await asyncio.gather(task, return_exceptions=True))[0]
        if isinstance(res, BaseException) and not isinstance(res, (asyncio.CancelledError, OSError)):
            problems.append((k, f"{phase} raised {type(res).__name__}: {res}"))
        if not strict or (finished and phase == "start"):
            try:
                await asyncio.wait_for(t.stop(), 30)
            except Exception as exc:  # noqa: BLE001
                problems.append((k, f"stop after cancel raised {type(exc).__name__}"))
        await settle(2.0)
        now = Snap.take(loop)
        if not now.within(base, timers=2):      # executor threads may hold a file a moment
            await real_pause(0.3)
            await settle(2.0)
            now = Snap.take(loop)
        if not now.within(base, timers=2):
            extra = sorted(set(task_names(loop)) - set(base_names))
            problems.append((k, f"left {now} vs {base}: {extra} {describe_fds(open_fd_set() - base_fds)}"))
            await settle(60)
            base = Snap.take(loop)
            base_names = task_names(loop)
            base_fds = open_fd_set()
        streak = streak + 1 if finished else 0
        if streak >= done_streak:
            break
    return problems


def describe_fds(fds) -> list[str]:
    out = []
    for fd in sorted(fds):
        try:
            s = socket.socket(fileno=fd)
        except OSError:
            out.append(f"{fd}:not-a-socket")
            continue
        try:
            try:
                peer = s.getpeername()
            except OSError:
                peer = None
            out.append(f"{fd}:{s.getsockname()}->{peer}")
        finally:
            s.detach()
    return out
