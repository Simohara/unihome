"""Tests for the local-first routing invariant, local latency promotion, and cloud failover."""
from __future__ import annotations

import pytest

from unihome.core.bus import AVAILABILITY, EVENT, PROP, EventBus
from unihome.core.types import ActionCall, Event, PropKey, PropValue, TransportKind as K
from unihome.router import BreakerState, RouterConfig, TransportRouter
from unihome.transports.base import TransportError

from .fakes import FakeTransport

DID = "d1"
KEY = PropKey(DID, 2, 1)
ACT = ActionCall(DID, 3, 1)
OPS = ("read", "write", "action")


class PushFakeTransport(FakeTransport):
    def __init__(self, kind: K, bus: EventBus, *, push: bool = True, **kw: object) -> None:
        super().__init__(kind, bus, **kw)
        self._push_enabled = push
        self.channel: str | None = None

    @property
    def supports_push(self) -> bool:
        return self._push_enabled


def _seed_latency(router: TransportRouter, t: FakeTransport, ms: float, *, n: int = 6) -> None:
    sname = router.stats_name(t)
    t.health.rtt_ms_ewma = ms
    for s in (router._stats(sname, DID), router._nstats(sname)):
        for _ in range(n):
            s.add_latency(ms)
    for op in OPS:
        for s in (router._ostats(sname, DID, op), router._nostats(sname, op)):
            for _ in range(n):
                s.add_latency(ms)


@pytest.mark.parametrize("local_kind", [K.MIIO_LAN, K.CENTRAL_MIPS])
def test_cloud_faster_latency_never_overtakes_healthy_local(
    bus: EventBus, clock, local_kind: K
) -> None:
    local = FakeTransport(local_kind, bus)
    cloud = FakeTransport(K.CLOUD_HTTP, bus)
    router = TransportRouter([cloud, local], bus, clock=clock)

    # Cloud is 15x faster than local across every latency window and even given lower priority num.
    _seed_latency(router, local, 150.0)
    _seed_latency(router, cloud, 10.0)
    router.set_priority(cloud, 1)

    for op in OPS:
        assert router.candidates(DID, op) == [local, cloud]

    ex = router.explain(DID)
    assert ex["badge"] == "local"
    assert ex["path"] == router.name_of(local)
    assert ex["reason"]["code"] == "local_first"
    for op in OPS:
        assert ex["ops"][op]["order"] == [router.name_of(local), "cloud_http"]
        cloud_row = ex["ops"][op]["paths"][1]
        assert cloud_row["name"] == "cloud_http"
        assert "faster" not in cloud_row["why"]


def test_cloud_fresh_push_never_overtakes_healthy_local(bus: EventBus, clock) -> None:
    miio = FakeTransport(K.MIIO_LAN, bus)
    central = PushFakeTransport(K.CENTRAL_MIPS, bus, push=True)
    cloud_mqtt = PushFakeTransport(K.CLOUD_MQTT, bus, push=True)
    cloud_http = PushFakeTransport(K.CLOUD_HTTP, bus, push=True)
    router = TransportRouter([cloud_http, cloud_mqtt, miio, central], bus, clock=clock)

    _seed_latency(router, central, 120.0)
    _seed_latency(router, miio, 100.0)
    _seed_latency(router, cloud_mqtt, 8.0)
    _seed_latency(router, cloud_http, 10.0)

    # Cloud paths emit fresh push updates while neither local path has pushed yet.
    bus.publish(PROP, PropValue(KEY, True, source=K.CLOUD_HTTP))
    bus.publish(EVENT, Event(DID, 4, 1, source=K.CLOUD_MQTT))
    assert set(router.push_sources(DID)) == {K.CLOUD_HTTP, K.CLOUD_MQTT}

    assert router.candidates(DID, "read") == [central, miio, cloud_mqtt, cloud_http]
    assert router.candidates(DID, "write") == [central, miio, cloud_mqtt, cloud_http]
    ex = router.explain(DID)
    assert ex["badge"] == "local"
    assert ex["path"] == "central_mips"
    assert ex["ops"]["read"]["order"] == ["central_mips", "miio_lan", "cloud_mqtt", "cloud_http"]

    # Local push on miio_lan/central_mips still reorders among healthy local paths on reads.
    miio_only = FakeTransport(K.MIIO_LAN, bus)
    cloud_only = PushFakeTransport(K.CLOUD_HTTP, bus, push=True)
    r2 = TransportRouter([cloud_only, miio_only], bus, clock=clock)
    bus.publish(PROP, PropValue(KEY, False, source=K.CLOUD_HTTP))
    assert r2.candidates(DID, "read") == [miio_only, cloud_only]
    assert r2.explain(DID)["badge"] == "local"


