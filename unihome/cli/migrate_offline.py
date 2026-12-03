"""Offline (stopped Home Assistant) scan, backup, apply and restore on ``.storage`` files."""

from __future__ import annotations

import functools
import json
from collections.abc import Mapping, Sequence
from pathlib import Path
from typing import Any

from ._common import atomic_write_json, read_json_file
from .migrate_backup import (
    MigrationError,
    build_backup_payload,
    load_backup_file,
    save_backup_file,
)
from .migrate_model import (
    ConfigEntrySnapshot,
    DeviceSnapshot,
    EntitySnapshot,
    SUPPORTED_SOURCES,
    TARGET_DOMAIN,
)
from .migrate_plan import (
    assemble_migration_plan,
    assert_plan_entries_current,
    build_apply_result,
    build_dry_run_result,
    build_restore_result,
    build_snapshot_identities,
    classify_matches,
    _collect_affected_snapshots,
    locate_match,
    next_parked_entity_id,
    occupied_conflict,
    restore_order,
    validate_plan_sources,
)


# ---------------------------------------------------------------------------
# Offline Home Assistant .storage Backend
# ---------------------------------------------------------------------------

def _read_storage_doc(storage_dir: Path, name: str) -> dict[str, Any]:
    path = storage_dir / name
    if not path.is_file():
        raise MigrationError(f"Missing HA storage file: {path}")
    doc = read_json_file(path, error_cls=MigrationError, label="JSON")
    if not isinstance(doc, dict) or not isinstance(doc.get("data"), dict):
        raise MigrationError(f"Unexpected HA storage structure in {path}")
    return doc


def _read_storage_optional(storage_dir: Path, name: str) -> dict[str, Any]:
    path = storage_dir / name
    if not path.is_file():
        return {}
    try:
        doc = read_json_file(path, error_cls=MigrationError, label="JSON")
        return doc if isinstance(doc, dict) else {}
    except MigrationError:
        return {}


