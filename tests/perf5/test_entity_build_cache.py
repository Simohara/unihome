"""perf5: ``build_entities_for_model`` hands out copies of one build per (spec object, model).

Every answer, cached or not, equals a fresh build, and callers cannot reach each other's objects.
"""
from __future__ import annotations

import dataclasses

import pytest

from tests.core.conftest import load_spec
from unihome.core import entities as core_entities
from unihome.core.customizes import Report, build_entities_for_model, load_customizes
from unihome.core.customizes import store as cstore
from unihome.core.customizes.apply import _DESC_FIELDS, _clone_desc
from unihome.core.entities import EntityDesc, build_entities

SPECS = ["sensor", "plug", "ac", "light", "vacuum", "curtain"]


def _models():
    cz = load_customizes()
    shipped = [m for m in cz.known_models()][:25]
    return ["", "no.such.model", *shipped]


def _fresh(spec, model):
    cz = load_customizes()
    cz._ents.clear()
    return build_entities_for_model(spec, model)


@pytest.mark.parametrize("name", SPECS)
def test_cached_answer_equals_a_fresh_build(name):
    spec = load_spec(name)
    for model in _models():
        first = build_entities_for_model(spec, model)         # fills the cache
        again = build_entities_for_model(spec, model)         # served from it
        if model:
            assert load_customizes().cached_ents((id(spec), model)) is not None
        assert first == again, (name, model)
        ref = _fresh(load_spec(name), model)                   # a new spec object: a real build
        assert again == ref, (name, model)


@pytest.mark.parametrize("name", SPECS)
def test_copies_do_not_share_state(name):
    spec = load_spec(name)
    model = next(m for m in _models() if m)
    ref = _fresh(load_spec(name), model)
    a = build_entities_for_model(spec, model)
    for e in a:                                                # a caller scribbles on its copy
        e.name = "x"
        e.disabled = not e.disabled
        e.options["scribble"] = [1]
        e.props.clear()
        e.actions.clear()
    for e in a:
        for v in e.options.values():
            if isinstance(v, list):
                v.append("more")
    b = build_entities_for_model(spec, model)
    assert b == ref
    assert all(x is not y for x, y in zip(a, b, strict=False))
    for x, y in zip(b, build_entities_for_model(spec, model), strict=True):
        assert x is not y and x.options is not y.options and x.props is not y.props


def test_hide_non_standard_off_does_not_leak_into_the_cache():
    spec = load_spec("light")
    model = "no.such.model"
    keep = build_entities(spec, model)
    off = build_entities(spec, model, hide_non_standard=False)
    assert all(not e.disabled for e in off)
    assert build_entities(spec, model) == keep


def test_a_different_spec_object_is_not_served_from_the_cache():
    a, b = load_spec("light"), load_spec("light")
    model = next(m for m in _models() if m)
    build_entities_for_model(a, model)
    svc = next(iter(b.services.values()))
    prop = next(iter(svc.properties.values()))
    prop.description = "changed"                              # same shape, different content
    ents_b = build_entities_for_model(b, model)
    assert ents_b == _fresh(b, model)


def test_a_report_always_builds(monkeypatch):
    spec = load_spec("light")
    model = next(m for m in _models() if m)
    build_entities_for_model(spec, model)
    rep = Report(model="")
    build_entities_for_model(spec, model, report=rep)
    assert rep.model == model


def test_clone_covers_every_field():
    d = EntityDesc(platform=core_entities.Platform.SENSOR, key="k", name="n", siid=2,
                   options={"a": [1, {"b": 2}]}, primary=True, disabled=True, unit="u", device_class="c")
    c = _clone_desc(d)
    assert c == d and c is not d and c.options is not d.options and c.options["a"] is not d.options["a"]
    assert {f.name for f in dataclasses.fields(EntityDesc)} == set(_DESC_FIELDS)


def test_cache_is_bounded(monkeypatch):
    monkeypatch.setattr(cstore, "_PLAN_CACHE_MAX", 3)
    cz = cstore.Customizes()
    for i in range(10):
        cz.store_ents(i, i)
        assert len(cz._ents) <= 3
