"""Regression tests for multi-path failover, cloud standby recovery, and bounded router state."""
from __future__ import annotations

import asyncio

import pytest

from unihome.core.bus import AVAILABILITY, EVENT, PROP, EventBus
from unihome.core.types import ActionCall, Event, PropKey, PropValue, TransportKind as K
from unihome.router import BreakerState, RouterConfig, TransportRouter
from unihome.transports.base import AmbiguousTransportError, TransportError

from .fakes import FakeTransport


async def test_all_local_paths_drop_failover_to_cloud_and_recover_fastest_local(
    bus: EventBus, clock
) -> None:
    cfg = RouterConfig(breaker_failures=2, breaker_cooldown=5.0, hedge_reads=False, explore_every=2)
    xhub = FakeTransport(K.XIAOMIHUB, bus)
    gw = FakeTransport(K.GATEWAY_ROOT, bus)
    central = FakeTransport(K.CENTRAL_MIPS, bus)
    miio = FakeTransport(K.MIIO_LAN, bus)
    cloud_mqtt = FakeTransport(K.CLOUD_MQTT, bus)
    cloud_http = FakeTransport(K.CLOUD_HTTP, bus)
    router = TransportRouter([cloud_http, cloud_mqtt, miio, central, gw, xhub], bus, config=cfg, clock=clock)

    did = "d1"
    key = PropKey(did, 2, 1)

    # Seed measured latencies so miio is >2x faster than xhub/gw/central once healthy.
    for t, ms in ((xhub, 30.0), (gw, 40.0), (central, 50.0), (miio, 5.0), (cloud_mqtt, 120.0)):
        for op in ("read", "write"):
            ps = router._ostats(router.name_of(t), did, op)
            for _ in range(5):
                ps.add_latency(ms)

    assert router.candidates(did, "read")[0] is miio
    assert router.candidates(did, "write")[0] is miio

    # All four local paths drop -> reads and writes immediately fail over to cloud_mqtt standby.
    for t in (xhub, gw, central, miio):
        t.fail = TransportError("local link down")

    for _ in range(2):
        router._reads.clear()
        (pv,) = await router.get_props([key])
        assert pv.source is K.CLOUD_MQTT

    for t in (xhub, gw, central, miio):
        assert router._breaker(t, did).state is BreakerState.OPEN

    (w_pv,) = await router.set_props([PropValue(key, True)])
    assert w_pv.source is K.CLOUD_MQTT

    # Local links recover after cooldown -> local paths beat cloud at once, and exploration
    # probes half-open miio so the fastest local path reclaims primary.
    for t in (xhub, gw, central, miio):
        t.fail = None
    clock.advance(5.0)
    assert router.candidates(did, "read")[0] is xhub

    for _ in range(6):
        router._reads.clear()
        await router.get_props([key])
    assert router._breaker(miio, did).state is BreakerState.CLOSED
    assert router.candidates(did, "read")[0] is miio

    router._reads.clear()
    (pv_rec,) = await router.get_props([key])
    assert pv_rec.source is K.MIIO_LAN

    (w_rec,) = await router.set_props([PropValue(key, False)])
    assert w_rec.source is K.MIIO_LAN


async def test_hedge_prestart_cancel_releases_half_open_probe_slot(bus: EventBus, clock) -> None:
    """Cancelling a newly launched hedge task before it steps must release its half-open probe."""
    cfg = RouterConfig(
        hedge_reads=True,
        hedge_default_delay=0.005,
        hedge_min_delay=0.005,
        hedge_tail_ratio=0.0,
        breaker_failures=1,
        breaker_cooldown=5.0,
        explore_every=0,
    )

    class PrimaryDoneRightAtHedge(FakeTransport):
        async def get_props(self, keys):
            self.calls.append(("get_props", list(keys)))
            await asyncio.sleep(0.01)
            return [PropValue(key=k, value=1, source=self.kind) for k in keys]

    primary = PrimaryDoneRightAtHedge(K.XIAOMIHUB, bus)
    backup = FakeTransport(K.MIIO_LAN, bus, delay=0.05)
    router = TransportRouter([primary, backup], bus, config=cfg, clock=clock)

    did = "d1"
    key = PropKey(did, 2, 1)

    # Force backup open, then advance past cooldown so backup is HALF_OPEN.
    br = router._breaker(backup, did)
    br.force_open()
    clock.advance(5.0)
    assert br.state is BreakerState.HALF_OPEN

    # Primary wins after hedge is launched; backup must still be acquirable afterwards.
    (pv,) = await router.get_props([key])
    assert pv.source is K.XIAOMIHUB
    assert br.acquire() is True
    br.release()


