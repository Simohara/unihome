"""Guards for the minimum Home Assistant version (hacs.json, README) and APIs newer than it.

HA is not installed in the test environment, so API availability is checked in two ways: a static
table of names that were introduced after the floor (they must stay behind an ImportError/getattr
guard) and behavioural tests that run the affected code against a fake of the older HA API.
"""
from __future__ import annotations

import ast
import json
import re
import sys
from enum import IntFlag
from pathlib import Path
from types import SimpleNamespace
from typing import Any

import pytest

_STUBS = str(Path(__file__).resolve().parents[1] / "ha" / "stubs")
if _STUBS not in sys.path:
    sys.path.insert(0, _STUBS)

ROOT = Path(__file__).resolve().parents[2]
COMPONENT = ROOT / "custom_components" / "unihome"


def _ver(text: str) -> tuple[int, ...]:
    return tuple(int(p) for p in text.split("."))


# The one place the floor is written in the tests. Raising it means changing hacs.json and README too.
FLOOR = "2024.7.0"

# Names that need a newer HA than FLOOR (name: (module, first release)).
# Importing or reading one of these must be guarded so that FLOOR keeps working.
NEWER_THAN_FLOOR: dict[str, tuple[str, str]] = {
    "AlarmControlPanelState": ("homeassistant.components.alarm_control_panel", "2024.11"),
    "VacuumActivity": ("homeassistant.components.vacuum", "2025.1"),
    "StatisticMeanType": ("homeassistant.components.recorder.statistics", "2025.4"),
}
# Attributes of enums/classes introduced after FLOOR (attribute: first release).
NEWER_ATTRIBUTES: dict[str, str] = {
    "TURN_ON": "2024.8 (FanEntityFeature)",
    "TURN_OFF": "2024.8 (FanEntityFeature)",
}


def test_floor_is_the_same_in_hacs_json_and_both_readme_languages() -> None:
    hacs = json.loads((ROOT / "hacs.json").read_text(encoding="utf-8"))
    assert hacs["homeassistant"] == FLOOR
    readme = (ROOT / "README.md").read_text(encoding="utf-8")
    found = re.findall(r"Home Assistant (\d{4}\.\d+\.\d+)", readme)
    assert len(found) >= 2, "README should state the floor in the Chinese and the English section"
    assert set(found) == {FLOOR}


def _parents(tree: ast.AST) -> dict[ast.AST, ast.AST]:
    return {child: node for node in ast.walk(tree) for child in ast.iter_child_nodes(node)}


def _inside_try(node: ast.AST, parents: dict[ast.AST, ast.AST]) -> bool:
    cur: ast.AST | None = node
    while cur is not None:
        parent = parents.get(cur)
        if isinstance(parent, ast.Try) and cur in parent.body:
            return True
        cur = parent
    return False


def test_imports_newer_than_the_floor_are_guarded() -> None:
    offenders: list[str] = []
    for path in sorted(COMPONENT.glob("*.py")):
        tree = ast.parse(path.read_text(encoding="utf-8"))
        parents = _parents(tree)
        for node in ast.walk(tree):
            if isinstance(node, ast.ImportFrom) and node.module and node.module.startswith("homeassistant"):
                for alias in node.names:
                    if alias.name in NEWER_THAN_FLOOR and not _inside_try(node, parents):
                        offenders.append(f"{path.name}:{node.lineno} imports {alias.name} unguarded")
            if isinstance(node, ast.Attribute) and node.attr in NEWER_THAN_FLOOR and not _inside_try(node, parents):
                if not _is_getattr_arg(node, parents):
                    offenders.append(f"{path.name}:{node.lineno} reads .{node.attr} unguarded")
    assert not offenders, offenders


def _is_getattr_arg(node: ast.AST, parents: dict[ast.AST, ast.AST]) -> bool:
    parent = parents.get(node)
    return isinstance(parent, ast.Call) and getattr(parent.func, "id", "") == "getattr"


def test_post_floor_enum_members_are_never_read_directly() -> None:
    """`FanEntityFeature.TURN_ON` style reads break on the floor; getattr() with a default does not."""
    offenders: list[str] = []
    for path in sorted(COMPONENT.glob("*.py")):
        tree = ast.parse(path.read_text(encoding="utf-8"))
        for node in ast.walk(tree):
            if (
                isinstance(node, ast.Attribute)
                and node.attr in NEWER_ATTRIBUTES
                and isinstance(node.value, ast.Name)
                and node.value.id == "FanEntityFeature"
            ):
                offenders.append(f"{path.name}:{node.lineno} FanEntityFeature.{node.attr}")
    assert not offenders, offenders


def test_manifest_and_hacs_do_not_contradict_the_floor() -> None:
    manifest = json.loads((COMPONENT / "manifest.json").read_text(encoding="utf-8"))
    assert "homeassistant" not in manifest        # the floor lives in hacs.json only
    assert _ver(FLOOR) >= _ver("2024.7.0")        # StaticPathConfig (panel.py) needs at least 2024.7


class _OldFanFeature(IntFlag):
    """FanEntityFeature as of HA 2024.7: no TURN_ON / TURN_OFF members."""

    SET_SPEED = 1
    OSCILLATE = 2
    DIRECTION = 4
    PRESET_MODE = 8


