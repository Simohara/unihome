"""R11 events1 item 4: config-entry reloads through custom_components/unihome/__init__.py and the
stack adapter with REAL transports pointed at loopback fakes (stab1 used fake transports only).

Paths: xiaomihub (real XiaomiHubTransport -> fake hub broker), gateway_root (real
GatewayRootTransport -> loopback broker), miio_lan (real MiioLanTransport -> fake UDP device),
cloud_http and cloud_mqtt (real transports -> fake cloud HTTP app and fake cloud broker).
Every socket is loopback (the t-e2e guard is on); nothing else is built.
"""
from __future__ import annotations

import asyncio
import gc

from unihome.core.bus import EventBus
from unihome.core.types import DeviceInfo, TransportKind
from unihome.stack import FactoryUnavailable
from unihome.transports.cloud import CloudHttpTransport, CloudMqttTransport, MemoryTokenStore, OAuthApi
from unihome.transports.gateway_root import GatewayRootConfig
from unihome.transports.gateway_root.mqtt_bridge import GatewayRootTransport
from unihome.transports.miio_lan.transport import MiioLanTransport
from unihome.transports.xiaomihub import XhubConfig, XiaomiHubTransport

from tests.cloud.fakes import FAKE_CLIENT_ID, FakeBroker as CloudBroker, FakeCloud
from tests.cloud.test_oauth_http import make_client
from tests.link.test_transport import XFAST
from tests.miio.fake_device import FAKE_TOKEN, FakeDevice
from tests.stab1.rig import FlakyBroker, free_port
from tests.stab1.vclock import open_fd_set
from tests.xhub.fakes import FakeBroker as HubBroker, FakeHub

K = TransportKind
RELOADS = 10
MIIO_DID = "901"


async def _until(pred, timeout=10.0):
    end = asyncio.get_running_loop().time() + timeout
    while not pred():
        assert asyncio.get_running_loop().time() < end, "condition not reached"
        await asyncio.sleep(0.02)


class Fakes:
    """The loopback side of the home: started once, survives every reload."""

    async def start(self) -> Fakes:
        self.hub_broker = await HubBroker().start()
        self.hub = FakeHub(self.hub_broker)
        self.hub.availability(True)
        self.hub.add_mesh_switch("5001")
        self.gw_broker = await FlakyBroker().up()
        self.miio = await FakeDevice.create()
        self.miio.props = {(2, 1): True}
        self.cloud = await FakeCloud().start()
        self.store = MemoryTokenStore()
        c = make_client(self.cloud, self.store)
        c.authorize_url(state="st0")
        await c.exchange_code("fake-code", state="st0")
        await c.close()
        self.cloud_broker = await CloudBroker(username=FAKE_CLIENT_ID, password=self.cloud.access_token).start()
        self.built: list = []
        return self

    async def stop(self) -> None:
        await self.cloud_broker.close()
        await self.cloud.close()
        self.miio.close()
        await self.gw_broker.down()
        await self.hub_broker.stop()

    def factory(self, kind: TransportKind):
        def make(ctx):
            bus: EventBus = ctx.bus
            if kind is K.XIAOMIHUB:
                cfg = XhubConfig(**{**dict(mqtt_ports=(self.hub_broker.port,), http_ports=(free_port(),)),
                                    **XFAST})
                t = XiaomiHubTransport(bus, cfg)
            elif kind is K.GATEWAY_ROOT:
                cfg = GatewayRootConfig(port=self.gw_broker.port,
                                        devices=[DeviceInfo(did="lumi.1", model="lumi.plug")])
                t = GatewayRootTransport(bus, cfg)
            elif kind is K.MIIO_LAN:
                dev = DeviceInfo(did=MIIO_DID, model="fake.miot.v1", token=FAKE_TOKEN, ip="127.0.0.1",
                                 extra={"miio_port": self.miio.port})
                t = MiioLanTransport(bus, [dev], bind_host="127.0.0.1", timeout=0.2, retry_delay=0.01)
            elif kind is K.CLOUD_HTTP:
                t = CloudHttpTransport(bus, OAuthApi(make_client(self.cloud, self.store)))
            elif kind is K.CLOUD_MQTT:
                ep = self.cloud.endpoints().with_overrides(mqtt_port=self.cloud_broker.port)
                t = CloudMqttTransport(bus, make_client(self.cloud, self.store), endpoints=ep,
                                       initial_dids=["1001"], client_uuid="abc",
                                       backoff_min=0.05, backoff_max=1.0)
            else:
                raise FactoryUnavailable(f"{kind.value} is not in this home")
            self.built.append(t)
            return t
        return make