def test_local_vs_local_faster_ratio_promotion_preserved(bus: EventBus, clock) -> None:
    central = FakeTransport(K.CENTRAL_MIPS, bus)
    miio = FakeTransport(K.MIIO_LAN, bus)
    cloud = FakeTransport(K.CLOUD_HTTP, bus)
    router = TransportRouter([central, miio, cloud], bus, clock=clock)

    # Cloud is fastest overall (4 ms), miio is exactly 2x faster than central (20 ms vs 40 ms):
    # priority order holds (central -> miio -> cloud).
    _seed_latency(router, central, 40.0)
    _seed_latency(router, miio, 20.0)
    _seed_latency(router, cloud, 4.0)
    for op in OPS:
        assert router.candidates(DID, op) == [central, miio, cloud]

    # Once miio is strictly > 2x faster than central (12 ms vs 40 ms), miio overtakes central
    # while cloud (4 ms) still stays last.
    _seed_latency(router, miio, 12.0, n=12)
    for op in OPS:
        assert router.candidates(DID, op) == [miio, central, cloud]

    ex = router.explain(DID)
    assert ex["badge"] == "local"
    assert ex["path"] == "miio_lan"
    assert ex["reason"]["code"] == "faster"
    assert "faster" in ex["ops"]["read"]["paths"][0]["why"]
    assert ex["ops"]["read"]["order"] == ["miio_lan", "central_mips", "cloud_http"]

    # Direct _by_latency check: a second cloud path cannot transitively leapfrog an earlier local.
    cloud2 = FakeTransport(K.CLOUD_MQTT, bus)
    router.add_transport(cloud2)
    _seed_latency(router, cloud2, 1.0)
    sts = {id(t): BreakerState.CLOSED for t in (cloud, central, cloud2)}
    assert router._by_latency([cloud, central, cloud2], DID, "read", sts, None) == [
        cloud,
        central,
        cloud2,
    ]


