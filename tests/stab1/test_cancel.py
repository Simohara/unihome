"""Cancellation at any await point of each transport's start and stop leaves nothing behind."""
from __future__ import annotations

import os

import pytest

from unihome.core.bus import EventBus
from unihome.core.types import DeviceInfo
from unihome.net.mqtt import MqttClient
from unihome.transports.gateway_root import GatewayRootConfig
from unihome.transports.gateway_root.mqtt_bridge import GatewayRootTransport
from unihome.transports.xiaomihub import XhubConfig, XiaomiHubTransport
from unihome.transports.xiaomihub.link import LinkConfig, LinkedXiaomiHubTransport

from ..link.test_transport import LFAST, XFAST, ref_server
from ..xhub.fakes import FakeBroker, FakeHub
from .rig import FlakyBroker, cancel_sweep, free_port
from .vclock import run

PHASES = ("start", "stop")


@pytest.mark.parametrize("phase", PHASES)
def test_shared_mqtt_client(phase, monkeypatch):
    async def main(loop):
        br = await FlakyBroker().up()

        def make():
            c = MqttClient("127.0.0.1", br.port, client_id="c", keepalive=30)
            c.add_subscription("a/#")
            return c

        out = await cancel_sweep(loop, make, phase=phase)
        await br.down()
        return out

    out = run(main, monkeypatch=monkeypatch)
    for p in out:
        print("PROBLEM", p)
    assert out == []


@pytest.mark.parametrize("phase", PHASES)
def test_gateway_root(phase, monkeypatch):
    async def main(loop):
        br = await FlakyBroker().up()
        cfg = GatewayRootConfig(port=br.port, devices=[DeviceInfo(did="lumi.1", model="lumi.plug")])
        out = await cancel_sweep(loop, lambda: GatewayRootTransport(EventBus(), cfg), phase=phase)
        await br.down()
        return out

    out = run(main, monkeypatch=monkeypatch)
    for p in out:
        print("PROBLEM", p)
    assert out == []


@pytest.mark.parametrize("phase", PHASES)
def test_xiaomihub_mqtt(phase, monkeypatch):
    async def main(loop):
        broker = await FakeBroker().start()
        hub = FakeHub(broker)
        hub.availability(True)
        hub.add_mesh_switch("5001")
        cfg = XhubConfig(**{**dict(mqtt_ports=(broker.port,), http_ports=(free_port(),)), **XFAST})
        out = await cancel_sweep(loop, lambda: XiaomiHubTransport(EventBus(), cfg), phase=phase)
        await broker.stop()
        return out

    out = run(main, monkeypatch=monkeypatch)
    for p in out:
        print("PROBLEM", p)
    assert out == []


@pytest.mark.parametrize("phase", PHASES)
@pytest.mark.parametrize("link_up", [True, False])
def test_xiaomihub_link(phase, link_up, sockdir, monkeypatch):
    async def main(loop):
        broker = await FakeBroker().start()
        hub = FakeHub(broker)
        hub.availability(True)
        hub.add_mesh_switch("5001")
        path = os.path.join(sockdir, "l.sock")
        srv = await ref_server().start_unix(path) if link_up else None
        cfg = XhubConfig(**{**dict(mqtt_ports=(broker.port,), http_ports=(free_port(),)), **XFAST})
        lk = LinkConfig(**{**dict(socket_paths=(path,), tcp_port=0), **LFAST})
        out = await cancel_sweep(loop, lambda: LinkedXiaomiHubTransport(EventBus(), cfg, lk), phase=phase)
        if srv is not None:
            await srv.stop()
        await broker.stop()
        return out

    out = run(main, monkeypatch=monkeypatch)
    for p in out:
        print("PROBLEM", p)
    assert out == []
