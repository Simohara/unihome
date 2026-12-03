"""A central hub with realistic timings, behind the real HA runtime (loopback only).

``RealisticHub`` extends the t-central ``FakeHub`` (TLS MQTT 5 + MIPS frames on 127.0.0.1):

* every request costs the device's own time: Wi-Fi 40-150 ms, Mesh / BLE 150-400 ms,
  sleepy BLE 2.5 s (it answers late) - fixed per device from a seeded RNG, with jitter;
* the hub works on at most ``workers`` requests at once (an assumption; the real hub's
  limit is not documented), extra requests queue inside the hub;
* a successful set is echoed as a property push ``echo_ms`` after the reply, but only to
  clients that subscribed that device (as the hub does);
* some devices have ``pushAvailable: false``: the hub never pushes for them.

``HubHome`` wires the real ``CentralMipsTransport`` (pinned to the fake hub's port) into the
HA test harness, so a write goes HA entity -> runtime -> Hub -> router -> transport -> TLS
-> fake hub and back. Every device uses the harness's fake light / plug specs.
"""
from __future__ import annotations

import asyncio
import random
import time
from dataclasses import dataclass
from typing import Any

from unihome.core.types import TransportKind
from unihome.stack import FactoryUnavailable
from unihome.transports.central_mips import CentralMipsTransport, StaticCertProvider

from ..central.fakes import FakeHub, Pki
from ..ha.conftest import LIGHT_URN, PLUG_URN, Harness

K = TransportKind

#: readable props of the harness specs (tests/ha/fixtures) with a plausible value
PLUG_PROPS = {(1, 1): "fake", (1, 2): "fake.plug.v1", (2, 1): False, (2, 2): 31.5,
              (3, 1): 1.25, (3, 2): 12.0, (4, 1): False, (5, 1): False}
LIGHT_PROPS = {(1, 1): "fake", (1, 2): "fake.light.v1", (2, 1): False, (2, 2): 50,
               (2, 3): 4000, (2, 4): 0xFFFFFF, (2, 5): 0, (3, 1): 0, (3, 2): False}


@dataclass
class Dev:
    did: str
    kind: str            # "wifi" | "mesh" | "sleepy"
    light: bool
    push: bool
    base_ms: float


def layout(n: int = 54, *, seed: int = 12, no_push: int = 3, sleepy: int = 3,
           mesh_share: float = 0.35) -> list[Dev]:
    """``n`` devices like the user's hub: mostly Wi-Fi, about a third Mesh/BLE, a few sleepy
    BLE remotes, a few the hub cannot push for. Same list for the same arguments."""
    rng = random.Random(seed)
    out: list[Dev] = []
    n_mesh = int(round(n * mesh_share))
    for i in range(n):
        did = str(5000 + i)
        if i < sleepy:
            kind, base = "sleepy", 2500.0
        elif i < sleepy + n_mesh:
            kind, base = "mesh", rng.uniform(150.0, 400.0)
        else:
            kind, base = "wifi", rng.uniform(40.0, 150.0)
        push = not (sleepy <= i < sleepy + no_push) and not (n - no_push <= i)
        out.append(Dev(did, kind, light=(i % 3 == 0), push=push, base_ms=base))
    return out


