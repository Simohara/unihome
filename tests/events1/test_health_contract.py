"""R11 events1: the transport health-change callback (core/types.py + transports/base.py)."""
from __future__ import annotations

import copy
import importlib
import inspect
import pickle
import pkgutil
from dataclasses import asdict
from types import SimpleNamespace

import pytest

import unihome.platforms
import unihome.transports
from unihome.core.bus import EventBus
from unihome.core.types import HEALTH_WATCHED, TransportHealth as CoreHealth, TransportKind
from unihome.net.engine import record_connected
from unihome.transports.base import Transport, TransportHealth


class Dummy(Transport):
    kind = TransportKind.XIAOMIHUB

    async def start(self): ...
    async def stop(self): ...
    async def list_devices(self): return []
    def can_reach(self, did): return False
    async def get_props(self, keys): return []
    async def set_props(self, values): return []
    async def call_action(self, call): return {}


def test_watched_fields():
    assert HEALTH_WATCHED == {"connected", "state", "last_error"}


def test_listener_fires_only_on_a_change_of_a_watched_field():
    h = TransportHealth(kind=TransportKind.MIIO_LAN)
    seen = []
    remove = h.add_listener(lambda hh, f: seen.append((f, getattr(hh, f))))
    h.connected = True
    h.connected = True                 # same value: nobody called
    h.state = "connected"
    h.rtt_ms_ewma = 3.0                # not watched
    h.errors += 1
    h.last_ok = 1.0
    h.last_error = "boom"
    h.last_error = "boom"
    assert seen == [("connected", True), ("state", "connected"), ("last_error", "boom")]
    remove()
    h.connected = False
    assert len(seen) == 3


def test_core_health_notifies_too_and_init_calls_nobody():
    h = CoreHealth(kind=TransportKind.CLOUD_HTTP, connected=True, state="connected")
    seen = []
    h.add_listener(lambda hh, f: seen.append(f))
    h.connected = False
    assert seen == ["connected"]


def test_listeners_stay_out_of_asdict_repr_copy_and_pickle():
    h = TransportHealth(kind=TransportKind.MIIO_LAN, instance_id="a")
    seen = []
    h.add_listener(lambda hh, f: seen.append(f))
    assert "_listeners" not in asdict(h) and "_listeners" not in repr(h)
    for other in (copy.copy(h), copy.deepcopy(h), pickle.loads(pickle.dumps(h))):
        other.connected = True
        assert other.instance_id == "a" and other.connected is True
    assert seen == []
    assert h == copy.copy(h)


def test_a_failing_listener_breaks_neither_the_writer_nor_the_others():
    h = TransportHealth(kind=TransportKind.MIIO_LAN)
    seen = []
    h.add_listener(lambda hh, f: 1 / 0)
    h.add_listener(lambda hh, f: seen.append(f))
    h.state = "error"
    assert h.state == "error" and seen == ["state"]


def test_transport_callback_from_the_shared_health_helpers():
    t = Dummy(EventBus())
    seen = []
    unsub = t.on_health_change(lambda tr, f: seen.append((tr, f)))
    assert callable(unsub)
    t._record_rtt(5.0, update_state=True)
    t._record_error(TimeoutError("slow"), disconnect=True)
    record_connected(t.health)
    t._record_rtt(6.0, update_state=True)       # already connected: no change, no call
    assert [f for _, f in seen] == ["connected", "state", "last_error", "connected", "state",
                                   "connected", "state", "last_error"]
    assert all(tr is t for tr, _ in seen)
    unsub()
    t._record_error("x", disconnect=True)
    assert len(seen) == 8


def test_a_replaced_health_object_keeps_the_subscribers():
    t = Dummy(EventBus())
    seen = []
    t.on_health_change(lambda tr, f: seen.append(f))
    old = t.health
    t.health = TransportHealth(kind=t.kind, instance_id="h:1", connected=True)
    assert seen == ["health"]                    # connected differs from the old object
    old.connected = True                         # the old object is no longer watched
    assert seen == ["health"]
    t.health.state = "connected"
    assert seen == ["health", "state"]


def test_replacing_health_before_anyone_subscribed_is_silent():
    t = Dummy(EventBus())
    t.health = TransportHealth(kind=t.kind, connected=True)
    seen = []
    t.on_health_change(lambda tr, f: seen.append(f))
    t.health.connected = False
    assert seen == ["connected"]


def test_a_health_that_cannot_notify_means_poll():
    t = Dummy(EventBus())
    t.health = SimpleNamespace(connected=True, state="connected", last_error="")
    assert t.on_health_change(lambda tr, f: None) is None


def test_health_before_init_is_an_attribute_error():
    t = Dummy.__new__(Dummy)
    with pytest.raises(AttributeError):
        t.health  # noqa: B018
    assert getattr(t, "health", None) is None


def _all_transport_classes() -> list[type]:
    for pkg in (unihome.transports, unihome.platforms):
        for mod in pkgutil.walk_packages(pkg.__path__, pkg.__name__ + "."):
            try:
                importlib.import_module(mod.name)
            except ImportError:          # optional dependency missing: nothing to check there
                continue
    out, todo = [], [Transport]
    while todo:
        c = todo.pop()
        for sub in c.__subclasses__():
            todo.append(sub)
            if sub.__module__.startswith("unihome."):
                out.append(sub)
    return out


def test_every_transport_class_uses_the_notifying_health_property():
    classes = _all_transport_classes()
    names = {c.__name__ for c in classes}
    assert {"MiioLanTransport", "CloudHttpTransport", "CloudMqttTransport", "CentralMipsTransport",
            "GatewayRootTransport", "XiaomiHubTransport", "LinkedXiaomiHubTransport"} <= names
    prop = Transport.__dict__["health"]
    for c in classes:
        assert inspect.getattr_static(c, "health") is prop, c
        assert "__slots__" not in vars(c) or "__dict__" in vars(c).get("__slots__", ()), c


def test_gateway_root_replaces_its_health_and_still_notifies():
    from unihome.core.types import DeviceInfo
    from unihome.transports.gateway_root.mqtt_bridge import GatewayRootConfig, GatewayRootTransport

    client = SimpleNamespace(on_message=None, on_connect=None, on_disconnect=None)
    cfg = GatewayRootConfig(devices=[DeviceInfo(did="lumi.w", model="m", protocol="zigbee")])
    t = GatewayRootTransport(EventBus(), cfg, mqtt_client=client)
    seen = []
    t.on_health_change(lambda tr, f: seen.append(f))
    t._on_bridge_state(True)
    t._on_bridge_state(False)
    assert "connected" in seen and seen.count("connected") == 2
