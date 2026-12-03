"""Shared helper utilities for UniHome transport implementations."""
from __future__ import annotations

import time
from collections.abc import Callable, Iterable
from typing import Any

from unihome.net.engine import record_connected, record_error


def normalize_excluded(excluded: Iterable[str]) -> set[str]:
    """Normalize an iterable of excluded DIDs into a clean set of non-empty strings."""
    return {str(x) for x in excluded if x}


def parse_devices_bus_payload(payload: Any) -> tuple[Any, list[Any]] | None:
    """Unpack ``(source, devices)`` from a ``DEVICES`` bus payload, or None if invalid."""
    try:
        source, devices = payload
    except (TypeError, ValueError):
        return None
    if devices is None:
        return source, []
    return source, list(devices)


def mark_connected(
    transport: Any,
    *,
    state: str = "connected",
    clock: Callable[[], float] | None = time.monotonic,
) -> None:
    """Mark *transport* connected, clearing ``_last_error`` (if present) and health error."""
    if hasattr(transport, "_last_error"):
        transport._last_error = ""
    record_connected(transport.health, state=state, clock=clock)


def mark_error(
    transport: Any,
    err: BaseException | str,
    *,
    count: bool = True,
    disconnect: bool = False,
    err_type: str | None = None,
) -> None:
    """Record an error on *transport*'s health and optional ``_last_error`` attribute."""
    record_error(transport.health, err, count=count, disconnect=disconnect, err_type=err_type)
    if hasattr(transport, "_last_error"):
        transport._last_error = transport.health.last_error


__all__ = [
    "mark_connected",
    "mark_error",
    "normalize_excluded",
    "parse_devices_bus_payload",
]
