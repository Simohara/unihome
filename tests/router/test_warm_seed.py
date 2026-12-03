"""Tests for TransportRouter warm-start latency seed export and seeding."""
from __future__ import annotations

import math

from unihome.core.types import PropKey, TransportKind as K
from unihome.router import RouterConfig, TransportRouter

from .fakes import FakeTransport


def _mk(bus, *specs, config: RouterConfig | None = None, clock=None):
    ts = [FakeTransport(k, bus, **kw) for k, kw in specs]
    kw = {"config": config or RouterConfig()}
    if clock is not None:
        kw["clock"] = clock
    return TransportRouter(ts, bus, **kw), ts


def test_export_latency_seeds_filters_and_respects_recent_tracked_order(bus):
    r, _ = _mk(bus, (K.XIAOMIHUB, {}), (K.CENTRAL_MIPS, {}), (K.CLOUD_HTTP, {}))

    # Touch d1, d2, d3 in order; then touch d1 again so d1 becomes most recent: [d2, d3, d1].
    r._stats("xiaomihub", "d1").add_latency(1.456)
    r._stats("central_mips", "d1").add_latency(5.123)
    r._stats("xiaomihub", "d2").add_latency(2.2)
    r._stats("xiaomihub", "d3").add_latency(3.3)
    r._touch_did("d1")

    # Invalid / out-of-bounds / empty stats must be omitted.
    r._stats("xiaomihub", "d_empty")  # 0 samples
    r._stats("xiaomihub", "d_zero").add_latency(0.0)
    r._stats("xiaomihub", "d_huge").add_latency(5000.01)
    r._stats("xiaomihub", "d_edge_ok").add_latency(5000.0)

    all_seeds = r.export_latency_seeds()
    assert all_seeds["d1"] == {"xiaomihub": 1.46, "central_mips": 5.12}
    assert all_seeds["d2"] == {"xiaomihub": 2.2}
    assert all_seeds["d3"] == {"xiaomihub": 3.3}
    assert all_seeds["d_edge_ok"] == {"xiaomihub": 5000.0}
    assert "d_empty" not in all_seeds
    assert "d_zero" not in all_seeds
    assert "d_huge" not in all_seeds

    # Recent order is d_edge_ok, d1, d3, d2 -> capping to 2 keeps d_edge_ok and d1.
    top2 = r.export_latency_seeds(max_devices=2)
    assert list(top2.keys()) == ["d_edge_ok", "d1"]
    assert r.export_latency_seeds(max_devices=0) == {}
    assert r.export_latency_seeds(max_devices=-5) == {}


def test_seed_latencies_cold_boot_ordering_and_zero_ok_inflation(bus):
    cfg = RouterConfig(min_samples=3, faster_ratio=2.0)
    r, (xh, central, cloud) = _mk(
        bus,
        (K.XIAOMIHUB, {"reach": ("d1", "d2")}),
        (K.CENTRAL_MIPS, {"reach": ("d1", "d2")}),
        (K.CLOUD_HTTP, {"reach": ("d1", "d2")}),
        config=cfg,
    )

    # d1: xiaomihub typical 1.5ms, central 5.0ms, cloud 150ms -> xiaomihub stays first.
    # d2: xiaomihub slow (25ms) vs central fast (5ms, >2x faster) -> central promoted first at t=0!
    # Even if cloud seed were 0.5ms on d2, cloud must never overtake healthy local paths.
    n = r.seed_latencies({
        "d1": {"xiaomihub": 1.5, "central_mips": 5.0, "cloud_http": 150.0},
        "d2": {"xiaomihub": 25.0, "central_mips": 5.0, "cloud_http": 0.5},
    })
    assert n == 6

    assert r.candidates("d1", "read") == [xh, central, cloud]
    assert r.candidates("d2", "read") == [central, xh, cloud]
    assert r.candidates("d2", "write") == [central, xh, cloud]

    ex1 = r.explain("d1")
    read_rows = {row["name"]: row for row in ex1["ops"]["read"]["paths"]}
    assert read_rows["xiaomihub"]["p50_ms"] == 1.5
    assert read_rows["xiaomihub"]["latency_from"] == "device_op"
    assert read_rows["central_mips"]["p50_ms"] == 5.0
    assert read_rows["cloud_http"]["p50_ms"] == 150.0

    # Zero .ok inflation and last_ok remains None on both device and op windows.
    m1 = r.metrics("d1")
    for path_name, expected_ms in (("xiaomihub", 1.5), ("central_mips", 5.0), ("cloud_http", 150.0)):
        assert m1[path_name]["ok"] == 0
        assert m1[path_name]["samples"] == 3
        assert m1[path_name]["p50_ms"] == expected_ms
        assert m1[path_name]["ops"]["read"]["ok"] == 0
        assert m1[path_name]["ops"]["read"]["samples"] == 3
        assert r._path_stats[(path_name, "d1")].last_ok is None
        assert r._op_stats[(path_name, "d1", "read")].last_ok is None


