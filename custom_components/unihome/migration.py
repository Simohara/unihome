"""UniHome Seamless Migration & Rollback Assistant ("切换助理") for Home Assistant.

Provides live Home Assistant discovery, planning, SHA-256 verified backup,
atomic entity/device handover, and lossless one-click rollback across supported
Xiaomi / Aqara integrations.
"""
from __future__ import annotations

import inspect
import json
import logging
from collections.abc import Mapping, Sequence
from pathlib import Path
from typing import Any

from ._bootstrap import ensure_core_importable

ensure_core_importable()

from unihome.cli.migrate_cmd import (  # noqa: E402
    SUPPORTED_SOURCES,
    TARGET_DOMAIN,
    ConfigEntrySnapshot,
    DeviceSnapshot,
    EntitySnapshot,
    MigrationError,
    MigrationIntegrityError,
    _collect_affected_snapshots,
    assemble_migration_plan,
    build_backup_payload,
    delete_backup_file,
    export_backup_file,
    import_backup_file,
    list_backup_files,
    load_backup_file,
    next_parked_entity_id,
    save_backup_file,
)

_LOG = logging.getLogger(__name__)

__all__ = [
    "SUPPORTED_SOURCES",
    "MigrationError",
    "MigrationIntegrityError",
    "async_apply_migration",
    "async_create_backup",
    "async_restore_backup",
    "async_scan_migration",
    "delete_backup",
    "export_backup",
    "import_backup",
    "list_backups",
]


def _config_dir_of(hass_or_dir: Any) -> Path:
    if isinstance(hass_or_dir, (str, Path)):
        return Path(hass_or_dir)
    cfg = getattr(hass_or_dir, "config", None)
    if cfg is not None:
        if hasattr(cfg, "path"):
            return Path(cfg.path())
        if hasattr(cfg, "config_dir"):
            return Path(cfg.config_dir)
    raise MigrationError("Unable to determine Home Assistant config directory")


def _enum_str(val: Any) -> str | None:
    if val is None:
        return None
    if hasattr(val, "value"):
        return str(val.value)
    return str(val)


def _registry_disabler_user() -> Any:
    try:
        from homeassistant.helpers.entity_registry import RegistryEntryDisabler

        return RegistryEntryDisabler.USER
    except Exception:
        return "user"


def _config_disabler_user() -> Any:
    try:
        from homeassistant.config_entries import ConfigEntryDisabler

        return ConfigEntryDisabler.USER
    except Exception:
        return "user"


def _optional_registry_map(hass: Any, module_name: str, attr_plural: str, id_attr: str) -> dict[str, str]:
    """Read optional HA registry (label/floor) without failing when unavailable."""
    try:
        mod = __import__(f"homeassistant.helpers.{module_name}", fromlist=["async_get"])
        reg = mod.async_get(hass)
        container = getattr(reg, attr_plural, None)
        if isinstance(container, Mapping):
            return {
                str(getattr(item, id_attr, k)): str(getattr(item, "name", "") or "")
                for k, item in container.items()
            }
    except Exception:
        pass
    return {}


def _runtime_hints(hass: Any) -> tuple[dict[str, Any], dict[str, Any]]:
    """Collect optional live UniHomeRuntime device & EntityDesc metadata."""
    dev_by_did: dict[str, Any] = {}
    ent_by_uid: dict[str, Any] = {}
    entries = hass.config_entries.async_entries(TARGET_DOMAIN) if getattr(hass, "config_entries", None) else []
    for entry in entries:
        rt = getattr(entry, "runtime_data", None)
        if rt is not None and getattr(rt, "hub", None) is not None:
            try:
                for info in rt.hub.devices():
                    dev_by_did[str(info.did)] = info
            except Exception:
                pass
        ents_map = getattr(getattr(hass, "config_entries", None), "entities", None)
        if isinstance(ents_map, Mapping):
            for ent in ents_map.get(entry.entry_id, []):
                uid = getattr(ent, "unique_id", None)
                if uid:
                    ent_by_uid[str(uid)] = ent
    return dev_by_did, ent_by_uid