def _load_offline_snapshots(
    config_dir: str | Path,
    sources: Sequence[str] | None = None,
) -> dict[str, Any]:
    base = Path(config_dir)
    storage_dir = base / ".storage"
    if not storage_dir.is_dir():
        raise MigrationError(f"Not a Home Assistant config directory (missing .storage): {base}")

    active_sources = tuple(sources) if sources else SUPPORTED_SOURCES
    ent_doc = _read_storage_doc(storage_dir, "core.entity_registry")
    dev_doc = _read_storage_doc(storage_dir, "core.device_registry")
    cfg_doc = _read_storage_doc(storage_dir, "core.config_entries")
    area_doc = _read_storage_optional(storage_dir, "core.area_registry")
    label_doc = _read_storage_optional(storage_dir, "core.label_registry")
    floor_doc = _read_storage_optional(storage_dir, "core.floor_registry")

    entries_raw = (cfg_doc.get("data") or {}).get("entries") or []
    entries_by_id: dict[str, ConfigEntrySnapshot] = {}
    source_entries: list[ConfigEntrySnapshot] = []
    target_entries: list[ConfigEntrySnapshot] = []
    for raw in entries_raw:
        if not isinstance(raw, dict):
            continue
        snap = ConfigEntrySnapshot(
            entry_id=str(raw.get("entry_id") or ""),
            domain=str(raw.get("domain") or ""),
            title=str(raw.get("title") or ""),
            disabled_by=raw.get("disabled_by"),
        )
        entries_by_id[snap.entry_id] = snap
        if snap.domain in active_sources:
            source_entries.append(snap)
        elif snap.domain == TARGET_DOMAIN:
            target_entries.append(snap)

    devs_raw = (dev_doc.get("data") or {}).get("devices") or []
    devices_by_id: dict[str, DeviceSnapshot] = {}
    source_devices: list[DeviceSnapshot] = []
    target_devices: list[DeviceSnapshot] = []
    for raw in devs_raw:
        if not isinstance(raw, dict):
            continue
        idents = [
            (str(pair[0]), str(pair[1]))
            for pair in (raw.get("identifiers") or [])
            if isinstance(pair, (list, tuple)) and len(pair) >= 2
        ]
        conns = [
            (str(pair[0]), str(pair[1]))
            for pair in (raw.get("connections") or [])
            if isinstance(pair, (list, tuple)) and len(pair) >= 2
        ]
        cfg_ids = [str(x) for x in (raw.get("config_entries") or [])]
        snap = DeviceSnapshot(
            id=str(raw.get("id") or ""),
            identifiers=idents,
            connections=conns,
            config_entries=cfg_ids,
            area_id=raw.get("area_id"),
            name=raw.get("name"),
            name_by_user=raw.get("name_by_user"),
            model=raw.get("model"),
            manufacturer=raw.get("manufacturer"),
            labels=[str(x) for x in (raw.get("labels") or [])],
            disabled_by=raw.get("disabled_by"),
        )
        devices_by_id[snap.id] = snap
        ident_domains = {dom for dom, _ in idents}
        cfg_domains = {entries_by_id[cid].domain for cid in cfg_ids if cid in entries_by_id}
        all_domains = ident_domains | cfg_domains
        if all_domains & set(active_sources):
            source_devices.append(snap)
        if TARGET_DOMAIN in all_domains:
            target_devices.append(snap)

    ents_raw = (ent_doc.get("data") or {}).get("entities") or []
    source_entities: list[EntitySnapshot] = []
    target_entities: list[EntitySnapshot] = []
    all_entities_by_id: dict[str, EntitySnapshot] = {}
    for raw in ents_raw:
        if not isinstance(raw, dict):
            continue
        snap = EntitySnapshot(
            entity_id=str(raw.get("entity_id") or ""),
            unique_id=str(raw.get("unique_id") or ""),
            platform=str(raw.get("platform") or ""),
            registry_id=str(raw["id"]) if raw.get("id") else None,
            config_entry_id=raw.get("config_entry_id"),
            device_id=raw.get("device_id"),
            name=raw.get("name"),
            original_name=raw.get("original_name"),
            icon=raw.get("icon"),
            original_icon=raw.get("original_icon"),
            area_id=raw.get("area_id"),
            labels=[str(x) for x in (raw.get("labels") or [])],
            aliases=[str(x) for x in (raw.get("aliases") or [])],
            disabled_by=raw.get("disabled_by"),
            hidden_by=raw.get("hidden_by"),
            options=dict(raw.get("options") or {}),
            device_class=raw.get("device_class"),
            original_device_class=raw.get("original_device_class"),
            entity_category=raw.get("entity_category"),
        )
        all_entities_by_id[snap.entity_id] = snap
        if snap.platform in active_sources:
            source_entities.append(snap)
        elif snap.platform == TARGET_DOMAIN:
            target_entities.append(snap)

    areas = {
        str(a.get("id")): str(a.get("name") or "")
        for a in ((area_doc.get("data") or {}).get("areas") or [])
        if isinstance(a, dict) and a.get("id")
    }
    labels = {
        str(lb.get("label_id")): str(lb.get("name") or "")
        for lb in ((label_doc.get("data") or {}).get("labels") or [])
        if isinstance(lb, dict) and lb.get("label_id")
    }
    floors = {
        str(fl.get("floor_id")): str(fl.get("name") or "")
        for fl in ((floor_doc.get("data") or {}).get("floors") or [])
        if isinstance(fl, dict) and fl.get("floor_id")
    }

    return {
        "config_dir": str(base),
        "sources": list(active_sources),
        "ent_doc": ent_doc,
        "dev_doc": dev_doc,
        "cfg_doc": cfg_doc,
        "entries_by_id": entries_by_id,
        "source_entries": source_entries,
        "target_entries": target_entries,
        "devices_by_id": devices_by_id,
        "source_devices": source_devices,
        "target_devices": target_devices,
        "source_entities": source_entities,
        "target_entities": target_entities,
        "all_entities_by_id": all_entities_by_id,
        "areas": areas,
        "labels": labels,
        "floors": floors,
    }


def _plan_from_snapshots(snap: Mapping[str, Any]) -> dict[str, Any]:
    return assemble_migration_plan(
        config_dir=snap["config_dir"],
        sources=snap["sources"],
        source_entries=snap["source_entries"],
        target_entries=snap["target_entries"],
        source_devices=snap["source_devices"],
        target_devices=snap["target_devices"],
        source_entities=snap["source_entities"],
        target_entities=snap["target_entities"],
        areas=snap["areas"],
        labels=snap["labels"],
        floors=snap["floors"],
    )


