"""perf5: the bench's indexed device registry answers like the HA stub's scan."""
from __future__ import annotations

import random

import pytest

from bench import scale


@pytest.fixture
def registry_cls():
    from homeassistant.helpers import device_registry as dr

    cls = dr.DeviceRegistry
    saved = cls.async_get_device
    had = "_bench_indexed" in cls.__dict__
    yield cls
    cls.async_get_device = saved
    if not had and "_bench_indexed" in cls.__dict__:
        del cls._bench_indexed


def _fill(reg, rng, n):
    from homeassistant.helpers.device_registry import DeviceEntry

    pool = [("unihome", f"d{i}") for i in range(n)] + [("mac", f"m{i}") for i in range(n // 3)]
    for i in range(n):
        idents = {pool[i], rng.choice(pool)} if i % 4 == 0 else {pool[i]}
        reg.devices[f"dev{i}"] = DeviceEntry(id=f"dev{i}", identifiers=idents)
    return pool


def test_indexed_lookup_equals_the_scan(registry_cls):
    from homeassistant.helpers.device_registry import DeviceRegistry

    scan = registry_cls.async_get_device
    rng = random.Random(5)
    reg = DeviceRegistry()
    pool = _fill(reg, rng, 60)
    scale._index_device_registry()
    scale._index_device_registry()                       # idempotent
    assert registry_cls.async_get_device is not scan
    for _ in range(300):
        ids = set(rng.sample(pool + [("x", "none")], rng.randint(1, 3)))
        assert registry_cls.async_get_device(reg, ids) is scan(reg, ids)
    # devices added after the first lookup are seen too (the index grows with the registry)
    from homeassistant.helpers.device_registry import DeviceEntry

    reg.devices["late"] = DeviceEntry(id="late", identifiers={("unihome", "late")})
    assert registry_cls.async_get_device(reg, {("unihome", "late")}) is reg.devices["late"]
    assert registry_cls.async_get_device(reg, {("unihome", "nope")}) is None


def test_gate_skips_optional_panel_metrics_without_node_and_fails_on_a_slow_push():
    from bench import gate

    base = {"panel.push_ms": 4.0, "scale.500.entities": 2500.0}
    rows = {r["name"]: r for r in gate.compare(base, {"scale.500.entities": 2500.0})}
    assert rows["panel.push_ms"]["status"] == "skipped"                  # no node: not a failure
    assert not [r for r in rows.values() if r["name"].startswith("panel.") and r["status"] == "missing"]
    assert rows["scale.500.start_cpu_ms"]["status"] == "missing"          # a scale metric is not optional
    slow = {r["name"]: r for r in gate.compare(base, {"panel.push_ms": 140.0})}   # the old full repaint
    assert slow["panel.push_ms"]["status"] == "regressed"
    ok = {r["name"]: r for r in gate.compare(base, {"panel.push_ms": 9.0})}
    assert ok["panel.push_ms"]["status"] == "ok"
    assert [m.name for m in gate.METRICS if m.optional] == ["panel.first_render_ms", "panel.push_ms",
                                                           "panel.hass_change_ms"]


def test_panel_bench_runs_and_counts_cards():
    import shutil

    if shutil.which("node") is None:
        pytest.skip("node not installed")
    from bench import panel

    res = panel.run(devices=40, rounds=3, runs=1)
    assert res["devices"] == 40 and res["first_render_cards"] == 40
    assert res["unrelated_state_cards"] == 0           # a state change nobody shows repaints nothing
    assert res["push_ms_median"] >= 0