OPTIONS = {
    "poll_interval": 0,
    "transports": {k: {"enabled": k in ("xiaomihub", "gateway_root", "miio_lan", "cloud_http", "cloud_mqtt")}
                   for k in ("xiaomihub", "gateway_root", "central_mips", "miio_lan", "cloud_http", "cloud_mqtt")},
    "gateways": [{"host": "127.0.0.1"}],
}


def _paths(rt) -> dict[str, object]:
    return {name: t for name, t in rt._router_transports()}


async def _all_up(rt) -> None:
    kinds = {"xiaomihub", "gateway_root", "cloud_http", "cloud_mqtt"}
    await _until(lambda: kinds <= {k for k, t in _paths(rt).items() if t.health.connected})


async def test_reloads_with_real_transports_leave_nothing_behind(hass, harness):
    fakes = await Fakes().start()
    harness._factory = fakes.factory
    harness.probe_open.add(("127.0.0.1", 1883))
    try:
        await asyncio.sleep(0.1)
        tasks0 = {t for t in asyncio.all_tasks() if not t.done()}
        fds0 = open_fd_set()
        entry = await harness.setup(options=OPTIONS)
        rt = entry.runtime_data
        assert set(_paths(rt)) >= {"xiaomihub", "gateway_root", "miio_lan", "cloud_http", "cloud_mqtt"}
        await _all_up(rt)
        first = list(fakes.built)
        assert rt.supervisor._polled is False       # every real path notifies its health
        runtimes = [rt]
        for i in range(RELOADS):
            if i == 3:
                await fakes.gw_broker.down()        # a path down across a reload
            if i == 6:
                await fakes.gw_broker.up()
            assert await hass.config_entries.async_reload(entry.entry_id)
            rt = entry.runtime_data
            runtimes.append(rt)
            if i not in (3, 4, 5):
                await _all_up(rt)
            else:
                await _until(lambda r=rt: _paths(r)["xiaomihub"].health.connected)
        assert len(fakes.built) == 5 * (RELOADS + 1)
        # every transport of an old runtime is stopped and nobody listens to it any more
        for old in fakes.built[:-5]:
            assert old.health.connected is False, old
            assert not old.__dict__.get("_health_cbs"), old
        for old_rt in runtimes[:-1]:
            assert old_rt.supervisor._subs == {} and old_rt.supervisor._handle is None
            assert getattr(old_rt.stack, "started", False) is False
        # each fake broker holds one live session (the current runtime's), not one per reload
        await _until(lambda: len(fakes.cloud_broker.clients) == 1)
        await _until(lambda: len(fakes.gw_broker.writers) == 1)
        await _until(lambda: len(fakes.hub_broker.sessions) == 1)
        assert len(fakes.gw_broker.connects) >= RELOADS - 2
        await hass.config_entries.async_unload(entry.entry_id)
        for t in fakes.built:
            assert t.health.connected is False
        await _until(lambda: not fakes.cloud_broker.clients and not fakes.gw_broker.writers
                     and not fakes.hub_broker.sessions)
        await asyncio.sleep(0.5)
        gc.collect()
        left = {t for t in asyncio.all_tasks() if not t.done()} - tasks0
        names = sorted(f"{t.get_name()}:{getattr(t.get_coro(), '__qualname__', '?')}" for t in left)
        # the fake servers' own per-connection handlers end when the client side closed
        ours = [n for n in names if "FakeBroker" not in n and "_client" not in n
                and "RequestHandler" not in n and "_handle" not in n]
        assert ours == [], names
        await _until(lambda: len(open_fd_set() - fds0) <= 2, timeout=5.0)
        assert first[0] is not fakes.built[-5]
        assert harness.probes == [] or all(h == "127.0.0.1" for h, _ in harness.probes)
    finally:
        await fakes.stop()
