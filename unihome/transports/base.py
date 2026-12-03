"""Transport contract. Owned by the integrator; lanes implement, never edit."""
from __future__ import annotations

import abc
import time
from collections.abc import Callable, Iterable
from dataclasses import dataclass

from unihome.core.bus import EventBus
from unihome.core.types import (
    ActionCall,
    DeviceInfo,
    PropKey,
    PropValue,
    TransportHealth as _BaseTransportHealth,
    TransportKind,
)
from unihome.net.engine import record_error, record_rtt


@dataclass(slots=True)
class TransportHealth(_BaseTransportHealth):
    """Transport health snapshot with optional per-instance identifier."""

    instance_id: str = ""


class TransportError(Exception):
    """Transport could not complete; router may fail over."""


class AmbiguousTransportError(TransportError):
    """Request may already have been sent; retrying a non-idempotent action is unsafe."""


class NotSupported(TransportError):
    """This transport cannot reach this device; router skips it silently."""


#: MIoT codes that say the cloud or hub answered, and the device behind it did not:
#: -704042011 device offline, -704083036 device did not answer in time. They describe the
#: device, never the path, so they are not path errors and never open a circuit.
DEVICE_OFFLINE_CODES = frozenset({-704042011, -704083036})


class DeviceOffline(TransportError):
    """The path works but the device behind it is offline (``code`` is the MIoT code).

    The router may still try another path; it counts neither as a path error nor as a
    circuit-breaker failure, and the transport's health does not change."""

    code: int | None = None

    def __init__(self, msg: str = "", *, code: int | None = None) -> None:
        super().__init__(msg)
        self.code = code


class Transport(abc.ABC):
    kind: TransportKind
    #: Keys one full-device read should send in a single ``get_props`` call. ``None`` keeps
    #: the caller's default. A path that pays a whole network round trip per call (cloud)
    #: sets it high so a refresh is one call, not one per few keys.
    read_batch: int | None = None

    def __init__(self, bus: EventBus) -> None:
        self.bus = bus
        self.health = TransportHealth(kind=self.kind)

    # lifecycle
    @abc.abstractmethod
    async def start(self) -> None: ...

    @abc.abstractmethod
    async def stop(self) -> None: ...

    # discovery
    @abc.abstractmethod
    async def list_devices(self) -> list[DeviceInfo]:
        """Devices this transport can reach right now."""

    @abc.abstractmethod
    def can_reach(self, did: str) -> bool:
        """Cheap, sync check used by the router. No I/O."""

    # control
    @abc.abstractmethod
    async def get_props(self, keys: Iterable[PropKey]) -> list[PropValue]: ...

    @abc.abstractmethod
    async def set_props(self, values: Iterable[PropValue]) -> list[PropValue]:
        """Return one PropValue per input, code != 0 on per-prop failure."""

    @abc.abstractmethod
    async def call_action(self, call: ActionCall) -> dict: ...

    async def ping(self, did: str | None = None) -> float:
        """Cheap liveness probe; returns RTT in ms. Default: unsupported, so
        the router falls back to probing with a real request."""
        raise NotSupported("ping")

    # push: transports publish PropValue / Event / availability on self.bus
    @property
    def supports_push(self) -> bool:
        return False

    # shared health helpers
    def _record_rtt(
        self,
        rtt_ms: float,
        *,
        alpha: float = 0.3,
        preserve_existing: bool = False,
        clock: Callable[[], float] | None = time.monotonic,
        update_state: bool = False,
    ) -> float:
        return record_rtt(
            self.health,
            rtt_ms,
            alpha=alpha,
            preserve_existing=preserve_existing,
            clock=clock,
            update_state=update_state,
        )

    def _record_error(
        self,
        err: BaseException | str,
        *,
        count: bool = True,
        disconnect: bool = False,
        err_type: str | None = None,
    ) -> None:
        record_error(self.health, err, count=count, disconnect=disconnect, err_type=err_type)