async def test_cloud_failover_on_local_circuit_open_and_seamless_recovery(
    bus: EventBus, clock
) -> None:
    cfg = RouterConfig(breaker_failures=3, breaker_cooldown=5.0, hedge_reads=False, explore_every=0)
    miio = FakeTransport(K.MIIO_LAN, bus)
    cloud = PushFakeTransport(K.CLOUD_HTTP, bus, push=True)
    router = TransportRouter([miio, cloud], bus, config=cfg, clock=clock)

    _seed_latency(router, miio, 80.0)
    _seed_latency(router, cloud, 10.0)
    bus.publish(PROP, PropValue(KEY, 1, source=K.CLOUD_HTTP))

    # Healthy local handles traffic first despite faster/push-fresh cloud.
    (pv,) = await router.get_props([KEY])
    assert pv.source is K.MIIO_LAN
    assert cloud.calls == []

    # 3 consecutive local failures open miio's circuit; each read fails over seamlessly to cloud.
    miio.fail = TransportError("lan unreachable")
    for _ in range(3):
        router._reads.clear()
        (pv,) = await router.get_props([KEY])
        assert pv.source is K.CLOUD_HTTP

    assert router._breaker(miio, DID).state is BreakerState.OPEN
    assert router.candidates(DID, "read") == [cloud, miio]
    assert router.candidates(DID, "write") == [cloud, miio]
    ex_down = router.explain(DID)
    assert ex_down["badge"] == "cloud"
    assert ex_down["path"] == "cloud_http"
    assert ex_down["reason"]["code"] == "cloud_only"
    assert "miio_lan" in ex_down["reason"]["text_en"]

    # While miio circuit is open, cloud serves directly without touching miio.
    miio_calls_while_open = len(miio.calls)
    (w_pv,) = await router.set_props([PropValue(KEY, True)])
    act_res = await router.call_action(ACT)
    assert w_pv.source is K.CLOUD_HTTP
    assert act_res["via"] == "cloud_http"
    assert len(miio.calls) == miio_calls_while_open

    # Cooldown expires -> miio enters half-open ahead of cloud, probe succeeds, local recovers.
    miio.fail = None
    clock.advance(5.0)
    assert router._breaker(miio, DID).state is BreakerState.HALF_OPEN
    assert router.candidates(DID, "read") == [miio, cloud]

    router._reads.clear()
    (pv_rec,) = await router.get_props([KEY])
    assert pv_rec.source is K.MIIO_LAN
    assert router._breaker(miio, DID).state is BreakerState.CLOSED
    assert router.explain(DID)["badge"] == "local"

    # Explicit availability signal also transitions open -> closed cleanly.
    bus.publish(AVAILABILITY, (DID, False, K.MIIO_LAN))
    assert router.candidates(DID, "read") == [cloud, miio]
    bus.publish(AVAILABILITY, (DID, True, K.MIIO_LAN))
    assert router.candidates(DID, "read") == [miio, cloud]


async def test_cloud_failover_on_repeated_local_demotion_even_with_fresh_push(
    bus: EventBus, clock
) -> None:
    cfg = RouterConfig(
        breaker_failures=10,
        demote_min_attempts=5,
        demote_fail_rate=0.3,
        failure_memory=60.0,
        hedge_reads=False,
        explore_every=0,
    )
    central = PushFakeTransport(K.CENTRAL_MIPS, bus, push=True)
    cloud = FakeTransport(K.CLOUD_HTTP, bus)
    router = TransportRouter([central, cloud], bus, config=cfg, clock=clock)

    # Central has a fresh push, then flaps (3/5 failures < breaker_failures=10, >= 0.3 fail rate).
    bus.publish(PROP, PropValue(KEY, 42, source=K.CENTRAL_MIPS))
    assert router.candidates(DID, "read") == [central, cloud]

    for i in range(5):
        central.fail = TransportError("hub busy") if i % 2 == 0 else None
        router._reads.clear()
        await router.get_props([KEY])
        clock.advance(1.0)
    central.fail = None

    assert router._breaker(central, DID).state is BreakerState.CLOSED
    assert router.candidates(DID, "read") == [cloud, central]
    ex = router.explain(DID)
    assert ex["ops"]["read"]["order"] == ["cloud_http", "central_mips"]
    assert "demoted_failures" in ex["ops"]["read"]["paths"][1]["why"]

    router._reads.clear()
    (pv,) = await router.get_props([KEY])
    assert pv.source is K.CLOUD_HTTP

    # Failures age out past failure_memory -> local central_mips reclaims primary spot.
    clock.advance(61.0)
    assert router.candidates(DID, "read") == [central, cloud]
    router._reads.clear()
    (pv2,) = await router.get_props([KEY])
    assert pv2.source is K.CENTRAL_MIPS