def _snapshot_hass_state(
    hass: Any,
    sources: Sequence[str] | None = None,
) -> dict[str, Any]:
    from homeassistant.helpers import area_registry as ar
    from homeassistant.helpers import device_registry as dr
    from homeassistant.helpers import entity_registry as er

    active_sources = tuple(sources) if sources else SUPPORTED_SOURCES
    active_set = set(active_sources)
    config_dir = _config_dir_of(hass)

    ent_reg = er.async_get(hass)
    dev_reg = dr.async_get(hass)
    area_reg = ar.async_get(hass)

    entries_by_id: dict[str, ConfigEntrySnapshot] = {}
    source_entries: list[ConfigEntrySnapshot] = []
    target_entries: list[ConfigEntrySnapshot] = []
    if getattr(hass, "config_entries", None) is not None:
        for entry in hass.config_entries.async_entries():
            snap = ConfigEntrySnapshot(
                entry_id=str(entry.entry_id),
                domain=str(entry.domain),
                title=str(getattr(entry, "title", "") or ""),
                disabled_by=_enum_str(getattr(entry, "disabled_by", None)),
            )
            entries_by_id[snap.entry_id] = snap
            if snap.domain in active_set:
                source_entries.append(snap)
            elif snap.domain == TARGET_DOMAIN:
                target_entries.append(snap)

    rt_devs, rt_ents = _runtime_hints(hass)

    devices_by_id: dict[str, DeviceSnapshot] = {}
    source_devices: list[DeviceSnapshot] = []
    target_devices: list[DeviceSnapshot] = []

    for dev in dev_reg.devices.values():
        idents = [(str(p[0]), str(p[1])) for p in (getattr(dev, "identifiers", None) or ()) if len(p) >= 2]
        conns = [(str(p[0]), str(p[1])) for p in (getattr(dev, "connections", None) or ()) if len(p) >= 2]
        cfg_ids = [str(x) for x in (getattr(dev, "config_entries", None) or ())]
        extra_dids: list[str] = []
        extra_macs: list[str] = []
        for dom, val in idents:
            if dom == TARGET_DOMAIN and val in rt_devs:
                info = rt_devs[val]
                extra_dids.append(str(info.did))
                if getattr(info, "mac", None):
                    extra_macs.append(str(info.mac))
                ble_mac = (getattr(info, "extra", None) or {}).get("ble_mac")
                if ble_mac:
                    extra_macs.append(str(ble_mac))
        snap = DeviceSnapshot(
            id=str(dev.id),
            identifiers=idents,
            connections=conns,
            config_entries=cfg_ids,
            area_id=getattr(dev, "area_id", None),
            name=getattr(dev, "name", None),
            name_by_user=getattr(dev, "name_by_user", None),
            model=getattr(dev, "model", None),
            manufacturer=getattr(dev, "manufacturer", None),
            labels=sorted(str(x) for x in (getattr(dev, "labels", None) or ())),
            disabled_by=_enum_str(getattr(dev, "disabled_by", None)),
            extra_dids=extra_dids,
            extra_macs=extra_macs,
        )
        devices_by_id[snap.id] = snap
        ident_doms = {dom for dom, _ in idents}
        cfg_doms = {entries_by_id[cid].domain for cid in cfg_ids if cid in entries_by_id}
        all_doms = ident_doms | cfg_doms
        if all_doms & active_set:
            source_devices.append(snap)
        if TARGET_DOMAIN in all_doms:
            target_devices.append(snap)

    all_entities_by_id: dict[str, EntitySnapshot] = {}
    source_entities: list[EntitySnapshot] = []
    target_entities: list[EntitySnapshot] = []

    for ent in ent_reg.entities.values():
        claimed_props: list[tuple[int, int]] = []
        claimed_actions: list[tuple[int, int]] = []
        claimed_events: list[tuple[int, int]] = []
        siid: int | None = None
        orig_dc = getattr(ent, "original_device_class", None)
        dc = getattr(ent, "device_class", None)
        if ent.platform == TARGET_DOMAIN and ent.unique_id in rt_ents:
            live = rt_ents[ent.unique_id]
            desc = getattr(live, "desc", None)
            if desc is not None:
                siid = getattr(desc, "siid", None)
                orig_dc = orig_dc or getattr(desc, "device_class", None)
                for ref in (getattr(desc, "props", None) or {}).values():
                    claimed_props.append((int(ref.siid), int(ref.piid)))
                for ref in (getattr(desc, "actions", None) or {}).values():
                    claimed_actions.append((int(ref.siid), int(ref.aiid)))
                for ref in (getattr(desc, "events", None) or {}).values():
                    claimed_events.append((int(ref.siid), int(ref.eiid)))

        snap = EntitySnapshot(
            entity_id=str(ent.entity_id),
            unique_id=str(ent.unique_id),
            platform=str(ent.platform),
            config_entry_id=getattr(ent, "config_entry_id", None),
            device_id=getattr(ent, "device_id", None),
            name=getattr(ent, "name", None),
            original_name=getattr(ent, "original_name", None),
            icon=getattr(ent, "icon", None),
            original_icon=getattr(ent, "original_icon", None),
            area_id=getattr(ent, "area_id", None),
            labels=sorted(str(x) for x in (getattr(ent, "labels", None) or ())),
            aliases=sorted(str(x) for x in (getattr(ent, "aliases", None) or ())),
            disabled_by=_enum_str(getattr(ent, "disabled_by", None)),
            hidden_by=_enum_str(getattr(ent, "hidden_by", None)),
            options=json.loads(json.dumps(getattr(ent, "options", None) or {})),
            device_class=dc,
            original_device_class=orig_dc,
            entity_category=_enum_str(getattr(ent, "entity_category", None)),
            claimed_props=claimed_props,
            claimed_actions=claimed_actions,
            claimed_events=claimed_events,
            siid=siid,
        )
        all_entities_by_id[snap.entity_id] = snap
        if snap.platform in active_set:
            source_entities.append(snap)
        elif snap.platform == TARGET_DOMAIN:
            target_entities.append(snap)

    areas = {
        str(a.id): str(a.name)
        for a in (getattr(area_reg, "areas", None) or {}).values()
    }
    labels = _optional_registry_map(hass, "label_registry", "labels", "label_id")
    floors = _optional_registry_map(hass, "floor_registry", "floors", "floor_id")

    return {
        "config_dir": config_dir,
        "sources": active_sources,
        "entries_by_id": entries_by_id,
        "source_entries": source_entries,
        "target_entries": target_entries,
        "devices_by_id": devices_by_id,
        "source_devices": source_devices,
        "target_devices": target_devices,
        "all_entities_by_id": all_entities_by_id,
        "source_entities": source_entities,
        "target_entities": target_entities,
        "areas": areas,
        "labels": labels,
        "floors": floors,
    }


