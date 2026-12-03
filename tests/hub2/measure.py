"""Latency probes for the central hub path (docs/perf.md ``## R12 hub2``).

Each probe drives the real HA runtime on a :class:`RealisticHub`. Times are wall clock
(``time.perf_counter``) in ms. ``UNIHOME_HUB2_SCALE`` (default 0.05 in the normal suite)
scales every device time; the perf.md numbers use 1.0. ``UNIHOME_HUB2_TIMINGS=<file>``
appends one JSON line per probe.
"""
from __future__ import annotations

import asyncio
import json
import os
import statistics
import time
from typing import Any

from ..te2e.helpers import until

SCALE = float(os.environ.get("UNIHOME_HUB2_SCALE", "0.05"))


def record(probe: str, **values: Any) -> None:
    path = os.environ.get("UNIHOME_HUB2_TIMINGS")
    if not path:
        return
    with open(path, "a", encoding="utf-8") as f:
        f.write(json.dumps({"probe": probe, "scale": SCALE, **values}, sort_keys=True) + "\n")


class StateLog:
    """Records every HA state write of one entity as (perf_counter, is_on)."""

    def __init__(self, ent: Any) -> None:
        self.ent = ent
        self.rows: list[tuple[float, Any]] = []
        orig = ent.async_write_ha_state

        def write() -> None:
            self.rows.append((time.perf_counter(), ent.is_on))
            orig()

        ent.async_write_ha_state = write

    def first(self, value: Any, since: float) -> float | None:
        for t, v in self.rows:
            if t >= since and v == value:
                return (t - since) * 1000.0
        return None


def on_off_entity(home: Any, entry: Any, did: str) -> Any:
    """The entity of ``did`` whose ``on`` role is prop 2.1."""
    for ent in home.entities(entry).values():
        if ent.did != did or not hasattr(ent, "async_turn_on"):
            continue
        ref = (getattr(ent.desc, "props", None) or {}).get("on") or \
            (getattr(ent.desc, "props", None) or {}).get("value")
        if ref is not None and (int(ref.siid), int(ref.piid)) == (2, 1):
            return ent
    raise LookupError(did)


async def settle(rt: Any, timeout: float = 120.0) -> None:
    """Wait until the boot-time reads are done."""
    await until(lambda: not rt._refreshing and rt._refreshed, timeout, 0.05)
    await asyncio.sleep(0.05)


async def write_to_state(home: Any, entry: Any, did: str, n: int = 5) -> list[float]:
    ent = on_off_entity(home, entry, did)
    log = StateLog(ent)
    out: list[float] = []
    value = bool(ent.is_on)
    for _ in range(n):
        value = not value
        t0 = time.perf_counter()
        await (ent.async_turn_on() if value else ent.async_turn_off())
        await until(lambda v=value, t=t0: log.first(v, t) is not None, 5.0, 0.001)
        ms = log.first(value, t0)
        assert ms is not None
        out.append(ms)
        await asyncio.sleep(0.15 * SCALE + 0.02)   # let the echo land before the next one
    return out


async def change_to_state(home: Any, entry: Any, did: str, n: int = 5) -> list[float]:
    ent = on_off_entity(home, entry, did)
    log = StateLog(ent)
    out: list[float] = []
    value = bool(ent.is_on)
    for _ in range(n):
        value = not value
        t0 = time.perf_counter()
        await home.hub.change(did, 2, 1, value)
        ok = await until(lambda v=value, t=t0: log.first(v, t) is not None, 2.0, 0.001)
        out.append(log.first(value, t0) if ok else float("inf"))
    return out


async def refresh_one(rt: Any, did: str, n: int = 3) -> list[float]:
    out = []
    for _ in range(n):
        t0 = time.perf_counter()
        await rt.hub.refresh(did)
        out.append((time.perf_counter() - t0) * 1000.0)
    return out


async def refresh_all(rt: Any, dids: list[str]) -> tuple[float, int, int]:
    """Refresh every device at once: (ms, devices that failed, props that came back bad)."""
    t0 = time.perf_counter()
    res = await asyncio.gather(*(rt.hub.refresh(d) for d in dids), return_exceptions=True)
    ms = (time.perf_counter() - t0) * 1000.0
    failed = sum(1 for r in res if isinstance(r, BaseException))
    bad = sum(1 for r in res if not isinstance(r, BaseException) for pv in r if pv.code != 0)
    return ms, failed, bad


def med(xs: list[float]) -> float:
    return round(statistics.median(xs), 1)


async def refresh_all_bounded(rt: Any, dids: list[str], limit: int = 4) -> tuple[float, int, int]:
    """Refresh every device, ``limit`` at a time like the runtime's boot read and poll loop."""
    sem = asyncio.Semaphore(limit)

    async def one(d: str) -> Any:
        async with sem:
            return await rt.hub.refresh(d)

    t0 = time.perf_counter()
    res = await asyncio.gather(*(one(d) for d in dids), return_exceptions=True)
    ms = (time.perf_counter() - t0) * 1000.0
    failed = sum(1 for r in res if isinstance(r, BaseException))
    bad = sum(1 for r in res if not isinstance(r, BaseException) for pv in r if pv.code != 0)
    return ms, failed, bad
