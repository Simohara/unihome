"""ZhongHong (中宏/中弘) VRF air-conditioning gateway platform.

One gateway, typed in by the user (host, port 9999, gateway address 1), reaches every
indoor unit on its RS-485 bus; each unit becomes an HA ``climate`` entity. There is no
discovery: the platform never scans the LAN. Options (``options["platforms"]``)::

    {"zhonghong": {"enabled": true,
                   "transports": {"tcp": [{"host": "10.0.0.9", "port": 9999,
                                           "gateway_addr": 1}]}}}

The protocol was learned from the Apache-2.0 driver ``zhong-hong-hvac`` and Home
Assistant's ``zhong_hong`` platform and written anew here; nothing is vendored.
"""
from __future__ import annotations

from collections.abc import Mapping
from typing import Any

from unihome.core.bus import EventBus
from unihome.core.types import TransportKind
from unihome.platforms.base import DeviceCatalog, DeviceModel, Platform, TransportSpec
from unihome.transports.base import Transport

from . import protocol
from .client import ZhongHongClient, ZhongHongConfig
from .converter import MODEL, SPEC_DOC, URN, ZhongHongConverter
from .transport import ZhongHongTransport, register_spec

__all__ = [
    "MODEL",
    "SPEC_DOC",
    "URN",
    "ZhongHongClient",
    "ZhongHongConfig",
    "ZhongHongConverter",
    "ZhongHongPlatform",
    "ZhongHongTransport",
    "entry_platform_options",
    "platform",
    "protocol",
    "register_spec",
]

#: keys of the per-gateway transport options
_TIMING_KEYS = ("connect_timeout", "probe_interval", "probe_timeout", "ack_timeout")


def _units(raw: Any) -> list[tuple[int, int, str]]:
    """Optional pre-declared units ``[{"outdoor": 1, "indoor": 2, "name": ".."}, "1-3"]``."""
    out: list[tuple[int, int, str]] = []
    for item in raw or ():
        if isinstance(item, str):
            a, _, b = item.partition("-")
            if a.isdigit() and b.isdigit():
                out.append((int(a), int(b), ""))
        elif isinstance(item, Mapping):
            try:
                o, i = int(item["outdoor"]), int(item["indoor"])
            except (KeyError, TypeError, ValueError):
                continue
            out.append((o, i, str(item.get("name") or "")))
    return [u for u in out if 0 <= u[0] <= 255 and 0 <= u[1] <= 255]


class ZhongHongPlatform(Platform):
    name = "zhonghong"
    title = "ZhongHong VRF"
    version = "1"

    def __init__(self) -> None:
        self._specs = (
            TransportSpec("tcp", TransportKind.MIIO_LAN, self._make_tcp, local=True, push=True,
                          requires=("host",),
                          description="ZhongHong VRF gateway, one persistent TCP socket (9999)"),
        )
        self._converter = ZhongHongConverter()
        self._catalog = DeviceCatalog((
            DeviceModel(model=MODEL, name="ZhongHong VRF indoor unit", vendor="ZhongHong",
                        role="device", family="VRF", protocol="rs485", transports=("tcp",),
                        converter=self._converter.name),
        ))

    def transports(self) -> tuple[TransportSpec, ...]:
        return self._specs

    def catalog(self) -> DeviceCatalog:
        return self._catalog

    def converters(self) -> dict[str, ZhongHongConverter]:
        return {self._converter.name: self._converter}

    def _make_tcp(self, bus: EventBus, opts: Mapping[str, Any], providers: Any) -> Transport:
        port = int(opts.get("port") or protocol.DEFAULT_PORT)
        gw = int(opts.get("gateway_addr", protocol.DEFAULT_GATEWAY_ADDR))
        if not 1 <= port <= 65535 or not 0 <= gw <= 255:
            raise ValueError("zhonghong port or gateway address out of range")
        cfg = ZhongHongConfig(host=str(opts["host"]).strip(), port=port, gateway_addr=gw,
                              name=str(opts.get("name") or ""), key=str(opts.get("id") or ""))
        for k in _TIMING_KEYS:
            if k in opts:
                setattr(cfg, k, float(opts[k]))
        loader = getattr(providers, "spec_loader", None) if providers is not None else None
        if loader is None and isinstance(providers, Mapping):
            loader = providers.get("spec_loader")
        return ZhongHongTransport(bus, cfg, units=_units(opts.get("units")), spec_loader=loader)


def entry_platform_options(options: Mapping[str, Any]) -> dict[str, Any] | None:
    """``options["zhonghong"]`` (the panel section) -> the ``platforms["zhonghong"]`` entry.

    Off unless a host is set; ``enabled: false`` turns it off with the host kept."""
    zh = options.get("zhonghong") if isinstance(options.get("zhonghong"), Mapping) else {}
    host = str(zh.get("host") or "").strip()
    if not host or zh.get("enabled") is False:
        return None
    t: dict[str, Any] = {"host": host, "port": int(zh.get("port") or protocol.DEFAULT_PORT),
                         "gateway_addr": int(zh.get("gateway_addr",
                                                    protocol.DEFAULT_GATEWAY_ADDR))}
    if zh.get("units"):
        t["units"] = list(zh["units"])
    return {"enabled": True, "transports": {"tcp": [t]}}


platform = ZhongHongPlatform()
