"""Regression tests for core Hub, EventBus, SpecLoader, and customizes audit fixes."""
from __future__ import annotations

import asyncio
from concurrent.futures import ThreadPoolExecutor

import pytest

from unihome.core.bus import EventBus
from unihome.core.customizes import catalog, miio2miot, names, store
from unihome.core.customizes.converters import FanConverter
from unihome.core.entities import EntityDesc, Platform, PropRef
from unihome.core.hub import Hub
from unihome.core.spec import SpecLoader, parse_spec


def test_event_bus_unsub_during_publish_and_cleans_empty_topic() -> None:
    bus = EventBus()
    seen: list[str] = []
    unsub_holder: list = []

    def h1(p: str) -> None:
        seen.append(f"h1:{p}")
        unsub_holder[0]()

    def h2(p: str) -> None:
        seen.append(f"h2:{p}")

    unsub_holder.append(bus.subscribe("t", h1))
    u2 = bus.subscribe("t", h2)
    bus.publish("t", "a")
    assert seen == ["h1:a", "h2:a"]

    seen.clear()
    bus.publish("t", "b")
    assert seen == ["h2:b"]
    u2()
    assert "t" not in bus._subs


async def test_spec_loader_waiter_cancellation_does_not_cancel_sibling(doc) -> None:
    d = doc("light")
    urn = d["type"]
    gate = asyncio.Event()

    class SlowFetcher:
        def __init__(self) -> None:
            self.calls = 0

        async def fetch_instance(self, u: str):
            self.calls += 1
            await gate.wait()
            return d

        async def fetch_index(self):
            return []

    fetcher = SlowFetcher()
    loader = SpecLoader(fetcher)

    t1 = asyncio.create_task(loader.get(urn))
    t2 = asyncio.create_task(loader.get(urn))
    await asyncio.sleep(0)
    t1.cancel()
    with pytest.raises(asyncio.CancelledError):
        await t1

    gate.set()
    spec = await t2
    assert spec.type == urn
    assert fetcher.calls == 1


async def test_spec_loader_set_patches_invalidates_inflight_store(doc) -> None:
    d = doc("light")
    urn = d["type"]
    started = asyncio.Event()
    proceed = asyncio.Event()

    class GatedFetcher:
        async def fetch_instance(self, u: str):
            started.set()
            await proceed.wait()
            return d

        async def fetch_index(self):
            return []

    loader = SpecLoader(GatedFetcher())
    t = asyncio.create_task(loader.get(urn))
    await started.wait()
    loader.set_patches(object())
    proceed.set()
    spec = await t
    assert spec.type == urn
    # Pre-patch in-flight load must not be cached under the new patch generation
    assert loader.cached(urn) is None


async def test_hub_virtual_index_checks_spec_identity_and_stop_cancels_tasks(doc) -> None:
    class FakeRouter:
        async def get_props(self, keys): return []
        async def set_props(self, vals): return list(vals)
        async def call_action(self, call): return {}

    bus = EventBus()
    hub = Hub(bus, FakeRouter())
    spec1 = parse_spec(doc("light"))
    spec2 = parse_spec({
        "type": doc("light")["type"],
        "services": [
            {
                "iid": 2,
                "type": "urn:miot-spec-v2:service:environment:0000780A:fake:1",
                "properties": [
                    {
                        "iid": 9,
                        "type": "urn:miot-spec-v2:property:temperature:00000020:fake:1",
                        "format": "float",
                        "access": ["read", "notify"],
                    }
                ],
            }
        ],
    })
    assert hub._virtual_target(spec1, 1) is None
    # Force exact same id key slot check even if id collides
    hub._virtual_index[id(spec2)] = (spec1, {1: (99, 99, None)})
    hit = hub._virtual_target(spec2, 1)
    assert hit is not None and hit[:2] == (2, 9)

    fut = asyncio.get_running_loop().create_future()
    hub._spec_tasks["d1"] = fut
    hub.stop()
    assert fut.cancelled()
    assert hub._spec_tasks == {}


def test_thread_safe_cold_loaders_and_clear_caches() -> None:
    store.clear_shipped_cache()
    miio2miot.clear_cache()

    with ThreadPoolExecutor(max_workers=6) as pool:
        shipped_res = list(pool.map(lambda _: store._shipped(), range(6)))
        market_res = list(pool.map(lambda _: catalog.load_market_index(), range(6)))
        miio_res = list(pool.map(lambda _: miio2miot._data(), range(6)))

    assert all(r is shipped_res[0] for r in shipped_res)
    assert all(r is market_res[0] for r in market_res)
    assert all(r is miio_res[0] for r in miio_res)

    names._compile("fan*")
    assert names._compile.cache_info().currsize >= 1
    store.clear_shipped_cache()
    assert store._shipped.cache_info().currsize == 0
    assert catalog.load_market_index.cache_info().currsize == 0
    assert names._compile.cache_info().currsize == 0


def test_fan_converter_speed_range_percentage_bounds() -> None:
    spec = parse_spec({
        "type": "urn:miot-spec-v2:device:fan:0000A005:fake:1",
        "services": [{
            "iid": 2,
            "type": "urn:miot-spec-v2:service:fan:00007808:fake:1",
            "properties": [
                {"iid": 1, "type": "urn:miot-spec-v2:property:on:00000006:fake:1",
                 "format": "bool", "access": ["read", "write"]},
                {"iid": 2, "type": "urn:miot-spec-v2:property:speed-level:00000007:fake:1",
                 "format": "uint8", "access": ["read", "write"], "value-range": [1, 100, 1]},
            ],
        }],
    })
    ent = EntityDesc(
        platform=Platform.FAN,
        key="fan_2",
        name="Fan",
        siid=2,
        props={"on": PropRef(2, 1), "speed": PropRef(2, 2)},
        primary=True,
    )
    conv = FanConverter(ent, spec)
    assert conv.decode({(2, 1): True, (2, 2): 1})["percentage"] == 1
    assert conv.decode({(2, 1): True, (2, 2): 100})["percentage"] == 100
    assert conv.decode({(2, 1): False, (2, 2): 50})["percentage"] == 0
