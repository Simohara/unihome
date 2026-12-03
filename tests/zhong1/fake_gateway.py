"""Loopback-only fake ZhongHong gateway that answers with hand-written frames.

Binds 127.0.0.1 on a free port. Nothing here was captured from a real device: frames are
built from the documented layout (see docs/zhonghong.md).
"""
from __future__ import annotations

import asyncio
from dataclasses import dataclass

from unihome.platforms.zhonghong import protocol as P


@dataclass
class FakeUnit:
    outdoor: int
    indoor: int
    on: int = 0
    target: int = 24
    mode: int = 0x01
    fan: int = 0x04
    room: int = 27
    error: int = 0

    def record(self) -> bytes:
        return bytes((self.outdoor, self.indoor, self.on, self.target, self.mode, self.fan,
                      self.room, self.error, 0, 0))


def status_frame(gw: int, control: int, units: list[FakeUnit]) -> bytes:
    return P.build(gw, P.FN_STATUS, control, len(units), b"".join(u.record() for u in units))


def bus_frame(gw: int, units: list[FakeUnit]) -> bytes:
    return P.build(gw, P.FN_STATUS, P.ST_BUS, len(units),
                   b"".join(bytes((u.outdoor, u.indoor, 1)) for u in units))


class FakeGateway:
    def __init__(self, units: list[FakeUnit], gw: int = 1) -> None:
        self.gw = gw
        self.units = {(u.outdoor, u.indoor): u for u in units}
        self.received: list[bytes] = []
        self.connections = 0
        self.live = 0
        self.max_live = 0
        self.echo = True             # echo control frames
        self.push_on_write = True    # push a status frame after a write
        self.apply_writes = True     # unit really changes on a write
        self.answer_queries = True   # answer status queries (False = silent gateway)
        self.answer_bus = True
        self._server: asyncio.base_events.Server | None = None
        self._writers: list[asyncio.StreamWriter] = []
        self.port = 0

    async def start(self) -> FakeGateway:
        self._server = await asyncio.start_server(self._client, "127.0.0.1", 0)
        self.port = self._server.sockets[0].getsockname()[1]
        return self

    async def stop(self) -> None:
        await self.drop()
        if self._server is not None:
            self._server.close()
            await self._server.wait_closed()
            self._server = None

    async def drop(self) -> None:
        for w in list(self._writers):
            w.close()
        self._writers.clear()
        await asyncio.sleep(0)

    async def push(self, data: bytes) -> None:
        for w in list(self._writers):
            w.write(data)
            await w.drain()

    async def push_unit(self, addr: tuple[int, int], **changes: int) -> None:
        u = self.units[addr]
        for k, v in changes.items():
            setattr(u, k, v)
        await self.push(status_frame(self.gw, P.ST_ONE, [u]))

    def requests(self, function: int, control: int | None = None) -> list[bytes]:
        return [r for r in self.received
                if r[1] == function and (control is None or r[2] == control)]

    async def _client(self, reader: asyncio.StreamReader, writer: asyncio.StreamWriter) -> None:
        self.connections += 1
        self.live += 1
        self.max_live = max(self.max_live, self.live)
        self._writers.append(writer)
        buf = bytearray()
        try:
            while True:
                chunk = await reader.read(1024)
                if not chunk:
                    break
                buf += chunk
                while len(buf) >= 7:          # every request we accept is 7 bytes
                    req, buf = bytes(buf[:7]), buf[7:]
                    self.received.append(req)
                    await self._handle(req, writer)
        except (ConnectionError, OSError):
            pass
        finally:
            self.live -= 1
            if writer in self._writers:
                self._writers.remove(writer)
            writer.close()

    async def _handle(self, req: bytes, writer: asyncio.StreamWriter) -> None:
        gw, fn, ctl = req[0], req[1], req[2]
        units = list(self.units.values())
        if fn == P.FN_STATUS:
            if ctl == P.ST_BUS and self.answer_bus and self.answer_queries:
                writer.write(bus_frame(gw, units))
            elif ctl == P.ST_ALL and self.answer_queries:
                writer.write(status_frame(gw, P.ST_ALL, units))
            elif ctl == P.ST_ONE and self.answer_queries:
                u = self.units.get((req[4], req[5]))
                if u is not None:
                    writer.write(status_frame(gw, P.ST_ONE, [u]))
        elif fn in P.CONTROL_FUNCTIONS:
            if self.echo:
                writer.write(req)
            u = self.units.get((req[4], req[5]))
            if u is not None and self.apply_writes:
                attr = {P.FN_POWER: "on", P.FN_TARGET: "target", P.FN_MODE: "mode",
                        P.FN_FAN: "fan"}[fn]
                setattr(u, attr, ctl)
            if u is not None and self.push_on_write:
                writer.write(status_frame(gw, P.ST_ONE, [u]))
        await writer.drain()
