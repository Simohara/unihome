"""Startup with the path down, then the path comes up: every transport gets there by itself,
with bounded backoff and no busy loop."""
from __future__ import annotations

import asyncio
import contextlib

from unihome.core.bus import EventBus
from unihome.core.types import DeviceInfo
from unihome.transports.gateway_root import GatewayRootConfig
from unihome.transports.gateway_root.mqtt_bridge import GatewayRootTransport

from .rig import Dials, FlakyBroker, Snap, free_port, real_pause, settle
from .vclock import run


def test_gateway_root_down_at_boot_connects_when_the_broker_comes_up(monkeypatch):
    async def main(loop):
        dials = Dials(loop, monkeypatch)
        br = FlakyBroker()
        base = Snap.take(loop)
        cfg = GatewayRootConfig(port=br.port, devices=[DeviceInfo(did="lumi.1", model="lumi.plug")])
        t = GatewayRootTransport(EventBus(), cfg)
        with contextlib.suppress(OSError, ConnectionError):
            await t.start()                    # the router logs this one failure, as before
        it0 = loop.iterations
        await asyncio.sleep(2 * 3600)
        iters = loop.iterations - it0
        tries = dials.times(f"127.0.0.1:{br.port}")
        await br.up()
        t_up = loop.time()
        while not t.health.connected and loop.time() - t_up < 600:
            await asyncio.sleep(1)
        waited = loop.time() - t_up
        connected = t.health.connected and t.bridge.connected
        await t.stop()
        await br.down()
        await settle()
        return tries, iters, waited, connected, base, Snap.take(loop), cfg

    tries, iters, waited, connected, base, end, cfg = run(main, monkeypatch=monkeypatch)
    assert connected, waited
    gaps = Dials.gaps(tries)
    assert len(tries) >= 2 * 3600 / 310, len(tries)
    assert max(gaps) <= 300 + 10 + 1, max(gaps)       # extended_delay (<=300 s) + connect_timeout (10 s)
    assert iters < len(tries) * 30, (iters, len(tries))
    assert waited <= 300 + 10 + 1, waited
    assert end.within(base), (base, end)


def _bounded(tries, *, lo: float, hi: float, span: float) -> None:
    gaps = Dials.gaps(tries)
    assert len(tries) >= span / (hi + 10) - 1, (len(tries), span, hi)
    assert gaps and max(gaps) <= hi + 10 + 1, max(gaps)
    assert min(gaps[3:] or gaps) >= lo, sorted(gaps)[:5]


def test_central_mips_hub_down_at_boot_then_up(monkeypatch):
    from unihome.transports.central_mips import CentralMipsTransport, StaticCertProvider

    from ..central.fakes import FakeHub as CentralHub
    from ..central.fakes import Pki

    pki = Pki()

    async def main(loop):
        dials = Dials(loop, monkeypatch)
        hub = CentralHub(pki.server_context())
        hub.port = free_port()
        base = Snap.take(loop)
        t = CentralMipsTransport(EventBus(), {"host": "127.0.0.1", "port": hub.port},
                                 cert_provider=StaticCertProvider(pki.client_bundle()))
        await t.start()
        it0 = loop.iterations
        await asyncio.sleep(2 * 3600)
        iters = loop.iterations - it0
        tries = dials.times(f"127.0.0.1:{hub.port}")
        await hub.start()
        t_up = loop.time()
        while t.state != "connected" and loop.time() - t_up < 900:
            await asyncio.sleep(1)
        waited = loop.time() - t_up
        state = t.state
        await t.stop()
        await hub.stop()
        await settle()
        await real_pause(0.2)
        await settle()
        return tries, iters, waited, state, base, Snap.take(loop)

    tries, iters, waited, state, base, end = run(main, monkeypatch=monkeypatch)
    assert state == "connected", waited
    _bounded(tries, lo=6.0 * 0.8, hi=300.0, span=2 * 3600)
    assert iters < len(tries) * 30, (iters, len(tries))
    assert waited <= 300 + 10 + 1, waited
    assert end.within(base, timers=1), (base, end)