async def test_seed_latencies_never_overwrites_live_samples_and_real_traffic_replaces(bus):
    cfg = RouterConfig(min_samples=3, latency_window=4, hedge_reads=False)
    r, (xh, central) = _mk(
        bus,
        (K.XIAOMIHUB, {"reach": ("d1",), "delay": 0.002}),
        (K.CENTRAL_MIPS, {"reach": ("d1",), "delay": 0.005}),
        config=cfg,
    )

    # Perform 1 live read on xiaomihub before seeds arrive.
    await r.get_props([PropKey("d1", 2, 1)])
    live_ps = r._path_stats[("xiaomihub", "d1")]
    assert live_ps.ok == 1
    assert live_ps.samples == 1
    live_ms = live_ps.p50()

    # Seeding must skip xiaomihub (already has live sample) and only seed central_mips.
    seeded = r.seed_latencies({"d1": {"xiaomihub": 999.0, "central_mips": 45.0}})
    assert seeded == 1
    assert live_ps.ok == 1
    assert live_ps.samples == 1
    assert live_ps.p50() == live_ms
    assert r._path_stats[("central_mips", "d1")].p50() == 45.0
    assert r._path_stats[("central_mips", "d1")].ok == 0

    # Calling seed_latencies a second time does not duplicate samples on central_mips.
    assert r.seed_latencies({"d1": {"central_mips": 12.0}}) == 0
    assert r._path_stats[("central_mips", "d1")].samples == 3
    assert r._path_stats[("central_mips", "d1")].p50() == 45.0

    # On a fresh router seeded with 3 samples in a window of 4, real traffic replaces the seed
    # while keeping .ok strictly equal to the real call count.
    r2, _ = _mk(bus, (K.XIAOMIHUB, {"reach": ("d1",), "delay": 0.002}), config=cfg)
    assert r2.seed_latencies({"d1": {"xiaomihub": 200.0}}) == 1
    for i in range(1, 5):
        await r2.get_props([PropKey("d1", 2, 1)])
        assert r2.metrics("d1")["xiaomihub"]["ok"] == i
    assert r2.metrics("d1")["xiaomihub"]["p50_ms"] < 50.0


def test_seed_latencies_validates_bounds_types_and_did_cap(bus):
    cfg = RouterConfig(min_samples=5, max_tracked_devices=3)
    r, _ = _mk(bus, (K.XIAOMIHUB, {}), config=cfg)

    assert r.seed_latencies(None) == 0  # type: ignore[arg-type]
    assert r.seed_latencies(["not", "a", "dict"]) == 0  # type: ignore[arg-type]

    bad_and_good = {
        "": {"xiaomihub": 1.5},
        123: {"xiaomihub": 1.5},  # type: ignore[dict-item]
        "d_bad_map": "not_a_mapping",
        "d_all_invalid": {
            "": 2.0,
            "p_bool_true": True,
            "p_bool_false": False,
            "p_none": None,
            "p_str": "1.5",
            "p_zero": 0.0,
            "p_neg": -3.0,
            "p_nan": math.nan,
            "p_inf": math.inf,
            "p_ninf": -math.inf,
            "p_over": 5000.01,
        },
        "d_valid_1": {"xiaomihub": 1.5, "bad": -1},
        "d_valid_2": {"xiaomihub@link-tcp": 0.8},
        "d_valid_3": {"central_mips": 5000.0},
        "d_valid_4_capped": {"xiaomihub": 2.5},
    }
    count = r.seed_latencies(bad_and_good)  # type: ignore[arg-type]
    # Invalid DIDs must not consume the 3-DID cap; d_valid_1..3 succeed, d_valid_4_capped is capped.
    assert count == 3
    assert ("xiaomihub", "d_valid_1") in r._path_stats
    assert ("xiaomihub@link-tcp", "d_valid_2") in r._path_stats
    assert ("central_mips", "d_valid_3") in r._path_stats
    assert ("xiaomihub", "d_valid_4_capped") not in r._path_stats
    # min_samples=5 is capped at n=3 warm samples.
    assert r._path_stats[("xiaomihub", "d_valid_1")].samples == 3
