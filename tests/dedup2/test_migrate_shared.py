"""Shared apply/restore helpers used by both the live (HA) and offline (CLI) migration."""

from __future__ import annotations

import pytest

from unihome.cli.migrate_cmd import (
    MigrationStalePlanError,
    assert_plan_entries_current,
    build_apply_result,
    build_restore_result,
    classify_matches,
    occupied_conflict,
    restore_order,
)


def _match(src="sensor.a", tgt="sensor.uh_a"):
    return {
        "source_entity_id": src,
        "target_entity_id": tgt,
        "source_platform": "xiaomi_home",
        "source_unique_id": "u1",
        "target_unique_id": "t1",
    }


def test_assert_plan_entries_current_ok_missing_and_domain_change():
    plan = {
        "source_entries": [{"entry_id": "e1", "domain": "xiaomi_home"}, {"entry_id": ""}],
        "target_entries": [{"entry_id": "e2"}],
    }
    seen = []

    def lookup(cid):
        seen.append(cid)
        return True, {"e1": "xiaomi_home", "e2": "anything"}[cid]

    assert_plan_entries_current(plan, lookup)
    assert seen == ["e1", "e2"]  # blank ids are skipped; no domain means any domain
    with pytest.raises(MigrationStalePlanError, match="e1"):
        assert_plan_entries_current(plan, lambda cid: (cid != "e1", "xiaomi_home"))
    with pytest.raises(MigrationStalePlanError, match="e1"):
        assert_plan_entries_current(plan, lambda cid: (True, "other"))
    assert_plan_entries_current({}, lambda cid: pytest.fail("no entries"))


def test_classify_matches_splits_apply_already_and_conflicts():
    m_apply = _match("sensor.a", "sensor.uh_a")
    m_done = _match("sensor.b", "sensor.uh_b")
    m_conf = _match("sensor.c", "sensor.uh_c")
    rows = {
        "sensor.a": ("SRC_A", "TGT_A", ("sensor.a", None), ("sensor.uh_a", None), None),
        # target already took the source id and the source is parked
        "sensor.b": ("SRC_B", "TGT_B", ("sensor.b_old", "user"), ("sensor.b", None), None),
        "sensor.c": (
            "SRC_C", "TGT_C", ("sensor.c", None), ("sensor.uh_c", None), ("other", "x"),
        ),
    }
    classified, already, conflicts = classify_matches(
        [m_apply, m_done, m_conf],
        None,
        lambda m: rows[m["source_entity_id"]],
        rename_entity_ids=True,
        disable_source_entities=True,
    )
    assert classified == [(m_apply, "SRC_A", "TGT_A")]
    assert already == ["sensor.b"]
    assert [c["reason"] for c in conflicts] == ["occupied_by_third_party"]
    assert conflicts[0]["occupant_platform"] == "other"


def test_classify_matches_validates_and_skips_missing_rows():
    bad = dict(_match(), source_unique_id="")
    with pytest.raises(MigrationStalePlanError):
        classify_matches([bad], None, lambda m: pytest.fail("not reached"),
                         rename_entity_ids=True, disable_source_entities=True)
    # "apply" with a row object missing is not queued
    classified, already, conflicts = classify_matches(
        [_match()], None,
        lambda m: (None, "T", ("sensor.a", None), ("sensor.uh_a", None), None),
        rename_entity_ids=True, disable_source_entities=True,
    )
    assert (classified, already, conflicts) == ([], [], [])


def test_build_apply_result_empty_and_mutated():
    plan = {"cross_domain": [{"x": 1}], "warnings": ["w"]}
    empty = build_apply_result(plan, already_migrated=["sensor.a"], conflicts=[])
    assert empty == {
        "applied": False,
        "dry_run": False,
        "already_migrated": True,
        "already_migrated_count": 1,
        "already_migrated_entities": ["sensor.a"],
        "conflicts": [],
        "backup_id": None,
        "handed_over": [],
        "metadata_copied": [],
        "disabled_entities": [],
        "disabled_entries": [],
        "skipped_cross_domain": [{"x": 1}],
        "warnings": ["w"],
    }
    assert build_apply_result(
        plan, already_migrated=["a"], conflicts=[{"c": 1}]
    )["already_migrated"] is False
    done = build_apply_result(
        {}, already_migrated=["a"], conflicts=[], backup_id="b1", disabled_entries=["e1"]
    )
    assert done["applied"] is True and done["already_migrated"] is False
    assert done["backup_id"] == "b1" and done["disabled_entries"] == ["e1"]
    assert done["skipped_cross_domain"] == [] and done["warnings"] == []


def test_restore_helpers():
    snaps = [
        {"platform": "xiaomi_home", "entity_id": "a"},
        {"platform": "unihome", "entity_id": "b"},
        {"platform": "xiaomi_miot", "entity_id": "c"},
    ]
    assert [s["entity_id"] for s in restore_order(snaps)] == ["b", "a", "c"]
    assert occupied_conflict({"platform": "p", "unique_id": "u"}, "sensor.x", ("o", "ou")) == {
        "reason": "occupied_by_third_party",
        "entity_id": "sensor.x",
        "expected_platform": "p",
        "expected_unique_id": "u",
        "occupant_platform": "o",
        "occupant_unique_id": "ou",
    }
    ok = build_restore_result(
        backup_id="b", conflicts=[], restored_entities=["a"], restored_devices=[],
        restored_entries=[],
    )
    assert ok["restored"] is True and ok["partial"] is False
    part = build_restore_result(
        backup_id="b", conflicts=[{"x": 1}], restored_entities=["a"], restored_devices=["d"],
        restored_entries=["e"],
    )
    assert part["restored"] is False and part["partial"] is True
    assert part["restored_config_entries"] == ["e"] and part["restored_devices"] == ["d"]


def test_locate_match_uses_accessors_and_maps_missing_to_none():
    from unihome.cli.migrate_cmd import TARGET_DOMAIN, locate_match

    m = dict(_match(), source_registry_id="r1", target_registry_id="r2")
    calls = []
    rows = {"sensor.a": {"id": "S"}, "sensor.uh_a": None}

    def find(eid, platform, uid, reg_id):
        calls.append((eid, platform, uid, reg_id))
        return rows[eid]

    out = locate_match(
        m,
        find=find,
        occupant=lambda eid: {"occ": eid},
        found=lambda row: (row["id"], None),
        occupant_ident=lambda row: ("p", row["occ"]),
    )
    assert calls == [
        ("sensor.a", "xiaomi_home", "u1", "r1"),
        ("sensor.uh_a", TARGET_DOMAIN, "t1", "r2"),
    ]
    assert out == ({"id": "S"}, None, ("S", None), None, ("p", "sensor.a"))
    none_occ = locate_match(
        m, find=lambda *a: None, occupant=lambda eid: None,
        found=lambda r: pytest.fail("no row"), occupant_ident=lambda r: pytest.fail("no row"),
    )
    assert none_occ == (None, None, None, None, None)
