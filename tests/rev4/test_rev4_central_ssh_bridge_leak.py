"""R9 R1: an SSH fast-link started by a connection attempt is stopped when that attempt does
not finish (cancelled by stop()/reload while the broker has not answered yet).

Before the fix the bridge lived only in a local variable until the MQTT CONNACK arrived, so a
cancelled attempt left its ``ssh -N -L`` (or remote ``socat``) child running for good.
"""
from __future__ import annotations

import asyncio

from unihome.core.bus import EventBus
from unihome.transports.central_mips import CentralMipsTransport, CertSlot

CFG = {"request_timeout": 0.5, "connect_timeout": 30.0, "reconnect_min": 0.05, "reconnect_max": 0.2,
       "keepalive": 0, "rediscover_interval": 0.1,
       "ssh": {"enabled": True, "host": "10.0.0.2", "mode": "ssh_tunnel", "plaintext": True}}


async def _silent_broker():
    """Loopback TCP server that accepts and never sends CONNACK."""
    held: list[asyncio.StreamWriter] = []

    async def on_conn(_r, w):
        held.append(w)

    srv = await asyncio.start_server(on_conn, "127.0.0.1", 0)
    return srv, held, srv.sockets[0].getsockname()[1]


async def test_cancelled_connect_stops_the_bridge_it_started():
    srv, held, port = await _silent_broker()
    started = asyncio.Event()
    state = {"stopped": 0}

    class _Bridge:
        use_tls = False
        active_mode = "ssh_tunnel"
        remote_port = 1883

        def __init__(self, _cfg):
            pass

        async def start(self):
            started.set()
            return ("127.0.0.1", port)

        async def stop(self):
            state["stopped"] += 1

    tr = CentralMipsTransport(EventBus(), CFG, cert_provider=CertSlot(), ssh_bridge_factory=_Bridge)
    task = asyncio.ensure_future(tr._connect_once())
    try:
        await asyncio.wait_for(started.wait(), 5)
        while not held:                       # the MQTT connect is now waiting for CONNACK
            await asyncio.sleep(0.01)
        task.cancel()
        try:
            await task
        except asyncio.CancelledError:
            pass
        assert state["stopped"] == 1
        assert tr._ssh_bridge is None and tr._starting_bridge is None
    finally:
        if not task.done():
            task.cancel()
        for w in held:
            w.close()
        srv.close()
        await srv.wait_closed()
        await tr.stop()
