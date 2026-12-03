"""R12 hub2 item 2: push first. Every device the hub can push for is subscribed (also after
device-list changes and reconnects), the transport says per device whether push is live, and
devices with live push are not polled while those without are."""
from __future__ import annotations

import json

import pytest

from unihome.core.bus import AVAILABILITY, EventBus
from unihome.core.types import TransportKind
from unihome.transports.central_mips import CentralMipsTransport, StaticCertProvider

from ..central.fakes import FakeHub, Pki
from ..te2e.helpers import until
from .realhub import HubHome, RealisticHub, layout

FAST = {"request_timeout": 0.4, "connect_timeout": 2.0, "reconnect_min": 0.05,
        "reconnect_max": 0.2, "keepalive": 0}


@pytest.fixture(scope="module")
def pki():
    return Pki()


@pytest.fixture
async def hub(pki):
    h = FakeHub(pki.server_context(), {
        "1001": {"name": "Lamp", "model": "m.light", "urn": "urn:x:light:1", "online": True,
                 "specV2Access": True, "pushAvailable": True},
        "1002": {"name": "Plug", "model": "m.plug", "urn": "urn:x:plug:1", "online": True,
                 "specV2Access": True, "pushAvailable": False},
        "1003": {"name": "Gone", "model": "m.plug", "urn": "urn:x:plug:1", "online": False,
                 "specV2Access": True, "pushAvailable": True},
    })
    await h.start()
    yield h
    await h.stop()


@pytest.fixture
async def tr(hub, pki):
    t = CentralMipsTransport(EventBus(), {**FAST, "host": "127.0.0.1", "port": hub.port},
                             cert_provider=StaticCertProvider(pki.client_bundle()))
    await t.start()
    yield t
    await t.stop()


def subscribed(hub: FakeHub, did: str) -> bool:
    return any(f"master/appMsg/notify/iot/{did}/property/#" in subs for subs in hub.subs.values())


async def test_has_push_is_per_device(tr, hub):
    assert tr.connected
    assert tr.has_push("1001") is True
    assert tr.has_push("1002") is False          # the hub cannot push for it
    assert tr.has_push("1003") is False          # offline: nothing will come
    assert tr.has_push("9999") is False


async def test_has_push_follows_reconnect(tr, hub):
    # FAST reconnects in <0.2 s, so the "down" window is too brief to catch by polling
    # tr.connected; observe it through the availability event instead (3.13 timing-safe).
    avail: list = []
    tr.bus.subscribe(AVAILABILITY, avail.append)
    before = hub.connects
    await hub.kick()
    assert await until(lambda: ("1001", False, TransportKind.CENTRAL_MIPS) in avail, 30.0)
    assert await until(lambda: tr.connected and hub.connects > before, 30.0)
    assert await until(lambda: tr.has_push("1001"), 30.0)   # push returns after the resync
    assert await until(lambda: subscribed(hub, "1001"), 30.0)


async def test_device_added_later_is_subscribed(tr, hub):
    hub.devices["1004"] = {"name": "New", "model": "m.plug", "urn": "urn:x:plug:1", "online": True,
                           "specV2Access": True, "pushAvailable": True}
    await hub.devlist_change(["1004"])
    assert await until(lambda: tr.has_push("1004"), 30.0)
    assert subscribed(hub, "1004")


class FlakyDevList(FakeHub):
    """The first filtered getDevList (the one a devListChange push triggers) gets no answer."""

    def __init__(self, *a, **kw):
        super().__init__(*a, **kw)
        self.drop_filtered = 1

    async def _handle(self, w, topic, raw):
        from unihome.transports.central_mips import protocol as P

        if topic == "master/proxy/getDevList" and self.drop_filtered:
            inner = json.loads(P.unpack_frame(raw).payload)
            if (inner.get("filter") or {}).get("did"):
                self.drop_filtered -= 1
                self.requests.append(("proxy/getDevList", inner))
                return
        await super()._handle(w, topic, raw)


async def test_devlist_change_refresh_retries_after_a_failure(pki):
    hub = FlakyDevList(pki.server_context())
    await hub.start()
    t = CentralMipsTransport(EventBus(), {**FAST, "host": "127.0.0.1", "port": hub.port},
                             cert_provider=StaticCertProvider(pki.client_bundle()))
    try:
        await t.start()
        assert t.connected
        hub.devices["1004"] = {"name": "New", "model": "m.plug", "urn": "urn:x:plug:1", "online": True,
                               "specV2Access": True, "pushAvailable": True}
        await hub.devlist_change(["1004"])
        # first refresh times out (0.4 s); the change must not be lost
        assert await until(lambda: t.has_push("1004"), 30.0), "device from devListChange never subscribed"
        assert hub.drop_filtered == 0
    finally:
        await t.stop()
        await hub.stop()


async def test_devlist_change_retry_stops_on_stop(pki):
    hub = FlakyDevList(pki.server_context())
    hub.mute.add("proxy/getDevList")
    await hub.start()
    t = CentralMipsTransport(EventBus(), {**FAST, "host": "127.0.0.1", "port": hub.port},
                             cert_provider=StaticCertProvider(pki.client_bundle()))
    try:
        hub.mute.discard("proxy/getDevList")
        await t.start()
        hub.mute.add("proxy/getDevList")
        await hub.devlist_change(["1001"])
        assert await until(lambda: t._refresh_task is not None, 30.0)   # the retry loop is active
    finally:
        await t.stop()
        await hub.stop()
    assert t._refresh_task is None
    assert not t._changed


async def test_poll_skips_pushed_devices_and_polls_the_rest(hass, spec_loader, pki):
    devs = layout(12, no_push=2, sleepy=0)
    hub = RealisticHub(pki.server_context(), devs, scale=0.02)
    await hub.start()
    try:
        home = HubHome(hass, spec_loader, hub, pki)
        entry = await home.boot({"poll_interval": 60})
        rt = entry.runtime_data
        assert await until(lambda: len(rt.hub.devices) == 12 and not rt._refreshing, 30.0)
        rt.last_seen.clear()
        start = len(hub.log)
        polled = await rt.async_poll_once()
        read = {did for m, did, _ in hub.log[start:] if m == "proxy/get"}
        no_push = {d.did for d in devs if not d.push}
        assert polled == len(no_push)
        assert read == no_push
    finally:
        await hub.stop()