async def async_scan_migration(
    hass: Any,
    sources: Sequence[str] | None = None,
) -> dict[str, Any]:
    """Scan HA registries and YAML/dashboard configs to build a migration plan."""
    snap = _snapshot_hass_state(hass, sources)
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


async def async_create_backup(
    hass: Any,
    plan: Mapping[str, Any],
    tag: str | None = None,
) -> dict[str, Any]:
    """Create and persist a SHA-256 verified snapshot of affected HA state."""
    sources = tuple(plan.get("sources") or SUPPORTED_SOURCES)
    snap = _snapshot_hass_state(hass, sources)
    ents, devs, cfgs = _collect_affected_snapshots(
        plan,
        snap["all_entities_by_id"],
        snap["devices_by_id"],
        snap["entries_by_id"],
    )
    payload = build_backup_payload(
        sources=sources,
        entity_snapshots=ents,
        device_snapshots=devs,
        entry_snapshots=cfgs,
        plan=plan,
        tag=tag,
    )
    save_backup_file(snap["config_dir"], payload)
    return payload


def _find_live_entity(
    ent_reg: Any,
    entity_id: str,
    platform: str | None = None,
    unique_id: str | None = None,
) -> Any | None:
    entry = ent_reg.entities.get(entity_id)
    if entry is not None:
        return entry
    if platform and unique_id:
        domain = entity_id.split(".", 1)[0]
        eid = ent_reg.async_get_entity_id(domain, platform, unique_id)
        if eid is not None:
            return ent_reg.entities.get(eid)
    return None


