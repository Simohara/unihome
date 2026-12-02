"""Tiny in-process pub/sub. Owned by the integrator."""
from __future__ import annotations

import asyncio
import logging
from collections import defaultdict
from collections.abc import Callable
from typing import Any

_LOG = logging.getLogger(__name__)

# topics
PROP = "prop"              # payload: PropValue
EVENT = "event"            # payload: Event
AVAILABILITY = "avail"     # payload: AvailEvent | (did: str, online: bool, source: TransportKind)
DEVICES = "devices"        # payload: DevicesEvent | (source: TransportKind, list[DeviceInfo])

Handler = Callable[[Any], None]


class AvailEvent(tuple):
    """3-tuple ``(did, online, source)`` carrying an optional ``origin`` instance."""

    origin: Any

    def __new__(
        cls, did: str, online: bool, source: Any, *, origin: Any = None
    ) -> AvailEvent:
        inst = super().__new__(cls, (did, online, source))
        inst.origin = origin
        return inst


class DevicesEvent(tuple):
    """2-tuple ``(source, infos)`` carrying an optional ``origin`` instance."""

    origin: Any

    def __new__(
        cls, source: Any, infos: Any, *, origin: Any = None
    ) -> DevicesEvent:
        inst = super().__new__(cls, (source, infos))
        inst.origin = origin
        return inst


class EventBus:
    """Sync fan-out; handlers must be fast and non-blocking.

    Handlers that need I/O should schedule a task themselves.
    """

    def __init__(self) -> None:
        self._subs: dict[str, list[Handler]] = defaultdict(list)

    def subscribe(self, topic: str, handler: Handler) -> Callable[[], None]:
        self._subs[topic].append(handler)

        def _unsub() -> None:
            try:
                self._subs[topic].remove(handler)
            except ValueError:
                pass

        return _unsub

    def publish(self, topic: str, payload: Any) -> None:
        for h in tuple(self._subs.get(topic, ())):
            try:
                h(payload)
            except Exception:  # one bad handler must not break others
                _LOG.exception("bus handler failed on %s", topic)

    async def wait_for(self, topic: str, pred: Callable[[Any], bool], timeout: float) -> Any:
        fut: asyncio.Future = asyncio.get_running_loop().create_future()

        def _h(p: Any) -> None:
            if not fut.done() and pred(p):
                fut.set_result(p)

        unsub = self.subscribe(topic, _h)
        try:
            return await asyncio.wait_for(fut, timeout)
        finally:
            unsub()
