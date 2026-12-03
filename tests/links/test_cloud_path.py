"""R9 links 1: what counts as a cloud_http path error, and how many calls a refresh makes."""
from __future__ import annotations

import pytest

from unihome.core.hub import Hub
from unihome.core.spec import SpecLoader
from unihome.core.types import ActionCall, DeviceInfo, PropKey, PropValue, TransportKind as K
from unihome.router import RouterConfig, TransportRouter
from unihome.transports.base import DeviceOffline, TransportError
from unihome.transports.cloud import CloudHttpTransport
from unihome.transports.cloud.api import CloudError

from ..core.conftest import load_doc
from ..router.fakes import FakeTransport
from .fakes import OFFLINE, ScriptedApi

KEY = PropKey("d1", 2, 1)
OFFLINE_BODY = {"code": OFFLINE, "message": "device is offline"}


def transport(bus, api):
    return CloudHttpTransport(bus, api, list_on_start=False)


async def test_offline_read_is_a_prop_code_not_a_path_error(bus):
    t = transport(bus, ScriptedApi({"/prop/get": OFFLINE_BODY}))
    out = await t.get_props([KEY, PropKey("d1", 2, 2)])
    assert [pv.code for pv in out] == [OFFLINE, OFFLINE]
    assert t.health.errors == 0 and t.health.last_error == ""
    assert t.health.connected and t.health.state == "connected"


async def test_offline_write_is_a_prop_code_not_a_path_error(bus):
    t = transport(bus, ScriptedApi({"/prop/set": OFFLINE_BODY}))
    out = await t.set_props([PropValue(KEY, True)])
    assert out[0].code == OFFLINE
    assert t.health.errors == 0 and t.health.connected


async def test_offline_action_leaves_the_path_health_alone(bus):
    t = transport(bus, ScriptedApi({"/action": OFFLINE_BODY}))
    with pytest.raises(DeviceOffline) as ei:
        await t.call_action(ActionCall("d1", 2, 1, ()))
    assert ei.value.code == OFFLINE
    assert t.health.errors == 0 and t.health.state == "connected"


async def test_a_real_cloud_failure_still_counts(bus):
    t = transport(bus, ScriptedApi({"/prop/get": {"code": -9999, "message": "boom"}}))
    with pytest.raises(CloudError):
        await t.get_props([KEY])
    assert t.health.errors == 1 and t.health.state == "error"


async def test_offline_reads_never_open_the_circuit(bus):
    t = transport(bus, ScriptedApi({"/prop/get": OFFLINE_BODY}))
    t.can_reach = lambda did: True           # type: ignore[method-assign]
    r = TransportRouter([t], bus, config=RouterConfig())
    for _ in range(6):
        res = await r.get_props([KEY])
        assert res[0].code == OFFLINE
    assert r.metrics("d1")["cloud_http"]["circuit"] == "closed"
    assert t.health.errors == 0


async def test_offline_writes_never_open_the_circuit(bus):
    t = transport(bus, ScriptedApi({"/prop/set": OFFLINE_BODY}))
    t.can_reach = lambda did: True           # type: ignore[method-assign]
    r = TransportRouter([t], bus, config=RouterConfig())
    for i in range(6):
        with pytest.raises(TransportError):
            await r.set_props([PropValue(PropKey("d1", 2, 1), bool(i % 2))], force=True)
    snap = r.metrics("d1")["cloud_http"]
    assert snap["circuit"] == "closed" and snap["error"] == 0
    assert t.health.errors == 0


async def test_offline_actions_never_open_the_circuit(bus):
    t = transport(bus, ScriptedApi({"/action": OFFLINE_BODY}))
    t.can_reach = lambda did: True           # type: ignore[method-assign]
    r = TransportRouter([t], bus, config=RouterConfig())
    for _ in range(6):
        with pytest.raises(TransportError):
            await r.call_action(ActionCall("d1", 2, 1, ()))
    assert r.metrics("d1")["cloud_http"]["circuit"] == "closed"
    assert t.health.errors == 0


# ---------------------------------------------------------------- one call per refresh

class CountingRouter:
    """Stands in for the router: counts the calls and reports a first path with a batch size."""

    def __init__(self, batch):
        self.batch = batch
        self.gets: list[int] = []

    def read_batch_size(self, did, default):
        return self.batch or default

    async def get_props(self, keys):
        keys = list(keys)
        self.gets.append(len(keys))
        return [PropValue(k, 1, code=0, source=K.CLOUD_HTTP) for k in keys]