def _sync_entity_options(ent_reg: Any, entity_id: str, target_options: Mapping[str, Any]) -> None:
    cur_entry = ent_reg.entities.get(entity_id)
    cur_opts = dict(getattr(cur_entry, "options", None) or {})
    all_domains = set(cur_opts) | set(target_options)
    for opt_dom in sorted(all_domains):
        if opt_dom in target_options and isinstance(target_options[opt_dom], Mapping):
            ent_reg.async_update_entity_options(entity_id, opt_dom, dict(target_options[opt_dom]))
        else:
            ent_reg.async_update_entity_options(entity_id, opt_dom, None)


def _safe_update_device(dev_reg: Any, device_id: str, **kwargs: Any) -> None:
    if dev_reg.async_get(device_id) is None or not kwargs:
        return
    try:
        dev_reg.async_update_device(device_id, **kwargs)
    except TypeError:
        # Fallback if a minimal registry implementation lacks newer optional kwargs
        for key in ("area_id", "name_by_user"):
            if key in kwargs:
                try:
                    dev_reg.async_update_device(device_id, **{key: kwargs[key]})
                except TypeError:
                    pass


async def _set_config_entry_disabled_by(hass: Any, entry_id: str, disabled_by: Any) -> None:
    cfg_entries = getattr(hass, "config_entries", None)
    if cfg_entries is None:
        return
    fn = getattr(cfg_entries, "async_set_disabled_by", None)
    if fn is None:
        entry = cfg_entries.async_get_entry(entry_id) if hasattr(cfg_entries, "async_get_entry") else None
        if entry is not None:
            entry.disabled_by = disabled_by
        return
    res = fn(entry_id, disabled_by)
    if inspect.isawaitable(res):
        await res


