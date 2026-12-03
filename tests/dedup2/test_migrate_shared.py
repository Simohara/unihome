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


def test_snapshot_buckets_sort_entries_devices_and_entities():
    from unihome.cli.migrate_cmd import (
        ConfigEntrySnapshot,
        DeviceSnapshot,
        EntitySnapshot,
        SnapshotBuckets,
    )

    b = SnapshotBuckets(frozenset({"xiaomi_home"}))
    for eid, dom in (("e_src", "xiaomi_home"), ("e_uh", "unihome"), ("e_other", "zha")):
        b.add_entry(ConfigEntrySnapshot(entry_id=eid, domain=dom))
    devs = {
        # side from identifiers
        "d_src": DeviceSnapshot(id="d_src", identifiers=[("xiaomi_home", "1")]),
        # side from the config entry only
        "d_uh": DeviceSnapshot(id="d_uh", config_entries=["e_uh"]),
        # both sides at once
        "d_both": DeviceSnapshot(id="d_both", identifiers=[("unihome", "2")], config_entries=["e_src"]),
        "d_none": DeviceSnapshot(id="d_none", identifiers=[("zha", "3")], config_entries=["gone"]),
    }
    for d in devs.values():
        b.add_device(d)
    for eid, plat in (("sensor.a", "xiaomi_home"), ("sensor.b", "unihome"), ("sensor.c", "zha")):
        b.add_entity(EntitySnapshot(entity_id=eid, unique_id=eid, platform=plat))
    out = b.as_dict()
    assert [e.entry_id for e in out["source_entries"]] == ["e_src"]
    assert [e.entry_id for e in out["target_entries"]] == ["e_uh"]
    assert set(out["entries_by_id"]) == {"e_src", "e_uh", "e_other"}
    assert [d.id for d in out["source_devices"]] == ["d_src", "d_both"]
    assert [d.id for d in out["target_devices"]] == ["d_uh", "d_both"]
    assert set(out["devices_by_id"]) == set(devs)
    assert [e.entity_id for e in out["source_entities"]] == ["sensor.a"]
    assert [e.entity_id for e in out["target_entities"]] == ["sensor.b"]
    assert set(out["all_entities_by_id"]) == {"sensor.a", "sensor.b", "sensor.c"}


@pytest.mark.parametrize(
    ("kind", "iid", "same", "claimed", "want"),
    [
        ("action", "aiid", True, False, (100.0, "exact_siid_aiid")),
        ("action", "aiid", False, False, (60.0, "exact_siid_aiid")),
        ("action", "aiid", True, True, (94.0, "claimed_action")),
        ("action", "aiid", False, True, (56.0, "claimed_action")),
        ("event", "eiid", True, False, (100.0, "exact_siid_eiid")),
        ("event", "eiid", False, False, (60.0, "exact_siid_eiid")),
        ("event", "eiid", True, True, (94.0, "claimed_event")),
        ("event", "eiid", False, True, (56.0, "claimed_event")),
    ],
)
def test_score_entity_pair_action_and_event(kind, iid, same, claimed, want):
    from unihome.cli.migrate_cmd import EntitySnapshot, _score_entity_pair

    src = EntitySnapshot(entity_id="event.a", unique_id="u", platform="xiaomi_home")
    tgt = EntitySnapshot(
        entity_id="event.b" if same else "sensor.b", unique_id="t", platform="unihome",
        claimed_actions=[(2, 3)] if claimed else [], claimed_events=[(2, 3)] if claimed else [],
    )
    sp = {"kind": kind, "siid": 2, iid: 3}
    tp = {"kind": "prop" if claimed else kind, "siid": 2, iid: 3, "piid": None}
    assert _score_entity_pair(src, sp, tgt, tp) == want


def test_offline_row_index_and_name_map():
    from unihome.cli.migrate_cmd import _name_map, _rows_by

    rows = [{"id": 1, "x": "a"}, {"id": ""}, "junk", {"id": "b"}, {"x": 2}]
    assert _rows_by(rows, "id") == {"1": rows[0], "b": rows[3]}
    doc = {"data": {"labels": [{"label_id": "l1", "name": "Kitchen"}, {"label_id": "l2"},
                               {"name": "no id"}, None]}}
    assert _name_map(doc, "labels", "label_id") == {"l1": "Kitchen", "l2": ""}
    assert _name_map({}, "areas", "id") == {} and _name_map({"data": None}, "areas", "id") == {}