async def test_explicit_pin_to_cloud_http_puts_cloud_first(bus: EventBus, clock) -> None:
    cfg = RouterConfig(breaker_failures=1, hedge_reads=False, explore_every=0)
    central = PushFakeTransport(K.CENTRAL_MIPS, bus, push=True)
    miio = FakeTransport(K.MIIO_LAN, bus)
    cloud = FakeTransport(K.CLOUD_HTTP, bus)
    router = TransportRouter([central, miio, cloud], bus, config=cfg, clock=clock)

    _seed_latency(router, central, 5.0)
    _seed_latency(router, miio, 5.0)
    _seed_latency(router, cloud, 250.0)
    bus.publish(PROP, PropValue(KEY, True, source=K.CENTRAL_MIPS))

    assert router.pin(DID, "cloud_http") == "cloud_http"
    for op in OPS:
        assert router.candidates(DID, op) == [cloud, central, miio]

    ex = router.explain(DID)
    assert ex["pinned"] == "cloud_http"
    assert ex["badge"] == "cloud"
    assert ex["path"] == "cloud_http"
    assert ex["reason"]["code"] == "pinned"

    (pv,) = await router.get_props([KEY])
    (w_pv,) = await router.set_props([PropValue(KEY, 1)])
    act = await router.call_action(ACT)
    assert pv.source is K.CLOUD_HTTP
    assert w_pv.source is K.CLOUD_HTTP
    assert act["via"] == "cloud_http"
    assert central.calls == [] and miio.calls == []

    # If pinned cloud opens its circuit, router falls back to healthy local; unpin restores local.
    cloud.fail = TransportError("cloud down")
    router._reads.clear()
    (pv_fb,) = await router.get_props([KEY])
    assert pv_fb.source is K.CENTRAL_MIPS

    cloud.fail = None
    clock.advance(10.0)
    assert router.pin(DID, None) is None
    assert router.candidates(DID, "read") == [central, miio, cloud]


async def test_multichannel_local_tight_tail_and_open_fallback_timeout_cap(
    bus: EventBus, clock
) -> None:
    cfg = RouterConfig(hedge_min_delay=0.005, explore_every=0)
    hub = PushFakeTransport(K.XIAOMIHUB, bus, push=False)
    hub.channel = "link-unix"
    miio = FakeTransport(K.MIIO_LAN, bus)
    router = TransportRouter([hub, miio], bus, config=cfg, clock=clock)

    # Record tight samples under stats_name ("xiaomihub@link-unix").
    sname = router.stats_name(hub)
    assert sname == "xiaomihub@link-unix"
    for _ in range(25):
        router._ostats(sname, DID, "read").add_latency(1.5)
        router._ostats(sname, DID, "write").add_latency(1.5)

    assert not router._has_tail(hub, DID)
    assert router.explain(DID)["ops"]["read"]["paths"][0]["hedge_s"] is None

    # With miio healthy, hub uses adaptive timeout; once miio's circuit opens, hub is the last
    # usable path so it keeps the full cap and skips hedge timers.
    assert router.explain(DID)["ops"]["read"]["paths"][0]["timeout_from"] == "measured"
    router._breaker(miio, DID).force_open()
    row = router.explain(DID)["ops"]["read"]["paths"][0]
    assert row["timeout_from"] == "cap"
    assert row["timeout_s"] == 10.0
    assert row["hedge_s"] is None

    hub.delay = 0.02
    (pv,) = await router.get_props([KEY])
    assert pv.source is K.XIAOMIHUB
    assert miio.calls == []


async def test_readonly_or_rejected_xiaomihub_write_fails_over_to_central(bus: EventBus, clock) -> None:
    """When xiaomihub rejects writes (-4003 / NotSupported), router fails over to central_mips."""
    from unihome.transports.base import NotSupported

    class _ReadOnlyLink(FakeTransport):
        def __init__(self, err: Exception) -> None:
            super().__init__(K.XIAOMIHUB, bus, reach=(DID,))
            self._err = err

        async def set_props(self, values):
            self.calls.append(("set_props", list(values)))
            raise self._err

    for err in (NotSupported("xiaomihub: read-only device"), TransportError("xiaomihub: write failed (-1)")):
        xhub = _ReadOnlyLink(err)
        central = FakeTransport(K.CENTRAL_MIPS, bus, reach=(DID,))
        router = TransportRouter([xhub, central], bus, clock=clock)
        (pv,) = await router.set_props([PropValue(KEY, True)])
        assert pv.source is K.CENTRAL_MIPS
        assert pv.code == 0
        assert len(xhub.calls) == 1
        assert len(central.calls) == 1
