"""Shared internal utilities for the UniHome Home Assistant integration."""
from __future__ import annotations

import asyncio
import functools
import inspect
from collections.abc import Callable
from typing import Any

from .const import LIVE_KEYS, merged_options


def accepts_kw(fn: Any, name: str) -> bool:
    """Return True when ``fn`` accepts keyword argument ``name`` or ``**kwargs``."""
    try:
        params = inspect.signature(fn).parameters
    except (TypeError, ValueError):
        return False
    return name in params or any(p.kind is inspect.Parameter.VAR_KEYWORD for p in params.values())


async def maybe_await(v: Any) -> Any:
    """Await ``v`` if awaitable, otherwise return it directly."""
    if inspect.isawaitable(v):
        return await v
    return v


async def close_obj(obj: Any) -> None:
    """Best-effort close of sync or async ``obj.close()``."""
    close = getattr(obj, "close", None)
    if callable(close):
        try:
            await maybe_await(close())
        except Exception:
            pass


async def run_blocking(hass: Any, fn: Callable[..., Any], *args: Any, **kwargs: Any) -> Any:
    """Run blocking work on HA's executor with ``asyncio.to_thread`` fallback."""
    call = functools.partial(fn, *args, **kwargs) if kwargs else fn
    pos = () if kwargs else args
    executor = getattr(hass, "async_add_executor_job", None)
    if callable(executor):
        return await executor(call, *pos)
    return await asyncio.to_thread(call, *pos)


def stack_options(options: Any) -> dict[str, Any]:
    """Return merged options stripped of ``LIVE_KEYS`` (keys that don't need stack reload)."""
    return {k: v for k, v in merged_options(dict(options or {})).items() if k not in LIVE_KEYS}


def update_entry_options(hass: Any, entry: Any, **updates: Any) -> dict[str, Any]:
    """Merge ``updates`` into ``entry.options`` via ``hass.config_entries.async_update_entry``."""
    new_opts = {**dict(getattr(entry, "options", None) or {}), **updates}
    hass.config_entries.async_update_entry(entry, options=new_opts)
    return new_opts