async def hub_with(router):
    from unihome.core import bus as topics
    from unihome.core.bus import EventBus

    bus = EventBus()
    loader = SpecLoader(None)
    loader.add(load_doc("ac"), model="fake.ac.v1")
    hub = Hub(bus, router, spec_loader=loader)
    hub.start()
    bus.publish(topics.DEVICES, (K.CLOUD_HTTP, [DeviceInfo(did="ac", model="fake.ac.v1")]))
    return hub


async def test_cloud_refresh_is_one_call_not_one_per_eight_keys():
    router = CountingRouter(batch=100)
    hub = await hub_with(router)
    res = await hub.refresh("ac")
    assert len(res) == 10 and router.gets == [10]


async def test_local_refresh_keeps_the_small_batches():
    router = CountingRouter(batch=None)
    hub = await hub_with(router)
    await hub.refresh("ac")
    assert router.gets == [8, 2]


async def test_router_asks_the_first_path_for_its_batch_size(bus):
    cloud = transport(bus, ScriptedApi())
    cloud.can_reach = lambda did: did in ("d1", "d2")      # type: ignore[method-assign]
    local = FakeTransport(K.XIAOMIHUB, bus, reach=["d2"])
    r = TransportRouter([local, cloud], bus)
    assert cloud.read_batch == 100
    assert r.read_batch_size("d1", 8) == 100          # cloud only
    assert r.read_batch_size("d2", 8) == 8            # local first: its own default
    assert r.read_batch_size("nobody", 8) == 8


# ---------------------------------------------------------------- cache-miss fall-through to cloud

class Clock:
    def __init__(self):
        self.t = 1000.0

    def __call__(self):
        return self.t


class MissTransport(FakeTransport):
    """A push-only local cache: it answers -4001 for every prop that never pushed."""

    async def get_props(self, keys):
        keys = list(keys)
        await self._maybe("get", keys)
        return [PropValue(k, None, code=-4001) for k in keys]


def miss_rig(bus, gap=300.0):
    clock = Clock()
    local = MissTransport(K.XIAOMIHUB, bus, reach=["d1"])
    cloud = FakeTransport(K.CLOUD_HTTP, bus, reach=["d1"])
    r = TransportRouter([local, cloud], bus, config=RouterConfig(cloud_miss_gap_s=gap,
                                                                 hedge_reads=False, explore_every=0),
                        clock=clock)
    return clock, local, cloud, r


async def test_local_cache_miss_asks_the_cloud_once_per_gap(bus):
    clock, local, cloud, r = miss_rig(bus)
    first = await r.get_props([KEY])
    assert first[0].code == 0 and len(cloud.calls) == 1          # the first read still fills it
    for _ in range(5):
        clock.t += 30
        again = await r.get_props([KEY])
        assert again[0].code == -4001                            # honest: nothing local yet
    assert len(cloud.calls) == 1                                  # no cloud call per refresh
    clock.t += 300
    assert (await r.get_props([KEY]))[0].code == 0
    assert len(cloud.calls) == 2


async def test_cache_miss_gap_zero_keeps_the_old_every_time_behaviour(bus):
    clock, local, cloud, r = miss_rig(bus, gap=0.0)
    for _ in range(3):
        await r.get_props([KEY])
    assert len(cloud.calls) == 3


async def test_cloud_only_device_is_never_held_back(bus):
    clock = Clock()
    cloud = FakeTransport(K.CLOUD_HTTP, bus, reach=["d1"])
    r = TransportRouter([cloud], bus, config=RouterConfig(), clock=clock)
    for _ in range(3):
        assert (await r.get_props([KEY]))[0].code == 0
    assert len(cloud.calls) == 3


# ---------------------------------------------------------------- the HTTP session

async def test_cloud_session_keeps_connections_for_the_poll_interval():
    from unihome.transports.cloud.oauth import KEEPALIVE_S, _SessionOwner

    owner = _SessionOwner(None)
    try:
        s = owner.session()
        assert s.connector._keepalive_timeout == KEEPALIVE_S >= 90
    finally:
        await owner.close_session()
