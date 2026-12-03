"""ZhongHong wiring: registry, platforms option, panel settings, stack -> hub -> climate."""
from __future__ import annotations

import asyncio
import re
import time
from pathlib import Path

import pytest

from unihome.core.bus import EventBus
from unihome.core.entities import Platform as EP
from unihome.core.spec import SpecLoader
from unihome.core.types import PropKey
from unihome.platforms import build_platform_transports, default_registry
from unihome.platforms.zhonghong import (
    ZhongHongTransport,
    entry_platform_options,
    platform,
)
from unihome.platforms.zhonghong import converter as C
from unihome.stack import Providers, StackParts, build_stack

from .fake_gateway import FakeGateway, FakeUnit

PKG = Path(__file__).resolve().parents[2] / "unihome" / "platforms" / "zhonghong"


async def until(cond, timeout: float = 3.0) -> None:
    end = time.monotonic() + timeout
    while not cond():
        if time.monotonic() > end:
            raise AssertionError("condition not met in time")
        await asyncio.sleep(0.01)


def test_builtin_registry_has_zhonghong_without_discovery() -> None:
    reg = default_registry(entry_points=lambda group: [])
    assert "zhonghong" in reg.names()
    p = reg.get("zhonghong")
    assert p.discovery() == ()                      # never scans the LAN
    d = p.describe()
    assert d["transports"][0]["name"] == "tcp" and d["transports"][0]["push"] is True
    assert reg.converter_for(C.MODEL) is not None


def test_builder_needs_a_host_and_validates() -> None:
    reg = default_registry(entry_points=lambda group: [])
    rep = build_platform_transports(reg, {"zhonghong": {"transports": {"tcp": [{}]}}}, EventBus())
    assert rep.transports == [] and "missing host" in rep.skipped[0]
    rep = build_platform_transports(
        reg, {"zhonghong": {"transports": {"tcp": [{"host": "192.0.2.9", "port": 70000}]}}},
        EventBus())
    assert rep.transports == [] and "out of range" in rep.errors[0]
    loader = SpecLoader(None)
    rep = build_platform_transports(
        reg, {"zhonghong": {"transports": {"tcp": [{"host": " 192.0.2.9 ", "gateway_addr": 2,
                                                   "units": ["1-1", {"outdoor": 1, "indoor": 2,
                                                                     "name": "卧室"},
                                                             "x", {"outdoor": "a"}],
                                                   "probe_interval": 90}]}}},
        EventBus(), {"spec_loader": loader})
    (bt,) = rep.transports
    t = bt.transport
    assert isinstance(t, ZhongHongTransport)
    assert (t.cfg.host, t.cfg.port, t.cfg.gateway_addr, t.cfg.probe_interval) == (
        "192.0.2.9", 9999, 2, 90.0)
    assert sorted(t._units) == [(1, 1), (1, 2)] and t._units[(1, 2)].info.name == "卧室"
    assert t._spec_loader is loader


def test_entry_options_off_unless_host() -> None:
    assert entry_platform_options({}) is None
    assert entry_platform_options({"zhonghong": {"host": ""}}) is None
    assert entry_platform_options({"zhonghong": {"host": "192.0.2.9", "enabled": False}}) is None
    assert entry_platform_options({"zhonghong": {"host": "192.0.2.9"}}) == {
        "enabled": True,
        "transports": {"tcp": [{"host": "192.0.2.9", "port": 9999, "gateway_addr": 1}]}}


def test_ha_platform_options_add_zhonghong_only_with_a_host() -> None:
    from custom_components.unihome.aqara import platform_options

    assert "zhonghong" not in platform_options({})
    assert "zhonghong" not in platform_options({"zhonghong": {"enabled": True, "host": ""}})
    out = platform_options({"zhonghong": {"host": "192.0.2.9", "port": 9998, "gateway_addr": 3}})
    assert out["zhonghong"]["transports"]["tcp"] == [
        {"host": "192.0.2.9", "port": 9998, "gateway_addr": 3}]
    raw = {"zhonghong": {"enabled": True, "transports": {}}}
    assert platform_options({"platforms": raw, "zhonghong": {"host": "192.0.2.9"}})["zhonghong"] == raw[
        "zhonghong"]                                   # hand-written raw options win


