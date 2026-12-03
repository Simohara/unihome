"""R9 links 5: before/after numbers on the fake home (rows go to docs/perf.md).

``UNIHOME_E2E_TIMINGS=<file>`` collects one JSON row per scenario. ``UNIHOME_LINKS_BASELINE=1``
runs the same scenarios on older code without asserting the new behaviour."""
from __future__ import annotations

import asyncio
import copy
import os
import time

import pytest

from unihome.core import bus as topics
from unihome.core.bus import EventBus
from unihome.core.hub import Hub
from unihome.core.spec import SpecLoader
from unihome.core.types import DeviceInfo, PropKey, TransportKind as K
from unihome.router import RouterConfig, TransportRouter
from unihome.transports.base import TransportError
from unihome.transports.cloud import CloudHttpTransport
from unihome.transports.cloud.api import CloudError

from ..core.conftest import load_doc
from ..cloud.fakes import FakeBroker
from ..cloud.test_oauth_http import logged_in
from ..ha.conftest import hass, spec_loader  # noqa: F401
from ..te2e.helpers import record, until
from ..te2e.home import Home
from .fakes import OFFLINE, ScriptedApi
from .test_mqtt_retry import free_port, make as make_mqtt

BASELINE = bool(os.environ.get("UNIHOME_LINKS_BASELINE"))
FAST_ROUTER = {"attempt_timeout": 0.3, "breaker_cooldown": 0.2, "breaker_max_cooldown": 0.4}


def expect(cond: bool, msg: str = "") -> None:
    if not BASELINE:
        assert cond, msg


@pytest.fixture
def home(hass, spec_loader):  # noqa: F811
    return Home(hass, spec_loader, router=FAST_ROUTER)


# ---------------------------------------------------------------- L1: offline device, poll loop

async def test_l1_poll_loop_with_a_device_the_cloud_says_is_offline(home):
    entry = await home.boot()
    rt = entry.runtime_data
    cloud = home.paths["cloud_http"]
    cloud.offline_dids = {"1005"}
    cloud.requests = 0
    for _ in range(5):
        await rt.async_poll_once()
    record("links_L1_poll_offline_cloud_device", polls=5, cloud_requests=cloud.requests)
    expect(cloud.requests == 1, cloud.requests)


# ---------------------------------------------------------------- L2: local cache miss

async def test_l2_refresh_of_a_device_whose_local_paths_have_nothing_cached(home):
    entry = await home.boot()
    rt = entry.runtime_data
    for name in ("xiaomihub", "gateway_root", "central_mips", "miio_lan"):
        home.paths[name].miss_dids = {"1001"}
    cloud = home.paths["cloud_http"]
    await asyncio.sleep(0.05)
    cloud.requests = 0
    for _ in range(5):
        await rt.hub.refresh("1001")
    record("links_L2_refresh_with_local_cache_miss", refreshes=5, cloud_requests=cloud.requests)
    expect(cloud.requests == 1, cloud.requests)


# ---------------------------------------------------------------- L3: one refresh, many props

def big_spec(n_extra: int) -> dict:
    doc = copy.deepcopy(load_doc("ac"))
    doc["services"].append({
        "iid": 9, "type": "urn:miot-spec-v2:service:extra:00000009:fake:1", "description": "Extra",
        "properties": [{"iid": i, "type": f"urn:miot-spec-v2:property:p{i}:0000{i:04X}:fake:1",
                        "description": f"P{i}", "format": "uint8", "access": ["read", "notify"]}
                       for i in range(1, n_extra + 1)],
        "actions": [], "events": []})
    return doc


class DelayedApi(ScriptedApi):
    delay = 0.060                         # one cloud round trip

    async def _call(self, path, payload):
        await asyncio.sleep(self.delay)
        if path == self.path_prop_get:
            self.calls.append((path, payload))
            params = payload["params"]
            return {"code": 0, "result": [{"did": p["did"], "siid": p["siid"], "piid": p["piid"],
                                           "code": 0, "value": 1} for p in params]}
        return await super()._call(path, payload)


async def test_l3_refresh_of_a_cloud_only_device_with_40_props():
    bus = EventBus()
    api = DelayedApi()
    t = CloudHttpTransport(bus, api, list_on_start=False)
    t.can_reach = lambda did: did == "ac"      # type: ignore[method-assign]
    router = TransportRouter([t], bus, config=RouterConfig())
    loader = SpecLoader(None)
    loader.add(big_spec(30), model="fake.ac.v1")
    hub = Hub(bus, router, spec_loader=loader)
    hub.start()
    bus.publish(topics.DEVICES, (K.CLOUD_HTTP, [DeviceInfo(did="ac", model="fake.ac.v1")]))
    t0 = time.perf_counter()
    res = await hub.refresh("ac")
    ms = (time.perf_counter() - t0) * 1000.0
    calls = sum(1 for p, _ in api.calls if p == api.path_prop_get)
    record("links_L3_refresh_40_props_cloud_only", props=len(res), cloud_calls=calls,
           wall_ms=round(ms, 1), call_ms=60)
    expect(calls == 1, calls)


# ---------------------------------------------------------------- L4: offline answers in the cloud path