def _write_offline_registries(
    storage_dir: Path,
    ent_doc: Mapping[str, Any],
    dev_doc: Mapping[str, Any],
    cfg_doc: Mapping[str, Any],
) -> None:
    atomic_write_json(storage_dir / "core.entity_registry", ent_doc)
    atomic_write_json(storage_dir / "core.device_registry", dev_doc)
    atomic_write_json(storage_dir / "core.config_entries", cfg_doc)


def offline_scan(config_dir: str | Path, sources: Sequence[str] | None = None) -> dict[str, Any]:
    return _plan_from_snapshots(_load_offline_snapshots(config_dir, sources))


def offline_create_backup(
    config_dir: str | Path,
    plan: Mapping[str, Any] | None = None,
    *,
    tag: str | None = None,
    sources: Sequence[str] | None = None,
) -> dict[str, Any]:
    snap = _load_offline_snapshots(config_dir, sources)
    if plan is None:
        plan = _plan_from_snapshots(snap)
    ents, devs, cfgs = _collect_affected_snapshots(
        plan, snap["all_entities_by_id"], snap["devices_by_id"], snap["entries_by_id"]
    )
    payload = build_backup_payload(
        sources=plan.get("sources") or snap["sources"],
        entity_snapshots=ents,
        device_snapshots=devs,
        entry_snapshots=cfgs,
        plan=plan,
        tag=tag,
    )
    save_backup_file(config_dir, payload)
    return payload


def _find_offline_entity_row(
    rows: list[dict[str, Any]],
    entity_id: str,
    platform: str | None = None,
    unique_id: str | None = None,
    *,
    registry_id: str | None = None,
) -> dict[str, Any] | None:
    """Strictly locate an entity row by ``(platform, unique_id)`` (and ``registry_id`` when recorded)."""
    if not platform or not unique_id:
        return None
    dom = entity_id.split(".", 1)[0] if "." in str(entity_id) else ""
    for row in rows:
        eid = str(row.get("entity_id") or "")
        if row.get("platform") != platform or row.get("unique_id") != unique_id:
            continue
        if dom and eid.split(".", 1)[0] != dom:
            continue
        if registry_id is not None and row.get("id") != registry_id:
            return None
        return row
    return None


def _get_offline_occupant(rows: list[dict[str, Any]], entity_id: str) -> dict[str, Any] | None:
    for row in rows:
        if row.get("entity_id") == entity_id:
            return row
    return None


