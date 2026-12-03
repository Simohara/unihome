"""Loopback fakes that go down and come back on the same port, plus leak snapshots."""
from __future__ import annotations

import asyncio
import socket
from dataclasses import dataclass

from ..dedup.broker import Broker
from .vclock import VirtualLoop, open_fds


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