def test_panel_settings_section_round_trip_and_validation() -> None:
    from custom_components.unihome import settings as S

    fields = [f for f in S.schema() if f["section"] == "zhonghong"]
    assert [f["key"] for f in fields] == ["zhonghong_enabled", "zhonghong_host", "zhonghong_port",
                                          "zhonghong_gateway_addr"]
    assert fields[0]["section_label"]["zh"] == "ZhongHong 空调网关"
    assert {f["key"]: f["default"] for f in fields} == {
        "zhonghong_enabled": True, "zhonghong_host": "", "zhonghong_port": 9999,
        "zhonghong_gateway_addr": 1}
    flat = S.flat_options({})
    assert flat["zhonghong_host"] == "" and flat["zhonghong_port"] == 9999
    stored = S.apply_flat({"zhonghong_host": " 192.0.2.9 ", "zhonghong_port": 9998,
                           "zhonghong_gateway_addr": 2}, {})
    assert stored["zhonghong"] == {"host": "192.0.2.9", "port": 9998, "gateway_addr": 2}
    stored = S.apply_flat({"zhonghong_enabled": False}, stored)
    flat = S.flat_options(stored)
    assert (flat["zhonghong_enabled"], flat["zhonghong_host"], flat["zhonghong_port"],
            flat["zhonghong_gateway_addr"]) == (False, "192.0.2.9", 9998, 2)
    assert S.flat_options({"zhonghong": {"port": "bad", "gateway_addr": 999}})["zhonghong_port"] == 9999
    for bad in ({"zhonghong_host": "bad host!"}, {"zhonghong_host": 5}, {"zhonghong_port": 0},
                {"zhonghong_port": True}, {"zhonghong_gateway_addr": 256},
                {"zhonghong_enabled": "yes"}):
        with pytest.raises(S.SettingsError):
            S.apply_flat(bad, {})


def test_package_has_no_lan_address_or_scanner() -> None:
    src = "\n".join(p.read_text(encoding="utf-8") for p in PKG.glob("*.py"))
    assert not re.search(r"\b192\.168\.", src)
    for word in ("broadcast", "SO_BROADCAST", "ip_network", "hosts()"):
        assert word not in src
    assert platform.discovery() == ()


async def test_stack_hub_builds_climate_entities_from_the_fake_gateway() -> None:
    fake = await FakeGateway([FakeUnit(1, 1, on=1, target=21, mode=0x08, fan=0x01, room=18)]).start()

    async def closed(host, port, timeout):
        return False

    loader = SpecLoader(None)
    opts = {"platforms": {"zhonghong": {"transports": {"tcp": [
        {"host": "127.0.0.1", "port": fake.port}]}}}}
    st = await build_stack(opts, EventBus(),
                           Providers(probe=closed, socket_present=lambda p: False,
                                     spec_loader=loader),
                           parts=StackParts(ble_factory=lambda *a: None))
    try:
        assert [(r["platform"], r["transport"]) for r in st.platforms] == [("zhonghong", "tcp")]
        await st.start()
        did = C.make_did("127.0.0.1_1", 1, 1)
        await until(lambda: st.hub.device(did) is not None and st.hub.cached(
            PropKey(did, *C.TARGET)) is not None)
        ents = await st.hub.entities(did)
        assert [e.platform for e in ents if e.platform == EP.CLIMATE] == [EP.CLIMATE]
        assert await st.hub.get(did, *C.TARGET, max_age=60) == 21
        await st.hub.set(did, *C.MODE, 0x01)
        await until(lambda: fake.units[(1, 1)].mode == 0x01)
        assert st.hub.cached(PropKey(did, *C.MODE)).value == 0x01
        assert fake.max_live == 1
    finally:
        await st.stop()
        await fake.stop()