async def test_l4_reads_of_an_offline_device_through_the_cloud_path():
    bus = EventBus()
    api = ScriptedApi({"/prop/get": {"code": OFFLINE, "message": "device is offline"}})
    t = CloudHttpTransport(bus, api, list_on_start=False)
    t.can_reach = lambda did: True              # type: ignore[method-assign]
    r = TransportRouter([t], bus, config=RouterConfig())
    errors = 0
    for _ in range(6):
        try:
            await r.get_props([PropKey("d1", 2, 1)])
        except TransportError:
            errors += 1
    circuit = r.metrics("d1").get("cloud_http", {}).get("circuit", "none")
    record("links_L4_offline_device_reads", reads=6, router_errors=errors, path_errors=t.health.errors,
           state=t.health.state, circuit=circuit)
    expect(t.health.errors == 0 and circuit == "closed")


# ---------------------------------------------------------------- L5: what Path Health says about errors

async def test_l5_path_health_after_errors_and_a_good_call():
    api = ScriptedApi({"/prop/get": {"code": -9999, "message": "boom"}})
    t = CloudHttpTransport(EventBus(), api, list_on_start=False)
    for _ in range(3):
        with pytest.raises(CloudError):
            await t.get_props([PropKey("d1", 2, 1)])
    api.replies["/prop/get"] = {"code": 0, "result": []}
    await t.get_props([PropKey("d1", 2, 1)])
    h = t.health
    record("links_L5_cloud_http_health_after_3_errors_and_a_good_call", errors=h.errors,
           last_error=h.last_error, last_error_type=getattr(h, "last_error_type", ""), state=h.state)
    expect(getattr(h, "last_error_type", "") == "CloudError" and h.last_error)


# ---------------------------------------------------------------- L6: cloud_mqtt retrying

async def test_l6_cloud_mqtt_state_while_the_broker_is_refusing(cloud):
    oauth = await logged_in(cloud)
    t = make_mqtt(cloud, oauth, free_port())
    states: dict[str, int] = {}
    await t.start()
    try:
        assert await until(lambda: t.client.reconnects >= 3, 5.0)
        for _ in range(30):
            states[t.health.state] = states.get(t.health.state, 0) + 1
            await asyncio.sleep(0.01)
        record("links_L6_cloud_mqtt_state_while_refused", samples=30, states=states,
               errors=t.health.errors, last_error_type=getattr(t.health, "last_error_type", ""),
               reconnects=t.client.reconnects)
        expect("idle" not in states, states)
    finally:
        await t.stop()


async def test_l6b_cloud_mqtt_survives_an_unexpected_error_in_the_token_step(cloud):
    oauth = await logged_in(cloud)
    broker = await FakeBroker(username=oauth.client_id, password=cloud.access_token).start()
    t = make_mqtt(cloud, oauth, broker.port)
    real = oauth.access_token
    n = {"left": 2}

    async def flaky(**kw):
        if n["left"] > 0:
            n["left"] -= 1
            raise RuntimeError("x")
        return await real(**kw)

    oauth.access_token = flaky                   # type: ignore[method-assign]
    await t.start()
    try:
        ok = await until(lambda: t.health.connected, 3.0)
        record("links_L6b_cloud_mqtt_after_unexpected_error", reconnected=ok,
               loop_alive=bool(t.client._run_task and not t.client._run_task.done()))
        expect(ok)
    finally:
        await t.stop()
        await broker.close()


# ---------------------------------------------------------------- L7: ping RTT

async def test_l7_mqtt_ping_rtt_with_a_busy_writer_and_a_busy_reader():
    from unihome.net.mqtt import MqttClient

    seen = []

    async def slow(msg):
        seen.append(1)
        await asyncio.sleep(0.25)

    broker = await FakeBroker().start()
    client = MqttClient("127.0.0.1", broker.port, client_id="m", on_message=slow)
    await client.start()
    await client.wait_connected(3)
    try:
        s = client.session
        async with s._wlock:
            task = asyncio.ensure_future(s.ping(timeout=3))
            await asyncio.sleep(0.25)
        lock_rtt = await task
        await client.subscribe("t/#", 0)
        await broker.publish("t/x", b"1")
        assert await until(lambda: seen, 2.0)
        handler_rtt = await s.ping(timeout=3)
        record("links_L7_mqtt_ping_rtt", writer_busy_250ms_rtt_ms=round(lock_rtt, 1),
               reader_busy_250ms_rtt_ms=round(handler_rtt, 1))
        expect(lock_rtt < 100 and handler_rtt < 100)
    finally:
        await client.stop()
        await broker.close()


async def test_l8_central_first_number_is_the_ping(hass):  # noqa: F811
    from unihome.transports.central_mips import CentralMipsTransport, StaticCertProvider
    from unihome.transports.central_mips import protocol as P

    from ..central.test_transport import FAST, Pki, FakeHub, browser_for

    pki = Pki()
    hub = FakeHub(pki.server_context())
    await hub.start()
    t = CentralMipsTransport(EventBus(), FAST, cert_provider=StaticCertProvider(pki.client_bundle()),
                             browser=browser_for(hub))
    await t.start()
    try:
        t.health.rtt_ms_ewma = None
        orig = t._mqtt.publish

        async def slow_publish(*a, **kw):
            await asyncio.sleep(0.12)
            return await orig(*a, **kw)

        t._mqtt.publish = slow_publish
        await t._request(P.M_DEVLIST, P.devlist_payload())
        t._on_ping_rtt(3.0)
        record("links_L8_central_rtt_after_slow_first_request_and_one_3ms_ping",
               rtt_ms=round(t.health.rtt_ms_ewma, 1))
        expect(t.health.rtt_ms_ewma == 3.0)
    finally:
        await t.stop()
        await hub.stop()