class RealisticHub(FakeHub):
    def __init__(self, ssl_ctx: Any, devs: list[Dev], *, workers: int = 8, echo_ms: float = 30.0,
                 scale: float = 1.0, seed: int = 7) -> None:
        devices = {
            d.did: {"name": f"Dev {d.did}", "model": "fake.light.v1" if d.light else "fake.plug.v1",
                    "urn": LIGHT_URN if d.light else PLUG_URN, "online": True,
                    "specV2Access": True, "pushAvailable": d.push}
            for d in devs
        }
        super().__init__(ssl_ctx, devices)
        self.devs = {d.did: d for d in devs}
        self.props = {}
        for d in devs:
            for (s, p), v in (LIGHT_PROPS if d.light else PLUG_PROPS).items():
                self.props[(d.did, s, p)] = v
        self.workers = asyncio.Semaphore(workers)
        self.echo_ms = echo_ms
        self.scale = scale             # < 1 makes a quick test run of the same shape
        self.fail_sets: set[str] = set()   # dids whose writes the device rejects
        self.rng = random.Random(seed)
        self.active = 0
        self.peak = 0
        self.per_did_active: dict[str, int] = {}
        self.per_did_peak: dict[str, int] = {}
        self.log: list[tuple[str, str, float]] = []   # (method, did, monotonic at start)

    async def stop(self) -> None:
        """Stop accepting first: a client that reconnects during the kick would otherwise keep
        ``wait_closed`` (Python 3.12) waiting for ever."""
        server, self.server = self.server, None
        if server is not None:
            server.close()
        await self.kick()
        if server is not None:
            try:
                await asyncio.wait_for(server.wait_closed(), 2.0)
            except TimeoutError:
                pass

    def device_ms(self, did: str | None) -> float:
        d = self.devs.get(did or "")
        if d is None:
            return 5.0
        return d.base_ms * self.rng.uniform(0.85, 1.15)

    @staticmethod
    def _did_of(method: str, inner: dict) -> str | None:
        if method == "proxy/get":
            return str(inner.get("did"))
        if method == "proxy/rpcReq":
            params = (inner.get("rpc") or {}).get("params")
            if isinstance(params, list) and params:
                return str(params[0].get("did"))
            if isinstance(params, dict):
                return str(params.get("did"))
        return None

    async def _handle(self, w, topic: str, raw: bytes) -> None:
        import json

        from unihome.transports.central_mips import protocol as P

        if not topic.startswith("master/"):
            return
        method = topic[len("master/"):]
        fr = P.unpack_frame(raw)
        self.frames.append(fr)
        inner = json.loads(fr.payload)
        self.requests.append((method, inner))
        if method in self.mute:
            return
        did = self._did_of(method, inner)
        async with self.workers:
            self.active += 1
            self.peak = max(self.peak, self.active)
            if did is not None:
                n = self.per_did_active.get(did, 0) + 1
                self.per_did_active[did] = n
                self.per_did_peak[did] = max(self.per_did_peak.get(did, 0), n)
            self.log.append((method, did or "", time.monotonic()))
            try:
                await asyncio.sleep(self.device_ms(did) * self.scale / 1000.0)
                if method == "proxy/rpcReq" and did in self.fail_sets:
                    res: Any = {"result": [{"did": did, "code": -704042011}]}
                else:
                    res = self._answer(method, inner)
            finally:
                self.active -= 1
                if did is not None:
                    self.per_did_active[did] -= 1
        await self._send(w, fr.ret_topic, self.frame(res, fr.mid))
        if method == "proxy/rpcReq" and did not in self.fail_sets:
            rpc = inner.get("rpc") or {}
            if rpc.get("method") == "set_properties" and self.devs.get(did or "") and self.devs[did].push:
                [it] = rpc["params"]
                asyncio.get_running_loop().create_task(self._echo(it))

    async def _echo(self, it: dict) -> None:
        await asyncio.sleep(self.echo_ms * self.scale / 1000.0)
        await self.notify(str(it["did"]), "property", f"{it['siid']}.{it['piid']}",
                          {"did": str(it["did"]), "siid": it["siid"], "piid": it["piid"],
                           "value": it["value"]})

    async def change(self, did: str, siid: int, piid: int, value: Any) -> None:
        """A device changed on its own (button, app): the hub pushes it if it can."""
        self.props[(did, siid, piid)] = value
        if self.devs[did].push:
            await self.notify(did, "property", f"{siid}.{piid}",
                              {"did": did, "siid": siid, "piid": piid, "value": value})


FAST_LINK = {"request_timeout": 10.0, "connect_timeout": 3.0, "reconnect_min": 0.05,
             "reconnect_max": 0.2, "keepalive": 0}


class HubHome(Harness):
    """HA harness whose only path is the real central_mips transport on the fake hub."""

    def __init__(self, hass: Any, spec_loader: Any, hub: RealisticHub, pki: Pki,
                 link: dict | None = None, router: dict | None = None) -> None:
        super().__init__(hass, spec_loader)
        self.hub = hub
        self.pki = pki
        self.link = dict(FAST_LINK, **(link or {}))
        self.router_options = dict(router or {})
        self.central: CentralMipsTransport | None = None

    def install(self) -> None:
        from unihome.stack import build_stack

        super().install()
        home = self

        async def factory(options, bus, providers, parts=None):
            opts = dict(options)
            if home.router_options:
                opts["router"] = dict(home.router_options)
            return await build_stack(opts, bus, providers, parts=parts)

        self.hass.data["unihome"]["stack_factory"] = factory

    def _factory(self, kind: TransportKind):
        def make(ctx):
            if kind is not K.CENTRAL_MIPS:
                raise FactoryUnavailable(f"{kind.value} is not in this home")
            t = CentralMipsTransport(
                ctx.bus, {**self.link, "host": "127.0.0.1", "port": self.hub.port},
                cert_provider=StaticCertProvider(self.pki.client_bundle()),
            )
            self.central = t
            return t
        return make

    def options(self, extra: dict | None = None) -> dict:
        return {
            "poll_interval": 0,
            "transports": {k: {"enabled": k == "central_mips"} for k in
                           ("gateway_root", "central_mips", "miio_lan", "cloud_mqtt", "cloud_http",
                            "xiaomihub")},
            **(extra or {}),
        }

    async def boot(self, extra: dict | None = None):
        return await self.setup(mode="local", options=self.options(extra))
