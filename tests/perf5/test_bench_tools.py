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