def offline_apply_migration(
    config_dir: str | Path,
    plan: Mapping[str, Any] | None = None,
    *,
    backup: bool = True,
    disable_source_entries: bool = False,
    disable_source_entities: bool = True,
    rename_entity_ids: bool = True,
    copy_metadata: bool = True,
    dry_run: bool = False,
    tag: str | None = None,
    sources: Sequence[str] | None = None,
) -> dict[str, Any]:
    snap = _load_offline_snapshots(config_dir, sources)
    if plan is None:
        plan = offline_scan(config_dir, sources)
    else:
        validate_plan_sources(plan, sources)

    storage_dir = Path(config_dir) / ".storage"
    ent_doc = snap["ent_doc"]
    dev_doc = snap["dev_doc"]
    cfg_doc = snap["cfg_doc"]
    ent_rows: list[dict[str, Any]] = ent_doc["data"]["entities"]
    dev_rows: list[dict[str, Any]] = dev_doc["data"]["devices"]
    cfg_rows: list[dict[str, Any]] = cfg_doc["data"]["entries"]

    cfg_by_id = {str(c.get("entry_id") or ""): c for c in cfg_rows if isinstance(c, dict) and c.get("entry_id")}

    def _entry(cid: str) -> tuple[bool, Any]:
        row = cfg_by_id.get(cid)
        return row is not None, (row or {}).get("domain")

    assert_plan_entries_current(plan, _entry)

    _locate = functools.partial(
        locate_match,
        find=lambda eid, platform, uid, reg_id: _find_offline_entity_row(
            ent_rows, eid, platform, uid, registry_id=reg_id
        ),
        occupant=lambda eid: _get_offline_occupant(ent_rows, eid),
        found=lambda row: (str(row["entity_id"]), row.get("disabled_by")),
        occupant_ident=lambda row: (str(row.get("platform") or ""), str(row.get("unique_id") or "")),
    )
    classified, already_migrated, conflicts = classify_matches(
        plan.get("matches") or [],
        sources,
        _locate,
        rename_entity_ids=rename_entity_ids,
        disable_source_entities=disable_source_entities,
    )

    if dry_run:
        return build_dry_run_result(
            plan,
            backup=backup,
            disable_source_entries=disable_source_entries,
            disable_source_entities=disable_source_entities,
            rename_entity_ids=rename_entity_ids,
            copy_metadata=copy_metadata,
            already_migrated=already_migrated,
            conflicts=conflicts,
        )

    src_entry_ids_to_disable = (
        [
            str(e["entry_id"])
            for e in (plan.get("source_entries") or [])
            if e.get("entry_id") and cfg_by_id.get(str(e["entry_id"]), {}).get("disabled_by") is None
        ]
        if disable_source_entries
        else []
    )

    if not classified and not src_entry_ids_to_disable:
        return build_apply_result(plan, already_migrated=already_migrated, conflicts=conflicts)

    backup_id: str | None = None
    if backup:
        bkp = offline_create_backup(config_dir, plan, tag=tag, sources=sources)
        backup_id = bkp["backup_id"]
        load_backup_file(config_dir, backup_id)

    existing_eids = {str(r.get("entity_id") or "") for r in ent_rows}
    handed_over: list[dict[str, str]] = []
    disabled_entities: list[str] = []
    metadata_copied: list[str] = []

    for _m, src_row, tgt_row in classified:
        orig_src_eid = str(src_row["entity_id"])
        orig_tgt_eid = str(tgt_row["entity_id"])

        if copy_metadata:
            if src_row.get("name") is not None:
                tgt_row["name"] = src_row["name"]
            if src_row.get("icon") is not None:
                tgt_row["icon"] = src_row["icon"]
            if src_row.get("area_id") is not None:
                tgt_row["area_id"] = src_row["area_id"]
            tgt_row["aliases"] = sorted(set(tgt_row.get("aliases") or []) | set(src_row.get("aliases") or []))
            tgt_row["labels"] = sorted(set(tgt_row.get("labels") or []) | set(src_row.get("labels") or []))
            src_opts = src_row.get("options") or {}
            if src_opts:
                merged_opts = dict(tgt_row.get("options") or {})
                for opt_dom, opt_val in src_opts.items():
                    if isinstance(opt_val, dict):
                        merged_opts[opt_dom] = dict(opt_val)
                tgt_row["options"] = merged_opts
            metadata_copied.append(orig_tgt_eid)

        if rename_entity_ids and orig_src_eid != orig_tgt_eid:
            parked = next_parked_entity_id(orig_src_eid, existing_eids)
            existing_eids.discard(orig_src_eid)
            existing_eids.add(parked)
            src_row["entity_id"] = parked
            if disable_source_entities:
                src_row["disabled_by"] = "user"
                disabled_entities.append(parked)
            existing_eids.discard(orig_tgt_eid)
            existing_eids.add(orig_src_eid)
            tgt_row["entity_id"] = orig_src_eid
            handed_over.append({"from": orig_tgt_eid, "to": orig_src_eid, "parked_source": parked})
        elif disable_source_entities:
            src_row["disabled_by"] = "user"
            disabled_entities.append(orig_src_eid)

    if copy_metadata and classified:
        dev_map = {str(d.get("id")): d for d in dev_rows if isinstance(d, dict) and d.get("id")}
        for dm in plan.get("device_matches") or []:
            sd = dev_map.get(dm["source_device_id"])
            td = dev_map.get(dm["target_device_id"])
            if sd and td:
                if sd.get("area_id") and not td.get("area_id"):
                    td["area_id"] = sd["area_id"]
                if sd.get("name_by_user") and not td.get("name_by_user"):
                    td["name_by_user"] = sd["name_by_user"]
                td["labels"] = sorted(set(td.get("labels") or []) | set(sd.get("labels") or []))

    disabled_entries: list[str] = []
    if src_entry_ids_to_disable:
        target_set = set(src_entry_ids_to_disable)
        for cfg in cfg_rows:
            if cfg.get("entry_id") in target_set:
                cfg["disabled_by"] = "user"
                disabled_entries.append(str(cfg["entry_id"]))

    _write_offline_registries(storage_dir, ent_doc, dev_doc, cfg_doc)

    return build_apply_result(
        plan,
        already_migrated=already_migrated,
        conflicts=conflicts,
        backup_id=backup_id,
        handed_over=handed_over,
        metadata_copied=metadata_copied,
        disabled_entities=disabled_entities,
        disabled_entries=disabled_entries,
    )