def test_xiaomihub_link_and_broker_down_at_boot_then_up(sockdir, monkeypatch):
    import os

    from unihome.transports.xiaomihub import XhubConfig
    from unihome.transports.xiaomihub.link import LinkConfig, LinkedXiaomiHubTransport

    from ..link.test_transport import ref_server
    from ..xhub.fakes import FakeBroker, FakeHub

    async def main(loop):
        dials = Dials(loop, monkeypatch)
        path = os.path.join(sockdir, "l.sock")
        port = free_port()
        base = Snap.take(loop)
        t = LinkedXiaomiHubTransport(
            EventBus(), XhubConfig(mqtt_ports=(port,), http_ports=(free_port(),)),
            LinkConfig(socket_paths=(path,), tcp_port=0))
        await t.start()
        it0 = loop.iterations
        await asyncio.sleep(3600)
        iters = loop.iterations - it0
        mqtt_tries = dials.times(f"127.0.0.1:{port}")
        broker = await FakeBroker().start(port)
        hub = FakeHub(broker)
        hub.availability(True)
        hub.add_mesh_switch("5001")
        t_up = loop.time()
        while not t.health.connected and loop.time() - t_up < 600:
            await asyncio.sleep(1)
        mqtt_wait = loop.time() - t_up
        srv = await ref_server().start_unix(path)
        t_up = loop.time()
        while t.channel != "link-unix" and loop.time() - t_up < 600:
            await asyncio.sleep(1)
        link_wait = loop.time() - t_up
        channel = t.channel
        await t.stop()
        await srv.stop()
        await broker.stop()
        await settle()
        return mqtt_tries, iters, mqtt_wait, link_wait, channel, base, Snap.take(loop)

    tries, iters, mqtt_wait, link_wait, channel, base, end = run(main, monkeypatch=monkeypatch)
    assert channel == "link-unix", (mqtt_wait, link_wait)
    _bounded(tries, lo=5.0 * 0.8, hi=120 * 1.2, span=3600)
    assert iters < 3600 / 0.2, iters               # link loop: socket missing -> backoff, not a spin
    assert mqtt_wait <= 120 * 1.2 + 10 and link_wait <= 30 * 1.2 + 2, (mqtt_wait, link_wait)
    assert end.within(base), (base, end)


def test_miio_lan_device_silent_at_boot_then_answers(monkeypatch):
    from unihome.core.bus import AVAILABILITY
    from unihome.transports.miio_lan import push as PU
    from unihome.transports.miio_lan.transport import MiioLanTransport

    from ..miio.fake_device import FakeDevice
    from ..miio.test_transport import info

    class Dev(FakeDevice):
        def datagram_received(self, data, addr):
            self.seen.append(asyncio.get_running_loop().time())
            if self.silent:
                return
            if PU.is_probe(data):
                self.udp.sendto(PU.build_probe_reply(self.hdr_did, self.stamp), addr)
                return
            super().datagram_received(data, addr)

    async def no_broadcast(self, *a, **kw):        # never broadcast HELLO onto a real LAN
        return 0

    monkeypatch.setattr(MiioLanTransport, "rediscover_stale", no_broadcast)

    async def main(loop):
        dev = await Dev.create()
        dev.seen = []
        dev.silent = True
        bus = EventBus()
        avail = []
        bus.subscribe(AVAILABILITY, avail.append)
        base = Snap.take(loop)
        t = MiioLanTransport(bus, [info(dev, "901")], bind_host="127.0.0.1", subscribe=True)
        await t.start()
        it0 = loop.iterations
        await asyncio.sleep(2 * 3600)
        iters = loop.iterations - it0
        probes = list(dev.seen)
        dev.silent = False
        t_up = loop.time()
        while not (avail and avail[-1][1]) and loop.time() - t_up < 900:
            await asyncio.sleep(1)
        waited = loop.time() - t_up
        await t.stop()
        dev.close()
        await settle()
        return probes, iters, waited, avail[-1] if avail else None, base, Snap.take(loop)

    probes, iters, waited, last, base, end = run(main, monkeypatch=monkeypatch)
    assert last is not None and last[1] is True, (waited, last)
    # bursts of 4 probes 5 s apart, bursts at most 300 s apart
    bursts = [b for a, b in zip(probes, probes[1:]) if b - a > 6]
    assert len(probes) <= 2 * 3600 / 300 * 4 + 40, len(probes)
    assert len(bursts) >= 2 * 3600 / 300 - 2, len(bursts)
    assert max(b - a for a, b in zip(probes, probes[1:])) <= 300 + 5 + 1      # sleep + probe wait
    assert iters < len(probes) * 40, (iters, len(probes))
    assert waited <= 300 + 25, waited
    assert end.within(base), (base, end)