async def async_apply_migration(
    hass: Any,
    plan: Mapping[str, Any],
    *,
    backup: bool = True,
    disable_source_entries: bool = False,
    disable_source_entities: bool = True,
    rename_entity_ids: bool = True,
    copy_metadata: bool = True,
    dry_run: bool = False,
    tag: str | None = None,
) -> dict[str, Any]:
    """Execute migration handover on live HA registries (with backup-first safety)."""
    matches = list(plan.get("matches") or [])
    skipped = list(plan.get("cross_domain") or [])

    if dry_run:
        handovers = [
            {
                "source_entity_id": m["source_entity_id"],
                "target_entity_id": m["target_entity_id"],
                "would_rename": bool(rename_entity_ids and m["source_entity_id"] != m["target_entity_id"]),
                "would_disable_source": bool(disable_source_entities),
                "would_copy_metadata": bool(copy_metadata),
            }
            for m in matches
        ]
        entries_to_disable = (
            [e["entry_id"] for e in (plan.get("source_entries") or []) if e.get("entry_id")]
            if disable_source_entries
            else []
        )
        return {
            "applied": False,
            "dry_run": True,
            "would_backup": bool(backup),
            "backup_id": None,
            "entity_handovers": handovers,
            "skipped_cross_domain": skipped,
            "config_entries_to_disable": entries_to_disable,
            "warnings": list(plan.get("warnings") or []),
        }

    backup_id: str | None = None
    config_dir = _config_dir_of(hass)
    if backup:
        bkp = await async_create_backup(hass, plan, tag=tag)
        backup_id = bkp["backup_id"]
        load_backup_file(config_dir, backup_id)

    from homeassistant.helpers import device_registry as dr
    from homeassistant.helpers import entity_registry as er

    ent_reg = er.async_get(hass)
    dev_reg = dr.async_get(hass)
    disabler_user = _registry_disabler_user()

    handed_over: list[dict[str, str]] = []
    disabled_entities: list[str] = []
    metadata_copied: list[str] = []

    for m in matches:
        src_entry = _find_live_entity(
            ent_reg, m["source_entity_id"], m.get("source_platform"), m.get("source_unique_id")
        )
        tgt_entry = _find_live_entity(
            ent_reg, m["target_entity_id"], TARGET_DOMAIN, m.get("target_unique_id")
        )
        if src_entry is None or tgt_entry is None:
            continue

        orig_src_eid = src_entry.entity_id
        orig_tgt_eid = tgt_entry.entity_id

        meta_kwargs: dict[str, Any] = {}
        src_opts: dict[str, Any] = {}
        if copy_metadata:
            if getattr(src_entry, "name", None) is not None:
                meta_kwargs["name"] = src_entry.name
            if getattr(src_entry, "icon", None) is not None:
                meta_kwargs["icon"] = src_entry.icon
            if getattr(src_entry, "area_id", None) is not None:
                meta_kwargs["area_id"] = src_entry.area_id
            aliases = set(getattr(tgt_entry, "aliases", None) or ()) | set(getattr(src_entry, "aliases", None) or ())
            if aliases or getattr(src_entry, "aliases", None) is not None:
                meta_kwargs["aliases"] = aliases
            labels = set(getattr(tgt_entry, "labels", None) or ()) | set(getattr(src_entry, "labels", None) or ())
            if labels or getattr(src_entry, "labels", None) is not None:
                meta_kwargs["labels"] = labels
            src_opts = dict(getattr(src_entry, "options", None) or {})
            metadata_copied.append(orig_tgt_eid)

        if rename_entity_ids and orig_src_eid != orig_tgt_eid:
            parked = next_parked_entity_id(orig_src_eid, ent_reg.entities)
            src_upd: dict[str, Any] = {"new_entity_id": parked}
            if disable_source_entities:
                src_upd["disabled_by"] = disabler_user
            ent_reg.async_update_entity(orig_src_eid, **src_upd)
            if disable_source_entities:
                disabled_entities.append(parked)

            ent_reg.async_update_entity(orig_tgt_eid, new_entity_id=orig_src_eid, **meta_kwargs)
            for opt_dom, opt_val in src_opts.items():
                if isinstance(opt_val, Mapping):
                    ent_reg.async_update_entity_options(orig_src_eid, opt_dom, dict(opt_val))
            handed_over.append({"from": orig_tgt_eid, "to": orig_src_eid, "parked_source": parked})
        else:
            if meta_kwargs:
                ent_reg.async_update_entity(orig_tgt_eid, **meta_kwargs)
            for opt_dom, opt_val in src_opts.items():
                if isinstance(opt_val, Mapping):
                    ent_reg.async_update_entity_options(orig_tgt_eid, opt_dom, dict(opt_val))
            if disable_source_entities:
                ent_reg.async_update_entity(orig_src_eid, disabled_by=disabler_user)
                disabled_entities.append(orig_src_eid)

    if copy_metadata:
        for dm in plan.get("device_matches") or []:
            sd = dev_reg.async_get(dm["source_device_id"])
            td = dev_reg.async_get(dm["target_device_id"])
            if sd is None or td is None:
                continue
            dev_kw: dict[str, Any] = {}
            if getattr(sd, "area_id", None) and not getattr(td, "area_id", None):
                dev_kw["area_id"] = sd.area_id
            if getattr(sd, "name_by_user", None) and not getattr(td, "name_by_user", None):
                dev_kw["name_by_user"] = sd.name_by_user
            merged_labels = set(getattr(td, "labels", None) or ()) | set(getattr(sd, "labels", None) or ())
            if merged_labels:
                dev_kw["labels"] = merged_labels
            _safe_update_device(dev_reg, td.id, **dev_kw)

    disabled_entries: list[str] = []
    if disable_source_entries:
        cfg_disabler = _config_disabler_user()
        for ce in plan.get("source_entries") or []:
            cid = ce.get("entry_id")
            if cid:
                await _set_config_entry_disabled_by(hass, cid, cfg_disabler)
                disabled_entries.append(cid)

    return {
        "applied": True,
        "dry_run": False,
        "backup_id": backup_id,
        "handed_over": handed_over,
        "metadata_copied": metadata_copied,
        "disabled_entities": disabled_entities,
        "disabled_entries": disabled_entries,
        "skipped_cross_domain": skipped,
        "warnings": list(plan.get("warnings") or []),
    }