async def test_call_action_never_double_executes_with_context_ambiguous_error(bus: EventBus) -> None:
    class CleanupErrorAfterAmbiguous(FakeTransport):
        async def call_action(self, call):
            self.calls.append(("call_action", call))
            try:
                raise AmbiguousTransportError("sent over link before disconnect")
            except AmbiguousTransportError:
                try:
                    raise OSError("cleanup failed")
                except OSError as exc:
                    raise TransportError("wrapper") from exc

    t1 = CleanupErrorAfterAmbiguous(K.XIAOMIHUB, bus)
    t2 = FakeTransport(K.CLOUD_HTTP, bus)
    router = TransportRouter([t1, t2], bus)

    with pytest.raises(AmbiguousTransportError):
        await router.call_action(ActionCall("d1", 3, 1))
    assert len(t1.calls) == 1
    assert t2.calls == []


async def test_router_prunes_transient_devices_and_keeps_pinned_or_active(bus: EventBus, clock) -> None:
    cfg = RouterConfig(max_tracked_devices=10, hedge_reads=False, explore_every=0, write_noop_window=60.0)
    hub = FakeTransport(K.CENTRAL_MIPS, bus, reach=["pinned-1", *(f"churn-{i}" for i in range(40))])
    router = TransportRouter([hub], bus, config=cfg, clock=clock)

    router.pin("pinned-1", K.CENTRAL_MIPS)
    await router.get_props([PropKey("pinned-1", 2, 1)])
    await router.set_props([PropValue(PropKey("pinned-1", 2, 1), 1)])

    for i in range(40):
        did = f"churn-{i}"
        await router.get_props([PropKey(did, 2, 1)])
        bus.publish(PROP, PropValue(PropKey(did, 2, 1), i, source=K.CENTRAL_MIPS))

    assert len(router._tracked_dids) <= 10
    assert "pinned-1" in router._tracked_dids
    assert ("central_mips", "pinned-1") in router._breakers
    # Oldest churned DIDs were pruned across all per-DID tables
    assert ("central_mips", "churn-0") not in router._breakers
    assert ("central_mips", "churn-0") not in router._path_stats
    assert ("central_mips", "churn-0", "read") not in router._op_stats
    assert (K.CENTRAL_MIPS, "churn-0") not in router._push
    assert PropKey("churn-0", 2, 1) not in router._confirmed


def test_availability_online_does_not_allocate_breaker_unless_existing(bus: EventBus) -> None:
    hub = FakeTransport(K.CENTRAL_MIPS, bus)
    router = TransportRouter([hub], bus)

    bus.publish(AVAILABILITY, ("unseen-1", True, K.CENTRAL_MIPS))
    assert ("central_mips", "unseen-1") not in router._breakers

    bus.publish(AVAILABILITY, ("unseen-1", False, K.CENTRAL_MIPS))
    assert router._breakers[("central_mips", "unseen-1")].state is BreakerState.OPEN

    bus.publish(AVAILABILITY, ("unseen-1", True, K.CENTRAL_MIPS))
    assert router._breakers[("central_mips", "unseen-1")].state is BreakerState.CLOSED


def test_recent_events_burst_is_bounded_within_dup_window(bus: EventBus, clock) -> None:
    class PushCentral(FakeTransport):
        @property
        def supports_push(self) -> bool:
            return True

    central = PushCentral(K.CENTRAL_MIPS, bus)
    router = TransportRouter([central], bus, clock=clock)
    now = clock()
    for i in range(4097):
        router._recent_events[(f"d{i}", 1, 1)] = (now, {K.CENTRAL_MIPS})
    bus.publish(EVENT, Event("fresh", 4, 1, source=K.CENTRAL_MIPS))
    assert len(router._recent_events) <= 2050
    assert ("fresh", 4, 1) in router._recent_events