def offline_restore_backup(config_dir: str | Path, backup_id_or_path: str | Path) -> dict[str, Any]:
    payload = load_backup_file(config_dir, backup_id_or_path)
    snap_data = payload["snapshot"]
    ent_snaps = snap_data.get("entity_registry") or []
    dev_snaps = snap_data.get("device_registry") or []
    cfg_snaps = snap_data.get("config_entries") or []

    storage_dir = Path(config_dir) / ".storage"
    ent_doc = _read_storage_doc(storage_dir, "core.entity_registry")
    dev_doc = _read_storage_doc(storage_dir, "core.device_registry")
    cfg_doc = _read_storage_doc(storage_dir, "core.config_entries")

    ent_rows: list[dict[str, Any]] = ent_doc["data"]["entities"]
    dev_rows: list[dict[str, Any]] = dev_doc["data"]["devices"]
    cfg_rows: list[dict[str, Any]] = cfg_doc["data"]["entries"]
    existing_eids = {str(r.get("entity_id") or "") for r in ent_rows}
    snapshot_identities = build_snapshot_identities(ent_snaps)

    def _restore_row_fields(row: dict[str, Any], s: dict[str, Any]) -> None:
        row["name"] = s.get("name")
        row["icon"] = s.get("icon")
        row["area_id"] = s.get("area_id")
        row["labels"] = list(s.get("labels") or [])
        row["aliases"] = list(s.get("aliases") or [])
        row["disabled_by"] = s.get("disabled_by")
        row["hidden_by"] = s.get("hidden_by")
        row["options"] = json.loads(json.dumps(s.get("options") or {}))

    restored_entities: list[str] = []
    conflicts: list[dict[str, Any]] = []

    for s in restore_order(ent_snaps):
        orig_eid = str(s["entity_id"])
        row = _find_offline_entity_row(
            ent_rows,
            orig_eid,
            s.get("platform"),
            s.get("unique_id"),
            registry_id=s.get("registry_id"),
        )
        if row is None:
            continue
        cur_eid = str(row["entity_id"])
        if cur_eid != orig_eid:
            occupant = _get_offline_occupant(ent_rows, orig_eid)
            if occupant is not None and occupant is not row:
                occ_ident = (str(occupant.get("platform") or ""), str(occupant.get("unique_id") or ""))
                if occ_ident not in snapshot_identities:
                    conflicts.append(occupied_conflict(s, orig_eid, occ_ident))
                    continue
                parked = next_parked_entity_id(orig_eid, existing_eids)
                existing_eids.discard(orig_eid)
                existing_eids.add(parked)
                occupant["entity_id"] = parked
                if occupant.get("platform") == TARGET_DOMAIN:
                    occupant["disabled_by"] = "user"
            existing_eids.discard(cur_eid)
            existing_eids.add(orig_eid)
            row["entity_id"] = orig_eid
        _restore_row_fields(row, s)
        restored_entities.append(orig_eid)

    dev_map = {str(d.get("id")): d for d in dev_rows if isinstance(d, dict) and d.get("id")}
    restored_devices: list[str] = []
    for ds in dev_snaps:
        drow = dev_map.get(str(ds.get("id") or ""))
        if drow is None:
            continue
        drow["area_id"] = ds.get("area_id")
        drow["name_by_user"] = ds.get("name_by_user")
        drow["labels"] = list(ds.get("labels") or [])
        restored_devices.append(str(ds["id"]))

    cfg_map = {str(c.get("entry_id")): c for c in cfg_rows if isinstance(c, dict) and c.get("entry_id")}
    restored_entries: list[str] = []
    for cs in cfg_snaps:
        crow = cfg_map.get(str(cs.get("entry_id") or ""))
        if crow is None:
            continue
        crow["disabled_by"] = cs.get("disabled_by")
        restored_entries.append(str(cs["entry_id"]))

    _write_offline_registries(storage_dir, ent_doc, dev_doc, cfg_doc)

    return build_restore_result(
        backup_id=payload["backup_id"],
        conflicts=conflicts,
        restored_entities=restored_entities,
        restored_devices=restored_devices,
        restored_entries=restored_entries,
    )
