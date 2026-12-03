"""perf4: the per-(model, spec shape) plan cache gives exactly the answers of planning every device."""
from __future__ import annotations

import dataclasses

import pytest

from tests.entities import specs
from unihome.core.customizes import Report, apply, build_entities_for_model, load_customizes
from unihome.core.customizes import store as S

SPECS = {
    n: getattr(specs, n)
    for n in ("ac_no_switch", "heater", "fan_levels", "fan_stepless", "airer", "curtain_target_only",
              "humidifier", "speaker", "water_purifier", "camera", "generic")
}


def _models() -> list[str]:
    cz = load_customizes()
    shipped = cz.known_models()
    # a spread over the table plus names that only match glob patterns and names that match nothing
    return [*shipped[::7], "acme.gadget.v1", "no.such.model", "xiaomi.fan.p9"]


def _run(spec, model, **kw):
    rep = Report(model="")
    ents = build_entities_for_model(spec, model, report=rep, **kw)
    return ents, rep


def _uncached(monkeypatch):
    monkeypatch.setattr(apply, "_make_plan", apply._build_plan)


def _same(a, b):
    assert a[0] == b[0]
    assert dataclasses.asdict(a[1]) == dataclasses.asdict(b[1])
    assert repr(a[0]) == repr(b[0])


@pytest.mark.parametrize("name", sorted(SPECS))
def test_cached_answers_equal_uncached_for_shipped_models(name, monkeypatch):
    models = _models()
    want = {}
    with monkeypatch.context() as m:
        _uncached(m)
        for model in models:
            want[model] = _run(SPECS[name](), model)
    for model in models:
        _same(_run(SPECS[name](), model), want[model])       # first call fills the cache
        _same(_run(SPECS[name](), model), want[model])       # second call is answered from it


USER = {
    "acme.gadget.v1": {"sensor_properties": "voltage,level", "switch_properties": "flag",
                       "number_properties": "level, nonexistent_thing", "exclude_miot_properties": "secret_counter"},
    "acme.gadget.v1:voltage": {"unit_of_measurement": "V", "device_class": "voltage", "value_ratio": 0.001},
}


def test_user_customizes_path_is_equivalent(monkeypatch):
    with monkeypatch.context() as m:
        _uncached(m)
        want = _run(specs.generic(), "acme.gadget.v1", user=USER)
    cz = load_customizes().with_user(USER)
    for _ in range(3):
        got = _run(specs.generic(), "acme.gadget.v1", customizes=cz, user=None)
        _same(got, want)


def test_callers_get_their_own_copy():
    spec = specs.generic()
    first = _run(spec, "acme.gadget.v1", user=USER)
    cz = load_customizes().with_user(USER)
    a = _run(spec, "acme.gadget.v1", customizes=cz)
    for ent in a[0]:
        ent.options["poison"] = True
        ent.props.clear()
    a[1].forced["poison"] = "x"
    a[1].unmatched.append("poison")
    plan, rep = apply._make_plan(spec, "acme.gadget.v1", cz)
    plan.core.setdefault("exclude", []).append("p:9:9")
    plan.categories[(9, 9)] = "poison"
    rep.notes.append("poison")
    b = _run(spec, "acme.gadget.v1", customizes=cz)
    _same(b, first)


def test_plan_follows_the_spec_shape_not_its_identity():
    cz = load_customizes().with_user(USER)
    spec = specs.generic()
    before = _run(spec, "acme.gadget.v1", customizes=cz)
    twin = _run(specs.generic(), "acme.gadget.v1", customizes=cz)       # equal copy: same answer
    _same(before, twin)
    assert len(cz._plans) == 1                                          # and one cached plan
    # same object, one property reshaped in place: the cache must not answer for the old shape
    prop = next(p for s in spec.services.values() for p in s.properties.values() if p.name == "flag")
    prop.access = ("read", "notify")                                    # no longer writable: not a switch
    after = _run(spec, "acme.gadget.v1", customizes=cz)
    fresh = apply._build_plan(spec, "acme.gadget.v1", cz)
    assert after[1].forced == fresh[1].forced
    assert after[1].forced != before[1].forced
    assert f"{prop.siid}:{prop.piid}" not in after[1].forced


def test_cache_is_bounded(monkeypatch):
    monkeypatch.setattr(S, "_PLAN_CACHE_MAX", 4)
    cz = load_customizes().with_user(USER)
    spec = specs.generic()
    for i in range(20):
        apply._make_plan(spec, f"acme.gadget.v{i}", cz)
        assert len(cz._plans) <= 4


def test_layered_customizes_is_shared_until_the_user_data_changes():
    S.set_user_customizes(None)
    try:
        assert load_customizes() is load_customizes()                   # nothing layered
        S.set_user_customizes(USER)
        one = load_customizes()
        assert one is load_customizes()                                 # one layered object, caches live on it
        assert load_customizes({}) is S._shipped()
        explicit = load_customizes(USER)
        assert explicit is not one                                      # explicit user data is never shared
        assert explicit.models == one.models and explicit.entities == one.entities
        spec = specs.generic()
        with_user = _run(spec, "acme.gadget.v1")
        S.set_user_customizes({"acme.gadget.v1": {"sensor_properties": "level"}})
        assert load_customizes() is not one
        other = _run(spec, "acme.gadget.v1")
        assert other[1].forced != with_user[1].forced                   # new data, new answer
        S.set_user_customizes(None)
        assert load_customizes() is S._shipped()
        plain = _run(spec, "acme.gadget.v1")
        assert plain[1].forced != with_user[1].forced
    finally:
        S.set_user_customizes(None)