def _make_fan(monkeypatch: pytest.MonkeyPatch, feature_cls: Any) -> Any:
    from custom_components.unihome import fan as fan_mod

    monkeypatch.setattr(fan_mod, "FanEntityFeature", feature_cls)
    monkeypatch.setattr(fan_mod.UniHomeEntity, "__init__", lambda self, *a, **k: None)
    monkeypatch.setattr(fan_mod.UniHomeFan, "has", lambda self, role: role == "speed")
    monkeypatch.setattr(fan_mod.UniHomeFan, "vlist", lambda self, role: [])
    monkeypatch.setattr(fan_mod.UniHomeFan, "desc_opts", {"speed_range": [1, 3]})
    ent = fan_mod.UniHomeFan.__new__(fan_mod.UniHomeFan)
    fan_mod.UniHomeFan.__init__(ent, None, None, None)
    return ent


def test_fan_builds_on_ha_without_turn_on_off_flags(monkeypatch: pytest.MonkeyPatch) -> None:
    fan = _make_fan(monkeypatch, _OldFanFeature)
    assert fan._attr_supported_features == _OldFanFeature.SET_SPEED
    assert fan._attr_speed_count == 3


def test_fan_declares_turn_on_off_where_ha_has_the_flags(monkeypatch: pytest.MonkeyPatch) -> None:
    from homeassistant.components.fan import FanEntityFeature

    fan = _make_fan(monkeypatch, FanEntityFeature)
    f = fan._attr_supported_features
    assert FanEntityFeature.TURN_ON in f and FanEntityFeature.TURN_OFF in f and FanEntityFeature.SET_SPEED in f


ITEM = {
    "mean_type": 0, "name": "n", "source": "sgcc", "statistic_id": "sgcc:x", "unit_class": "energy",
    "unit_of_measurement": "kWh",
    "stats": [{"start": "2026-11-01T00:00:00+08:00", "state": 1, "sum": 2}],
}


class _Meta2411(dict):
    """StatisticMetaData of HA 2025.11+: mean_type and unit_class are declared."""

    __annotations__ = {"has_mean": bool, "mean_type": Any, "has_sum": bool, "name": str, "source": str,
                       "statistic_id": str, "unit_class": Any, "unit_of_measurement": str}


class _Meta2025_4(dict):
    __annotations__ = {"has_mean": bool, "mean_type": Any, "has_sum": bool, "name": str, "source": str,
                       "statistic_id": str, "unit_of_measurement": str}


class _Meta2407(dict):
    __annotations__ = {"has_mean": bool, "has_sum": bool, "name": str, "source": str,
                       "statistic_id": str, "unit_of_measurement": str}


@pytest.mark.parametrize(
    ("meta_cls", "has_mean_type", "expected_extra"),
    [
        (_Meta2407, False, {"has_mean": False}),
        (_Meta2025_4, True, {"mean_type": ("MT", 0), "has_mean": False}),
        (_Meta2411, True, {"mean_type": ("MT", 0), "has_mean": False, "unit_class": "energy"}),
    ],
)
def test_statistics_metadata_only_uses_fields_the_running_ha_declares(
    meta_cls: type, has_mean_type: bool, expected_extra: dict[str, Any]
) -> None:
    from custom_components.unihome.sgcc_hub import _stat_meta_kwargs

    stats_mod = SimpleNamespace(StatisticMeanType=lambda v: ("MT", v)) if has_mean_type else SimpleNamespace()
    kw = _stat_meta_kwargs(stats_mod, SimpleNamespace(StatisticMetaData=meta_cls), ITEM)
    base = {"has_sum": True, "name": "n", "source": "sgcc", "statistic_id": "sgcc:x",
            "unit_of_measurement": "kWh"}
    assert kw == {**base, **expected_extra}
    # the result must be accepted by the metadata type of that release
    assert set(kw) <= set(meta_cls.__annotations__)


def test_statistics_metadata_without_mean_type_enum_does_not_raise_on_floor(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    """End to end through _publish_statistics with recorder modules shaped like HA 2024.7."""
    from custom_components.unihome.sgcc_hub import SgccHub

    pushed: list[Any] = []
    recorder = SimpleNamespace(statistics=SimpleNamespace(
        async_add_external_statistics=lambda hass, meta, rows: pushed.append((meta, rows))))
    models = SimpleNamespace(statistics=SimpleNamespace(StatisticMetaData=_Meta2407,
                                                       StatisticData=lambda **kw: dict(kw)))
    monkeypatch.setitem(sys.modules, "homeassistant.components.recorder", recorder)
    monkeypatch.setitem(sys.modules, "homeassistant.components.recorder.models", models)
    hub = SgccHub(SimpleNamespace(config=None), SimpleNamespace(option=lambda k: {}), data_dir=tmp_path)
    assert hub._publish_statistics([ITEM]) == 1
    meta, rows = pushed[0]
    assert "mean_type" not in meta and "unit_class" not in meta and meta["has_mean"] is False
    assert rows[0]["sum"] == 2.0
