"""The reconnect delay after a session ends, shared by the xiaomihub MQTT and link loops."""
from __future__ import annotations

import asyncio

from unihome.net.backoff import Backoff
from unihome.transports.xiaomihub import XhubConfig, XiaomiHubTransport

from ..xhub.fakes import FakeBroker, FakeHub
from .rig import Dials, free_port
from .vclock import run


def test_stable_after_is_the_old_inline_formula():
    from unihome.net.backoff import stable_after

    for mx in (0.05, 0.2, 1.0, 14.9, 15.0, 30.0, 120.0):
        assert stable_after(mx) == min(15.0, max(0.2, mx))


def test_after_session_resets_on_a_stable_session_else_backs_off():
    from unihome.net.backoff import after_session

    b = Backoff(1.0, 8.0)
    assert [after_session(b, 0.1, stable_s=15, settle_s=0.5) for _ in range(5)] == [1, 2, 4, 8, 8]
    assert after_session(b, 15.0, stable_s=15, settle_s=0.5) == 0.5
    assert b.attempt == 0
    assert after_session(b, 0.1, stable_s=15, settle_s=0.5) == 1


def test_xiaomihub_reconnect_delays_pinned(monkeypatch):
    """Short sessions back off (spread jitter around 5, 10, 20 ... 120 s); after a session that
    lasted >= 15 s the next try comes after min(1, rediscover_min_s) = 1 s."""
    async def main(loop):
        dials = Dials(loop, monkeypatch)
        port = free_port()
        broker = await FakeBroker().start(port)
        hub = FakeHub(broker)
        hub.availability(True)
        hub.add_mesh_switch("5001")
        t = XiaomiHubTransport(EventBus(), XhubConfig(mqtt_ports=(port,), http_ports=(free_port(),)))
        await t.start()
        for _ in range(4):                     # four short sessions
            for _ in range(400):
                if t.health.connected:
                    break
                await asyncio.sleep(0.25)
            await broker.drop_clients()
            await asyncio.sleep(0.1)
        for _ in range(800):
            if t.health.connected:
                break
            await asyncio.sleep(0.25)
        await asyncio.sleep(60)                # a stable session
        await broker.drop_clients()
        await asyncio.sleep(0.5)
        for _ in range(400):
            if t.health.connected:
                break
            await asyncio.sleep(0.05)
        await t.stop()
        await broker.stop()
        return Dials.gaps(dials.times(f"127.0.0.1:{port}"))

    from unihome.core.bus import EventBus

    gaps = run(main, monkeypatch=monkeypatch)
    for g, base in zip(gaps[:4], (5, 10, 20, 40)):
        assert base * 0.8 <= g <= base * 1.2 + 1, gaps
    assert len(gaps) == 5, gaps
    assert 60 < gaps[4] <= 60 + 0.5 + 1.0 + 0.5, gaps      # stable session: back after 1 s


def test_link_reconnect_delays_pinned(sockdir, monkeypatch):
    """Link loop: short sessions back off around 0.2, 0.4, 0.8, 1.6 s; after a session of >= 15 s
    the next try comes after reconnect_min_s = 0.2 s."""
    import os

    from unihome.core.bus import EventBus
    from unihome.transports.xiaomihub.link import LinkConfig, LinkedXiaomiHubTransport

    from ..link.test_transport import ref_server

    async def main(loop):
        dials = Dials(loop, monkeypatch)
        path = os.path.join(sockdir, "l.sock")
        srv = await ref_server().start_unix(path)
        t = LinkedXiaomiHubTransport(EventBus(), XhubConfig(mqtt_ports=(free_port(),), http_ports=(free_port(),)),
                                     LinkConfig(socket_paths=(path,), tcp_port=0))
        await t.start()

        async def wait_link():
            for _ in range(2000):
                if t.channel == "link-unix":
                    return
                await asyncio.sleep(0.01)

        for _ in range(4):
            await wait_link()
            await srv.drop_clients()
            await asyncio.sleep(0.01)
        await wait_link()
        await asyncio.sleep(60)
        await srv.drop_clients()
        await asyncio.sleep(0.01)
        await wait_link()
        await t.stop()
        await srv.stop()
        return Dials.gaps(dials.times(f"unix:{path}"))

    gaps = run(main, monkeypatch=monkeypatch)
    assert len(gaps) == 5, gaps
    for g, base in zip(gaps[:4], (0.2, 0.4, 0.8, 1.6)):
        assert base * 0.8 <= g <= base * 1.2 + 0.05, gaps
    assert 60 < gaps[4] <= 60 + 0.2 + 0.1, gaps