async def async_restore_backup(hass: Any, backup_id: str) -> dict[str, Any]:
    """Losslessly roll back HA registries and config entries from a verified backup."""
    config_dir = _config_dir_of(hass)
    payload = load_backup_file(config_dir, backup_id)
    snap_data = payload["snapshot"]
    ent_snaps = snap_data.get("entity_registry") or []
    dev_snaps = snap_data.get("device_registry") or []
    cfg_snaps = snap_data.get("config_entries") or []

    from homeassistant.helpers import device_registry as dr
    from homeassistant.helpers import entity_registry as er

    ent_reg = er.async_get(hass)
    dev_reg = dr.async_get(hass)
    disabler_user = _registry_disabler_user()

    # Restore target (UniHome) entities first to free original source entity_ids
    target_snaps = [s for s in ent_snaps if s.get("platform") == TARGET_DOMAIN]
    source_snaps = [s for s in ent_snaps if s.get("platform") != TARGET_DOMAIN]
    restored_entities: list[str] = []

    for s in target_snaps + source_snaps:
        orig_eid = str(s["entity_id"])
        entry = _find_live_entity(ent_reg, orig_eid, s.get("platform"), s.get("unique_id"))
        if entry is None:
            continue
        cur_eid = entry.entity_id
        upd: dict[str, Any] = {
            "name": s.get("name"),
            "icon": s.get("icon"),
            "area_id": s.get("area_id"),
            "labels": set(s.get("labels") or ()),
            "aliases": set(s.get("aliases") or ()),
            "disabled_by": s.get("disabled_by"),
            "hidden_by": s.get("hidden_by"),
        }
        if cur_eid != orig_eid:
            occupant = ent_reg.entities.get(orig_eid)
            if occupant is not None and occupant is not entry:
                parked = next_parked_entity_id(orig_eid, ent_reg.entities)
                occ_upd: dict[str, Any] = {"new_entity_id": parked}
                if getattr(occupant, "platform", "") == TARGET_DOMAIN:
                    occ_upd["disabled_by"] = disabler_user
                ent_reg.async_update_entity(orig_eid, **occ_upd)
            upd["new_entity_id"] = orig_eid
        ent_reg.async_update_entity(cur_eid, **upd)
        _sync_entity_options(ent_reg, orig_eid, s.get("options") or {})
        restored_entities.append(orig_eid)

    restored_devices: list[str] = []
    for ds in dev_snaps:
        did = str(ds.get("id") or "")
        if did and dev_reg.async_get(did) is not None:
            _safe_update_device(
                dev_reg,
                did,
                area_id=ds.get("area_id"),
                name_by_user=ds.get("name_by_user"),
                labels=set(ds.get("labels") or ()),
            )
            restored_devices.append(did)

    restored_entries: list[str] = []
    for cs in cfg_snaps:
        cid = str(cs.get("entry_id") or "")
        if cid:
            await _set_config_entry_disabled_by(hass, cid, cs.get("disabled_by"))
            restored_entries.append(cid)

    return {
        "restored": True,
        "backup_id": payload["backup_id"],
        "restored_entities": restored_entities,
        "restored_devices": restored_devices,
        "restored_config_entries": restored_entries,
    }


def list_backups(hass_or_dir: Any) -> list[dict[str, Any]]:
    """List migration backups sorted newest-first with SHA-256 validity flags."""
    return list_backup_files(_config_dir_of(hass_or_dir))


def delete_backup(hass_or_dir: Any, backup_id: str) -> bool:
    """Delete a migration backup by id."""
    return delete_backup_file(_config_dir_of(hass_or_dir), backup_id)


def export_backup(
    hass_or_dir: Any,
    backup_id: str,
    dest_path: str | Path | None = None,
) -> dict[str, Any]:
    """Verify and export a backup JSON payload (optionally writing to ``dest_path``)."""
    return export_backup_file(_config_dir_of(hass_or_dir), backup_id, dest_path)


def import_backup(
    hass_or_dir: Any,
    data_or_path: dict[str, Any] | str | Path,
) -> dict[str, Any]:
    """Validate SHA-256 and store an imported backup JSON payload."""
    return import_backup_file(_config_dir_of(hass_or_dir), data_or_path)
