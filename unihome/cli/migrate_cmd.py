"""Offline & core engine for UniHome Migration & Rollback Assistant ("切换助理").

Provides clean-room device/entity matching across supported Xiaomi/Aqara HA
integrations, read-only automation/script/scene/dashboard reference scanning,
SHA-256 verified backup/export/import/rollback, and the ``unihome migrate`` CLI.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import secrets
import sys
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass, field
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

SUPPORTED_SOURCES: tuple[str, ...] = (
    "xiaomi_home",
    "xiaomi_miot",
    "xiaomi_miio",
    "xiaomi_ble",
    "aqara_gateway",
    "xiaomi_gateway3",
)
TARGET_DOMAIN = "unihome"
BACKUP_SCHEMA_VERSION = 1
BACKUP_SUBDIR = "unihome_migration"

_BACKUP_ID_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_.-]{0,120}$")
_MAC_STRIP_RE = re.compile(r"[^0-9a-fA-F]")
_NON_ALNUM_RE = re.compile(r"[^a-z0-9]+")

# Source unique_id patterns
_XH_PROP_RE = re.compile(r"(?:^|_)p_(\d+)_(\d+)(?:$|_)")
_XH_ACT_RE = re.compile(r"(?:^|_)a_(\d+)_(\d+)(?:$|_)")
_XH_EVT_RE = re.compile(r"(?:^|_)e_(\d+)_(\d+)(?:$|_)")
_XH_SVC_RE = re.compile(r"(?:^|_)s_(\d+)(?:$|_)")

_MIOT_SIID_PROP_PIID_RE = re.compile(r"^([A-Za-z0-9_.:]+)-(\d+)\.([A-Za-z0-9_.-]+)-(\d+)$")
_MIOT_SIID_PIID_RE = re.compile(r"^([A-Za-z0-9_.:]+)-(\d+)-(\d+)$")
_MIOT_SIID_SVC_RE = re.compile(r"^([A-Za-z0-9_.:]+)-(\d+)(?:\.([A-Za-z0-9_.-]+))?$")
_MIOT_ATTR_RE = re.compile(r"^([A-Za-z0-9_.:]+)-([A-Za-z][A-Za-z0-9_.-]*)$")

_BLE_MAC_PREFIX_RE = re.compile(
    r"^([0-9A-Fa-f]{2}(?:[:-]?[0-9A-Fa-f]{2}){5})[_-]([A-Za-z0-9_.-]+)$"
)
_GENERIC_PREFIX_ATTR_RE = re.compile(r"^([A-Za-z0-9_.:]+?)[_-]([A-Za-z][A-Za-z0-9_.-]*)$")

# UniHome unique_id key patterns (after "<did>_")
_UH_KEY_PROP_RE = re.compile(r"^([a-z_]+)_(\d+)_(\d+)$")
_UH_KEY_SVC_RE = re.compile(r"^([a-z_]+)_(\d+)$")

_ENTITY_ID_RE = re.compile(r"\b([a-z_]+\.[a-z0-9_]+)\b")
_HEX32_RE = re.compile(r"\b([0-9a-fA-F]{32})\b")
_YAML_INCLUDE_RE = re.compile(
    r"!(include(?:_dir_(?:merge_)?(?:list|named))?)\s+([^\r\n#]+)"
)
_MAX_SCAN_FILE_BYTES = 16 * 1024 * 1024

# Canonical semantic attribute groups for heuristic attribute matching
_ATTR_CANON: dict[str, str] = {
    "temperature": "temperature",
    "temp": "temperature",
    "indoor_temperature": "temperature",
    "humidity": "humidity",
    "relative_humidity": "humidity",
    "battery": "battery",
    "battery_level": "battery",
    "illuminance": "illuminance",
    "illumination": "illuminance",
    "lux": "illuminance",
    "motion": "motion",
    "occupancy": "occupancy",
    "presence": "occupancy",
    "no_one_determine_time": "no_one_determine_time",
    "contact": "door",
    "door": "door",
    "window": "window",
    "opening": "door",
    "moisture": "moisture",
    "water_leak": "moisture",
    "flood": "moisture",
    "smoke": "smoke",
    "gas": "gas",
    "power": "power",
    "electric_power": "power",
    "energy": "energy",
    "power_consumption": "energy",
    "voltage": "voltage",
    "current": "current",
    "pressure": "pressure",
    "co2": "carbon_dioxide",
    "co2_density": "carbon_dioxide",
    "pm25": "pm25",
    "pm2_5": "pm25",
    "pm2_5_density": "pm25",
    "pm10": "pm10",
    "tvoc": "volatile_organic_compounds",
    "formaldehyde": "formaldehyde",
    "hcho": "formaldehyde",
    "rssi": "signal_strength",
    "signal_strength": "signal_strength",
    "indicator_light": "indicator_light",
    "led": "indicator_light",
    "buzzer": "buzzer",
    "child_lock": "child_lock",
    "physical_controls_locked": "child_lock",
    "switch": "switch",
    "on": "switch",
    "light": "light",
    "fan": "fan",
    "climate": "climate",
    "thermostat": "climate",
    "cover": "cover",
    "curtain": "cover",
    "vacuum": "vacuum",
    "lock": "lock",
    "humidifier": "humidifier",
    "ir_remote": "ir_remote",
    "remote": "ir_remote",
}


class MigrationError(Exception):
    """Base error for migration operations."""


class MigrationIntegrityError(MigrationError, ValueError):
    """Raised when a migration backup fails integrity or schema validation."""


class MigrationStalePlanError(MigrationError):
    """Raised when a migration plan no longer matches live HA sources or identities."""

    code = "stale_plan"


@dataclass(slots=True)
class DeviceSnapshot:
    id: str
    identifiers: list[tuple[str, str]] = field(default_factory=list)
    connections: list[tuple[str, str]] = field(default_factory=list)
    config_entries: list[str] = field(default_factory=list)
    area_id: str | None = None
    name: str | None = None
    name_by_user: str | None = None
    model: str | None = None
    manufacturer: str | None = None
    labels: list[str] = field(default_factory=list)
    disabled_by: str | None = None
    extra_dids: list[str] = field(default_factory=list)
    extra_macs: list[str] = field(default_factory=list)

    def primary_domain(self) -> str:
        for dom, _ in self.identifiers:
            if dom:
                return dom
        return ""

    def to_dict(self) -> dict[str, Any]:
        return {
            "id": self.id,
            "identifiers": [list(pair) for pair in self.identifiers],
            "connections": [list(pair) for pair in self.connections],
            "config_entries": list(self.config_entries),
            "area_id": self.area_id,
            "name": self.name,
            "name_by_user": self.name_by_user,
            "model": self.model,
            "manufacturer": self.manufacturer,
            "labels": sorted(set(self.labels)),
            "disabled_by": self.disabled_by,
        }


@dataclass(slots=True)
class EntitySnapshot:
    entity_id: str
    unique_id: str
    platform: str
    registry_id: str | None = None
    config_entry_id: str | None = None
    device_id: str | None = None
    name: str | None = None
    original_name: str | None = None
    icon: str | None = None
    original_icon: str | None = None
    area_id: str | None = None
    labels: list[str] = field(default_factory=list)
    aliases: list[str] = field(default_factory=list)
    disabled_by: str | None = None
    hidden_by: str | None = None
    options: dict[str, Any] = field(default_factory=dict)
    device_class: str | None = None
    original_device_class: str | None = None
    entity_category: str | None = None
    claimed_props: list[tuple[int, int]] = field(default_factory=list)
    claimed_actions: list[tuple[int, int]] = field(default_factory=list)
    claimed_events: list[tuple[int, int]] = field(default_factory=list)
    siid: int | None = None

    @property
    def domain(self) -> str:
        return self.entity_id.split(".", 1)[0]

    def to_dict(self) -> dict[str, Any]:
        return {
            "entity_id": self.entity_id,
            "unique_id": self.unique_id,
            "platform": self.platform,
            "registry_id": self.registry_id,
            "config_entry_id": self.config_entry_id,
            "device_id": self.device_id,
            "name": self.name,
            "original_name": self.original_name,
            "icon": self.icon,
            "original_icon": self.original_icon,
            "area_id": self.area_id,
            "labels": sorted(set(self.labels)),
            "aliases": sorted(set(self.aliases)),
            "disabled_by": self.disabled_by,
            "hidden_by": self.hidden_by,
            "options": json.loads(json.dumps(self.options or {})),
        }


@dataclass(slots=True)
class ConfigEntrySnapshot:
    entry_id: str
    domain: str
    title: str = ""
    disabled_by: str | None = None

    def to_dict(self) -> dict[str, Any]:
        return {
            "entry_id": self.entry_id,
            "domain": self.domain,
            "title": self.title,
            "disabled_by": self.disabled_by,
        }


def normalize_mac(value: str | None) -> str | None:
    """Return lowercase 12-hex MAC address or ``None`` if not a valid MAC."""
    if not value:
        return None
    cleaned = _MAC_STRIP_RE.sub("", str(value)).lower()
    if len(cleaned) == 12 and all(c in "0123456789abcdef" for c in cleaned):
        return cleaned
    return None


def _normalize_text(value: str | None) -> str:
    return _NON_ALNUM_RE.sub(" ", (value or "").strip().lower()).strip()


def _canon_attr(attr: str | None) -> str:
    if not attr:
        return ""
    norm = _NON_ALNUM_RE.sub("_", attr.strip().lower()).strip("_")
    return _ATTR_CANON.get(norm, norm)


def _extract_dids_from_token(token: str) -> tuple[set[str], set[str], set[str]]:
    """Extract (dids, ble_ids, macs) from one identifier string."""
    dids: set[str] = set()
    ble_ids: set[str] = set()
    macs: set[str] = set()
    raw = str(token or "").strip()
    if not raw:
        return dids, ble_ids, macs

    mac = normalize_mac(raw)
    if mac:
        macs.add(mac)
        ble_ids.add(mac)

    # Strip @region suffix if present
    base = raw.split("@", 1)[0]
    for candidate in (raw, base):
        if candidate.startswith("did:"):
            candidate = candidate[4:]
        if candidate.startswith("blt."):
            ble_ids.add(candidate)
            dids.add(candidate)
        elif candidate.startswith("lumi."):
            dids.add(candidate.lower())
            ieee = candidate[5:].lower().lstrip("0x")
            if ieee:
                dids.add(ieee)
        elif candidate.startswith("0x") and len(candidate) >= 10:
            hex_part = candidate[2:].lower()
            dids.add(hex_part)
            dids.add(f"lumi.{hex_part}")
        elif re.fullmatch(r"\d{4,22}", candidate):
            dids.add(candidate)
        elif "_" in candidate:
            # e.g. <uid>_<did> in xiaomi_home
            tail = candidate.rsplit("_", 1)[-1]
            if re.fullmatch(r"\d{4,22}", tail) or tail.startswith(("blt.", "lumi.", "ir.", "group.")):
                dids.add(tail)
                if tail.startswith("blt."):
                    ble_ids.add(tail)
        elif "-" in candidate:
            # e.g. <mac_no_colon>-<did> in xiaomi_miot
            left, right = candidate.split("-", 1)
            lmac = normalize_mac(left)
            if lmac:
                macs.add(lmac)
                ble_ids.add(lmac)
            if re.fullmatch(r"\d{4,22}", right) or right.startswith(("blt.", "lumi.", "ir.", "group.")):
                dids.add(right)
                if right.startswith("blt."):
                    ble_ids.add(right)
            rmac = normalize_mac(right)
            if rmac:
                macs.add(rmac)
                ble_ids.add(rmac)
        elif candidate not in macs:
            # Keep opaque did if non-empty and not purely punctuation
            dids.add(candidate)
    return dids, ble_ids, macs


def extract_device_keys(dev: DeviceSnapshot) -> dict[str, Any]:
    """Build normalized matching keys for a device snapshot."""
    dids: set[str] = set(dev.extra_dids)
    ble_ids: set[str] = set()
    macs: set[str] = set()

    for m in dev.extra_macs:
        nm = normalize_mac(m)
        if nm:
            macs.add(nm)
            ble_ids.add(nm)

    for _dom, val in dev.identifiers:
        d, b, m = _extract_dids_from_token(val)
        dids.update(d)
        ble_ids.update(b)
        macs.update(m)

    for ctype, cval in dev.connections:
        nm = normalize_mac(cval)
        if nm:
            macs.add(nm)
            if str(ctype).lower() in ("bluetooth", "ble"):
                ble_ids.add(nm)
        elif str(ctype).lower() == "zigbee":
            cleaned = str(cval).strip().lower().removeprefix("0x")
            if cleaned:
                dids.add(cleaned)
                dids.add(f"lumi.{cleaned}")

    for d in list(dids):
        if d.startswith("blt."):
            ble_ids.add(d)

    return {
        "dids": dids,
        "ble_ids": ble_ids,
        "macs": macs,
        "model": (dev.model or "").strip().lower(),
        "name": _normalize_text(dev.name_by_user or dev.name),
    }


def match_devices(
    source_devices: Sequence[DeviceSnapshot],
    target_devices: Sequence[DeviceSnapshot],
) -> tuple[dict[str, tuple[DeviceSnapshot, str, float]], list[DeviceSnapshot]]:
    """Match source devices to UniHome target devices.

    Returns ``({source_dev_id: (target_dev, match_by, confidence)}, unmatched_source_devices)``.
    """
    tgt_keys = {d.id: extract_device_keys(d) for d in target_devices}
    by_did: dict[str, list[DeviceSnapshot]] = {}
    by_ble: dict[str, list[DeviceSnapshot]] = {}
    by_mac: dict[str, list[DeviceSnapshot]] = {}
    by_model_name: dict[tuple[str, str], list[DeviceSnapshot]] = {}

    for td in target_devices:
        k = tgt_keys[td.id]
        for did in k["dids"]:
            by_did.setdefault(did, []).append(td)
        for bid in k["ble_ids"]:
            by_ble.setdefault(bid, []).append(td)
        for mac in k["macs"]:
            by_mac.setdefault(mac, []).append(td)
        if k["model"] and k["name"]:
            by_model_name.setdefault((k["model"], k["name"]), []).append(td)

    matched: dict[str, tuple[DeviceSnapshot, str, float]] = {}
    unmatched: list[DeviceSnapshot] = []

    for sd in source_devices:
        sk = extract_device_keys(sd)
        hit: tuple[DeviceSnapshot, str, float] | None = None

        for did in sorted(sk["dids"]):
            cands = by_did.get(did)
            if cands:
                hit = (cands[0], "did", 1.0)
                break
        if hit is None:
            for bid in sorted(sk["ble_ids"]):
                cands = by_ble.get(bid)
                if cands:
                    hit = (cands[0], "ble_id", 0.98)
                    break
        if hit is None:
            for mac in sorted(sk["macs"]):
                cands = by_mac.get(mac)
                if cands:
                    hit = (cands[0], "mac", 0.95)
                    break
        if hit is None and sk["model"] and sk["name"]:
            cands = by_model_name.get((sk["model"], sk["name"]))
            if cands and len(cands) == 1:
                hit = (cands[0], "model_name", 0.75)

        if hit is not None:
            matched[sd.id] = hit
        else:
            unmatched.append(sd)

    return matched, unmatched


def parse_source_unique_id(platform: str, unique_id: str, entity_domain: str = "") -> dict[str, Any]:
    """Parse a source integration entity ``unique_id`` into normalized matching hints."""
    uid = str(unique_id or "").strip()
    plat = str(platform or "").strip().lower()
    info: dict[str, Any] = {
        "platform": plat,
        "raw": uid,
        "kind": "unknown",
        "siid": None,
        "piid": None,
        "aiid": None,
        "eiid": None,
        "attr": "",
        "did_or_mac": "",
    }
    if not uid:
        return info

    if plat == "xiaomi_home":
        if m := _XH_PROP_RE.search(uid):
            info.update(kind="prop", siid=int(m.group(1)), piid=int(m.group(2)))
        elif m := _XH_ACT_RE.search(uid):
            info.update(kind="action", siid=int(m.group(1)), aiid=int(m.group(2)))
        elif m := _XH_EVT_RE.search(uid):
            info.update(kind="event", siid=int(m.group(1)), eiid=int(m.group(2)))
        elif m := _XH_SVC_RE.search(uid):
            info.update(kind="service", siid=int(m.group(1)))
        # Extract embedded numeric / blt device tag if present
        tag_m = re.search(r"(?:^|[._])(blt\.[A-Za-z0-9.]+|\d{5,22})(?:_|$)", uid)
        if tag_m:
            info["did_or_mac"] = tag_m.group(1)
        return info

    if plat == "xiaomi_miot":
        if m := _MIOT_SIID_PROP_PIID_RE.match(uid):
            info.update(
                kind="prop",
                did_or_mac=m.group(1),
                siid=int(m.group(2)),
                attr=_canon_attr(m.group(3)),
                piid=int(m.group(4)),
            )
        elif m := _MIOT_SIID_PIID_RE.match(uid):
            info.update(kind="prop", did_or_mac=m.group(1), siid=int(m.group(2)), piid=int(m.group(3)))
        elif m := _MIOT_SIID_SVC_RE.match(uid):
            info.update(
                kind="service",
                did_or_mac=m.group(1),
                siid=int(m.group(2)),
                attr=_canon_attr(m.group(3) or entity_domain),
            )
        elif m := _MIOT_ATTR_RE.match(uid):
            info.update(kind="attr", did_or_mac=m.group(1), attr=_canon_attr(m.group(2)))
        return info

    if plat == "xiaomi_ble":
        if m := _BLE_MAC_PREFIX_RE.match(uid):
            info.update(
                kind="attr",
                did_or_mac=normalize_mac(m.group(1)) or m.group(1),
                attr=_canon_attr(m.group(2)),
            )
            return info

    if plat in ("xiaomi_miio", "aqara_gateway", "xiaomi_gateway3", "xiaomi_ble"):
        if m := _BLE_MAC_PREFIX_RE.match(uid):
            info.update(
                kind="attr",
                did_or_mac=normalize_mac(m.group(1)) or m.group(1),
                attr=_canon_attr(m.group(2)),
            )
        elif m := _GENERIC_PREFIX_ATTR_RE.match(uid):
            left, right = m.group(1), m.group(2)
            right_norm = _NON_ALNUM_RE.sub("_", right.lower()).strip("_")
            # If "<domain>_<mac_or_did>", treat as primary entity
            if left.lower() in ("light", "switch", "fan", "vacuum", "climate", "cover", "lock", "humidifier", "remote"):
                info.update(kind="primary", did_or_mac=right, attr=_canon_attr(left))
            elif right_norm in _ATTR_CANON or re.fullmatch(r"(?:channel|switch|button|relay|outlet)_\d+", right_norm):
                info.update(kind="attr", did_or_mac=left, attr=_canon_attr(right))
            else:
                info.update(kind="primary", did_or_mac=uid, attr=_canon_attr(entity_domain))
        else:
            info.update(kind="primary", did_or_mac=uid, attr=_canon_attr(entity_domain))
        return info

    return info


def parse_unihome_unique_id(entity: EntitySnapshot) -> dict[str, Any]:
    """Parse UniHome ``<did>_<desc.key>`` unique_id into structured matching metadata."""
    uid = entity.unique_id
    did = ""
    key = uid
    if "_" in uid:
        # Handle dids without underscores (standard numeric/blt/lumi dids) or longest matching prefix
        if uid.startswith(("blt.", "lumi.", "ir.", "group.")):
            did, key = uid.split("_", 1)
        else:
            did, key = uid.split("_", 1)
    parsed: dict[str, Any] = {
        "did": did,
        "key": key,
        "kind": "unknown",
        "siid": entity.siid,
        "piid": None,
        "aiid": None,
        "eiid": None,
        "attr": _canon_attr(entity.device_class or entity.original_device_class or ""),
    }
    if key == "ir_remote":
        parsed["kind"] = "ir_remote"
        parsed["attr"] = "ir_remote"
    elif key == "spec_missing" or key.startswith("link_"):
        parsed["kind"] = "diagnostic"
    elif m := _UH_KEY_PROP_RE.match(key):
        plat_tag, s, idx = m.group(1), int(m.group(2)), int(m.group(3))
        parsed["siid"] = s
        if plat_tag in ("button", "notify"):
            parsed.update(kind="action", aiid=idx)
        elif plat_tag == "event":
            parsed.update(kind="event", eiid=idx)
        else:
            parsed.update(kind="prop", piid=idx)
    elif m := _UH_KEY_SVC_RE.match(key):
        parsed.update(kind="service", siid=int(m.group(2)), attr=_canon_attr(m.group(1)))
    return parsed


def _score_entity_pair(
    src: EntitySnapshot,
    src_parsed: dict[str, Any],
    tgt: EntitySnapshot,
    tgt_parsed: dict[str, Any],
) -> tuple[float, str] | None:
    """Return ``(score, reason)`` if ``src`` and ``tgt`` are a plausible match, else ``None``."""
    if tgt_parsed["kind"] == "diagnostic":
        return None
    same_domain = src.domain == tgt.domain
    sk = src_parsed["kind"]
    tk = tgt_parsed["kind"]

    # 1. Exact (siid, piid) match
    if sk == "prop" and src_parsed["siid"] is not None and src_parsed["piid"] is not None:
        ref = (src_parsed["siid"], src_parsed["piid"])
        if tk == "prop" and tgt_parsed["siid"] == ref[0] and tgt_parsed["piid"] == ref[1]:
            return (100.0 if same_domain else 60.0, "exact_siid_piid")
        if ref in tgt.claimed_props:
            return (96.0 if same_domain else 58.0, "claimed_primary_prop")
        # If target is a primary service entity on the same siid (e.g. light_2 for _p_2_1)
        if tk == "service" and tgt_parsed["siid"] == ref[0]:
            if same_domain:
                return (90.0, "service_siid_match")
            return (54.0, "cross_domain_service_siid")

    # 2. Exact (siid, aiid) match
    if sk == "action" and src_parsed["siid"] is not None and src_parsed["aiid"] is not None:
        ref = (src_parsed["siid"], src_parsed["aiid"])
        if tk == "action" and tgt_parsed["siid"] == ref[0] and tgt_parsed["aiid"] == ref[1]:
            return (100.0 if same_domain else 60.0, "exact_siid_aiid")
        if ref in tgt.claimed_actions:
            return (94.0 if same_domain else 56.0, "claimed_action")

    # 3. Exact (siid, eiid) match
    if sk == "event" and src_parsed["siid"] is not None and src_parsed["eiid"] is not None:
        ref = (src_parsed["siid"], src_parsed["eiid"])
        if tk == "event" and tgt_parsed["siid"] == ref[0] and tgt_parsed["eiid"] == ref[1]:
            return (100.0 if same_domain else 60.0, "exact_siid_eiid")
        if ref in tgt.claimed_events:
            return (94.0 if same_domain else 56.0, "claimed_event")

    # 4. Service-level match (e.g. xiaomi_home _s_2 or xiaomi_miot <did>-2)
    if sk == "service" and src_parsed["siid"] is not None:
        if tgt_parsed["siid"] == src_parsed["siid"]:
            if tk == "service":
                return (98.0 if same_domain else 55.0, "exact_siid_service")
            if same_domain:
                return (85.0, "siid_domain_match")

    # 5. Primary single-domain match (e.g. xiaomi_miio single light/vacuum/remote)
    if sk == "primary" and same_domain:
        if tk in ("service", "ir_remote"):
            return (88.0, "primary_domain_match")
        return (72.0, "same_domain_fallback")

    # 6. Attribute / device_class / name semantic match
    s_attr = src_parsed.get("attr") or _canon_attr(src.device_class or src.original_device_class)
    t_attr = tgt_parsed.get("attr") or _canon_attr(tgt.device_class or tgt.original_device_class)
    if s_attr and t_attr and s_attr == t_attr:
        return (84.0 if same_domain else 48.0, f"attr:{s_attr}")

    s_name = _normalize_text(src.name or src.original_name or src.entity_id.split(".", 1)[-1])
    t_name = _normalize_text(tgt.name or tgt.original_name or tgt.entity_id.split(".", 1)[-1])
    if s_attr and t_name and s_attr.replace("_", " ") in t_name:
        return (78.0 if same_domain else 44.0, f"name_attr:{s_attr}")
    if s_name and t_name and s_name == t_name and same_domain:
        return (76.0, "exact_name_match")

    return None


def _match_entities_for_devices(
    source_entities: Sequence[EntitySnapshot],
    target_entities: Sequence[EntitySnapshot],
    device_matches: Mapping[str, tuple[DeviceSnapshot, str, float]],
    target_devices_by_id: Mapping[str, DeviceSnapshot],
    *,
    sources: Sequence[str] | None = None,
) -> tuple[list[dict[str, Any]], list[dict[str, Any]], list[dict[str, Any]]]:
    """Match source entities to target UniHome entities.

    Returns ``(exact_same_domain, cross_domain, unmatched)``.
    """
    target_by_dev: dict[str, list[EntitySnapshot]] = {}
    target_by_did: dict[str, list[EntitySnapshot]] = {}
    tgt_parsed_map: dict[str, dict[str, Any]] = {}
    for te in target_entities:
        tp = parse_unihome_unique_id(te)
        tgt_parsed_map[te.entity_id] = tp
        if te.device_id:
            target_by_dev.setdefault(te.device_id, []).append(te)
        if tp["did"]:
            target_by_did.setdefault(tp["did"], []).append(te)

    # Also resolve target device DIDs -> target entities
    dev_to_targets: dict[str, list[EntitySnapshot]] = {}
    for td_id, td in target_devices_by_id.items():
        pool: list[EntitySnapshot] = list(target_by_dev.get(td_id, []))
        seen_eids = {e.entity_id for e in pool}
        for dom, val in td.identifiers:
            if dom == TARGET_DOMAIN:
                for te in target_by_did.get(val, []):
                    if te.entity_id not in seen_eids:
                        pool.append(te)
                        seen_eids.add(te.entity_id)
        dev_to_targets[td_id] = pool

    # Score all candidate pairs
    candidates: list[tuple[float, EntitySnapshot, EntitySnapshot, str, DeviceSnapshot, str]] = []
    no_device_sources: list[EntitySnapshot] = []
    device_matched_sources: list[tuple[EntitySnapshot, DeviceSnapshot, str]] = []

    for se in source_entities:
        dm = device_matches.get(se.device_id or "")
        if dm is None:
            # Fallback: try matching by did_or_mac embedded in unique_id
            sp = parse_source_unique_id(se.platform, se.unique_id, se.domain)
            hint = sp.get("did_or_mac") or ""
            hint_mac = normalize_mac(hint)
            matched_td: DeviceSnapshot | None = None
            matched_by = ""
            if hint and hint in target_by_did:
                for td in target_devices_by_id.values():
                    if any(dom == TARGET_DOMAIN and val == hint for dom, val in td.identifiers):
                        matched_td, matched_by = td, "unique_id_did"
                        break
            elif hint_mac:
                for td in target_devices_by_id.values():
                    if hint_mac in extract_device_keys(td)["macs"]:
                        matched_td, matched_by = td, "unique_id_mac"
                        break
            if matched_td is None:
                no_device_sources.append(se)
                continue
            td, match_by = matched_td, matched_by
        else:
            td, match_by, _ = dm

        device_matched_sources.append((se, td, match_by))
        sp = parse_source_unique_id(se.platform, se.unique_id, se.domain)
        pool = dev_to_targets.get(td.id, [])
        for te in pool:
            res = _score_entity_pair(se, sp, te, tgt_parsed_map[te.entity_id])
            if res is not None:
                score, reason = res
                candidates.append((score, se, te, reason, td, match_by))

    # Greedy 1-to-1 assignment by highest score
    candidates.sort(key=lambda item: (-item[0], item[1].entity_id, item[2].entity_id))
    used_src: set[str] = set()
    used_tgt: set[str] = set()
    matches: list[dict[str, Any]] = []
    cross_domain: list[dict[str, Any]] = []

    for score, se, te, reason, td, dev_match_by in candidates:
        if se.entity_id in used_src or te.entity_id in used_tgt:
            continue
        used_src.add(se.entity_id)
        used_tgt.add(te.entity_id)
        same_domain = se.domain == te.domain
        record = {
            "source_entity_id": se.entity_id,
            "source_unique_id": se.unique_id,
            "source_registry_id": se.registry_id,
            "source_platform": se.platform,
            "source_domain": se.domain,
            "source_device_id": se.device_id,
            "source_config_entry_id": se.config_entry_id,
            "target_entity_id": te.entity_id,
            "target_unique_id": te.unique_id,
            "target_registry_id": te.registry_id,
            "target_domain": te.domain,
            "target_device_id": te.device_id or td.id,
            "target_config_entry_id": te.config_entry_id,
            "sources": list(sources) if sources is not None else [],
            "match_type": "exact" if same_domain and score >= 85.0 else ("heuristic" if same_domain else "cross_domain"),
            "match_reason": reason,
            "device_match_by": dev_match_by,
            "score": round(score, 2),
            "can_preserve_entity_id": same_domain,
        }
        if same_domain:
            matches.append(record)
        else:
            record["warning"] = (
                f"Cross-domain match ({se.domain} -> {te.domain}): Home Assistant cannot "
                f"rename {se.entity_id} to {te.entity_id}; manual update or customizes override needed."
            )
            cross_domain.append(record)

    unmatched: list[dict[str, Any]] = []
    for se in no_device_sources:
        unmatched.append({
            "entity_id": se.entity_id,
            "unique_id": se.unique_id,
            "platform": se.platform,
            "domain": se.domain,
            "device_id": se.device_id,
            "reason": "device_not_matched",
        })
    for se, td, _ in device_matched_sources:
        if se.entity_id not in used_src:
            unmatched.append({
                "entity_id": se.entity_id,
                "unique_id": se.unique_id,
                "platform": se.platform,
                "domain": se.domain,
                "device_id": se.device_id,
                "target_device_id": td.id,
                "reason": "no_target_entity_match",
            })

    return matches, cross_domain, unmatched


# ---------------------------------------------------------------------------
# Read-only reference scanner (automations, scripts, scenes, dashboards)
# ---------------------------------------------------------------------------

def _read_text_checked(
    path: Path,
    base_resolved: Path,
    max_bytes: int = _MAX_SCAN_FILE_BYTES,
) -> tuple[str | None, str | None]:
    """Read a contained non-symlink text file up to ``max_bytes``."""
    try:
        resolved = path.resolve(strict=False)
    except OSError:
        return None, "unreadable"
    if not resolved.is_relative_to(base_resolved):
        return None, "outside_config_dir"
    if path.is_symlink():
        return None, "symlink_skipped"

    flags = os.O_RDONLY | getattr(os, "O_NOFOLLOW", 0)
    try:
        fd = os.open(path, flags)
    except OSError:
        return None, "unreadable"
    try:
        st = os.fstat(fd)
        if not path.is_file() and st.st_size == 0:
            return None, "not_a_file"
        chunks: list[bytes] = []
        total = 0
        while total <= max_bytes:
            chunk = os.read(fd, min(65536, max_bytes - total + 1))
            if not chunk:
                break
            chunks.append(chunk)
            total += len(chunk)
        if total > max_bytes:
            return None, "file_too_large"
        return b"".join(chunks).decode("utf-8", errors="ignore"), None
    except OSError:
        return None, "unreadable"
    finally:
        try:
            os.close(fd)
        except OSError:
            pass


def _infer_scan_kind(rel: str, fallback: str = "config") -> str:
    if rel == "automations.yaml" or rel.startswith("automations/"):
        return "automation"
    if rel == "scripts.yaml" or rel.startswith("scripts/"):
        return "script"
    if rel == "scenes.yaml" or rel.startswith("scenes/"):
        return "scene"
    if rel.startswith("packages/"):
        return "package"
    if rel.startswith(".storage/lovelace"):
        return "dashboard"
    return fallback


def _collect_scan_files(base: Path) -> tuple[list[tuple[str, str, str]], list[dict[str, Any]]]:
    """Discover YAML/dashboard files inside ``base``, following contained includes safely."""
    base_resolved = base.resolve()
    scanned: list[tuple[str, str, str]] = []
    unscanned: list[dict[str, Any]] = []
    seen_unscanned: set[tuple[str, str]] = set()
    visited_yaml: set[Path] = set()
    queue: list[tuple[Path, str]] = []

    def add_unscanned(rel_path: str, reason: str) -> None:
        key = (rel_path, reason)
        if key not in seen_unscanned:
            seen_unscanned.add(key)
            unscanned.append({"file": rel_path, "reason": reason})

    def rel_label(p: Path) -> str:
        try:
            return p.relative_to(base).as_posix()
        except ValueError:
            try:
                return p.resolve(strict=False).relative_to(base_resolved).as_posix()
            except ValueError:
                return str(p)

    def enqueue_yaml(p: Path, kind_hint: str, *, required: bool = False) -> None:
        try:
            resolved = p.resolve(strict=False)
        except OSError:
            add_unscanned(str(p), "unreadable")
            return
        if not resolved.is_relative_to(base_resolved):
            add_unscanned(p.name if p.is_symlink() else str(p), "outside_config_dir")
            return
        if p.is_symlink():
            add_unscanned(rel_label(p), "symlink_skipped")
            return
        if not p.exists():
            if required:
                add_unscanned(rel_label(p), "missing")
            return
        if p.is_file() and resolved not in visited_yaml:
            queue.append((p, kind_hint))

    def enqueue_dir_yaml(d: Path, kind_hint: str, *, required: bool = False) -> None:
        try:
            resolved = d.resolve(strict=False)
        except OSError:
            add_unscanned(str(d), "unreadable")
            return
        if not resolved.is_relative_to(base_resolved):
            add_unscanned(str(d), "outside_config_dir")
            return
        if d.is_symlink():
            add_unscanned(rel_label(d), "symlink_skipped")
            return
        if not d.is_dir():
            if required:
                add_unscanned(rel_label(d), "missing_dir")
            return
        for child in sorted(d.rglob("*")):
            if child.suffix.lower() not in (".yaml", ".yml"):
                continue
            if child.is_file() or child.is_symlink():
                enqueue_yaml(child, kind_hint)

    enqueue_yaml(base / "configuration.yaml", "config")
    enqueue_yaml(base / "automations.yaml", "automation")
    enqueue_yaml(base / "scripts.yaml", "script")
    enqueue_yaml(base / "scenes.yaml", "scene")
    for folder, kind_hint in (
        ("automations", "automation"),
        ("scripts", "script"),
        ("scenes", "scene"),
        ("packages", "package"),
    ):
        enqueue_dir_yaml(base / folder, kind_hint)

    while queue:
        path, kind_hint = queue.pop(0)
        resolved = path.resolve(strict=False)
        if resolved in visited_yaml:
            continue
        visited_yaml.add(resolved)
        rel = rel_label(path)
        text, err = _read_text_checked(path, base_resolved)
        if text is None:
            if err:
                add_unscanned(rel, err)
            continue
        kind = _infer_scan_kind(rel, kind_hint)
        scanned.append((rel, kind, text))

        for line in text.splitlines():
            stripped = line.lstrip()
            if not stripped or stripped.startswith("#"):
                continue
            for inc in _YAML_INCLUDE_RE.finditer(line):
                directive = inc.group(1)
                raw_target = inc.group(2).strip().strip("\"'").strip()
                if not raw_target:
                    continue
                cand = path.parent / raw_target
                try:
                    cand_resolved = cand.resolve(strict=False)
                except OSError:
                    add_unscanned(raw_target, "unreadable")
                    continue
                if not cand_resolved.is_relative_to(base_resolved):
                    add_unscanned(raw_target, "outside_config_dir")
                    continue
                if directive == "include":
                    enqueue_yaml(cand, kind, required=True)
                else:
                    enqueue_dir_yaml(cand, kind, required=True)

    storage_dir = base / ".storage"
    if storage_dir.is_dir():
        for p in sorted(storage_dir.glob("lovelace*")):
            if p.is_file() or p.is_symlink():
                rel = f".storage/{p.name}"
                text, err = _read_text_checked(p, base_resolved)
                if text is None:
                    if err:
                        add_unscanned(rel, err)
                    continue
                scanned.append((rel, "dashboard", text))

    return scanned, unscanned


def evaluate_references_for_options(
    references: Sequence[Mapping[str, Any]],
    *,
    rename_entity_ids: bool = True,
    disable_source_entities: bool = True,
    disable_source_entries: bool = False,
) -> tuple[list[dict[str, Any]], list[dict[str, Any]], list[dict[str, Any]]]:
    """Re-evaluate reference categories dynamically for migration options."""
    evaluated: list[dict[str, Any]] = []
    preserved: list[dict[str, Any]] = []
    needs_manual_update: list[dict[str, Any]] = []

    for raw in references:
        item = dict(raw)
        ref_type = str(item.get("ref_type") or "entity_id")
        match_kind = str(item.get("match_kind") or "")
        eid = item.get("entity_id")
        target_eid = item.get("target_entity_id")

        if not match_kind:
            if ref_type == "device_id":
                match_kind = "device"
            elif item.get("status") == "preserved":
                match_kind = "exact"
            elif target_eid and eid and eid.split(".", 1)[0] != str(target_eid).split(".", 1)[0]:
                match_kind = "cross_domain"
            elif target_eid:
                match_kind = "exact"
            else:
                match_kind = "unmatched"

        if ref_type == "device_id":
            category = "needs_manual_update"
            status = "rename_warning"
            did = item.get("device_id") or ""
            tdid = item.get("target_device_id") or ""
            suffix = " and source will be disabled" if (disable_source_entities or disable_source_entries) else ""
            warning = (
                f"Device ID {did} belongs to source integration{suffix}; "
                f"update device triggers/actions to UniHome device {tdid}."
            )
        elif ref_type == "entity_registry_id":
            category = "needs_manual_update"
            status = "rename_warning"
            rid = item.get("registry_id") or ""
            warning = (
                f"Entity registry ID {rid} ({eid}) will not transfer to UniHome; "
                f"replace with entity_id {eid or target_eid}."
            )
        elif match_kind == "exact" and rename_entity_ids:
            category = "preserved"
            status = "preserved"
            warning = None
        elif match_kind == "cross_domain":
            category = "needs_manual_update"
            status = "rename_warning"
            warning = f"{eid} matched cross-domain target {target_eid}; update references manually."
        elif match_kind == "exact":
            category = "needs_manual_update"
            status = "rename_warning"
            disabled_note = " and source will be disabled" if (disable_source_entities or disable_source_entries) else ""
            warning = (
                f"{eid} will not be renamed (rename_entity_ids=False){disabled_note}; "
                f"update references to {target_eid}."
            )
        else:
            category = "needs_manual_update"
            status = "rename_warning"
            if disable_source_entries or disable_source_entities:
                warning = f"{eid} has no UniHome match and source will be disabled; automations/dashboards may break."
            else:
                warning = f"{eid} has no UniHome match; automations/dashboards may break if disabled."

        item["ref_type"] = ref_type
        item["match_kind"] = match_kind
        item["category"] = category
        item["status"] = status
        item["warning"] = warning
        evaluated.append(item)
        if category == "preserved":
            preserved.append(item)
        else:
            needs_manual_update.append(item)

    return evaluated, preserved, needs_manual_update


def scan_references_report(
    config_dir: str | Path,
    source_entity_ids: Iterable[str],
    *,
    matches_by_source: Mapping[str, Mapping[str, Any]] | None = None,
    cross_by_source: Mapping[str, Mapping[str, Any]] | None = None,
    source_entities: Sequence[EntitySnapshot] | None = None,
    device_matches: Mapping[str, Any] | None = None,
    rename_entity_ids: bool = True,
    disable_source_entities: bool = True,
    disable_source_entries: bool = False,
) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    """Read-only scan of HA YAML/include trees and dashboards, returning ``(references, unscanned)``."""
    base = Path(config_dir)
    if not base.is_dir():
        return [], []
    wanted_eids = set(source_entity_ids)
    reg_id_to_entity: dict[str, EntitySnapshot] = {}
    for se in source_entities or ():
        wanted_eids.add(se.entity_id)
        if se.registry_id and _HEX32_RE.fullmatch(se.registry_id):
            reg_id_to_entity[se.registry_id.lower()] = se

    matched_dev_targets: dict[str, str] = {}
    for s_did, val in (device_matches or {}).items():
        if isinstance(val, tuple) and val:
            matched_dev_targets[str(s_did)] = str(val[0].id)
        elif isinstance(val, Mapping) and val.get("target_device_id"):
            matched_dev_targets[str(s_did)] = str(val["target_device_id"])

    if not wanted_eids and not reg_id_to_entity and not matched_dev_targets:
        return [], []

    scanned_files, unscanned = _collect_scan_files(base)

    dev_re: re.Pattern[str] | None = None
    if matched_dev_targets:
        ordered_dids = sorted(matched_dev_targets, key=len, reverse=True)
        dev_re = re.compile(r"(?<![A-Za-z0-9_])(" + "|".join(re.escape(d) for d in ordered_dids) + r")(?![A-Za-z0-9_])")

    eid_locs: dict[str, list[dict[str, Any]]] = {}
    reg_locs: dict[str, list[dict[str, Any]]] = {}
    dev_locs: dict[str, list[dict[str, Any]]] = {}

    for rel, kind, text in scanned_files:
        if not text:
            continue
        if wanted_eids:
            counts: dict[str, int] = {}
            for m in _ENTITY_ID_RE.finditer(text):
                eid = m.group(1)
                if eid in wanted_eids:
                    counts[eid] = counts.get(eid, 0) + 1
            for eid, cnt in sorted(counts.items()):
                eid_locs.setdefault(eid, []).append({"file": rel, "kind": kind, "count": cnt})

        if reg_id_to_entity:
            rcounts: dict[str, int] = {}
            for m in _HEX32_RE.finditer(text):
                hid = m.group(1).lower()
                if hid in reg_id_to_entity:
                    rcounts[hid] = rcounts.get(hid, 0) + 1
            for hid, cnt in sorted(rcounts.items()):
                reg_locs.setdefault(hid, []).append({"file": rel, "kind": kind, "count": cnt})

        if dev_re is not None:
            dcounts: dict[str, int] = {}
            for m in dev_re.finditer(text):
                did = m.group(1)
                dcounts[did] = dcounts.get(did, 0) + 1
            for did, cnt in sorted(dcounts.items()):
                dev_locs.setdefault(did, []).append({"file": rel, "kind": kind, "count": cnt})

    matches_by_source = matches_by_source or {}
    cross_by_source = cross_by_source or {}
    raw_items: list[dict[str, Any]] = []

    def _entity_match_info(eid: str) -> tuple[str, str | None]:
        if eid in matches_by_source:
            return "exact", matches_by_source[eid]["target_entity_id"]
        if eid in cross_by_source:
            return "cross_domain", cross_by_source[eid]["target_entity_id"]
        return "unmatched", None

    for eid in sorted(eid_locs):
        mkind, target_eid = _entity_match_info(eid)
        raw_items.append({
            "entity_id": eid,
            "ref_type": "entity_id",
            "match_kind": mkind,
            "target_entity_id": target_eid,
            "locations": eid_locs[eid],
        })

    for hid in sorted(reg_locs):
        se = reg_id_to_entity[hid]
        mkind, target_eid = _entity_match_info(se.entity_id)
        raw_items.append({
            "entity_id": se.entity_id,
            "registry_id": se.registry_id,
            "ref_type": "entity_registry_id",
            "match_kind": mkind,
            "target_entity_id": target_eid,
            "locations": reg_locs[hid],
        })

    for did in sorted(dev_locs):
        raw_items.append({
            "entity_id": None,
            "device_id": did,
            "target_device_id": matched_dev_targets[did],
            "ref_type": "device_id",
            "match_kind": "device",
            "target_entity_id": None,
            "locations": dev_locs[did],
        })

    evaluated, _, _ = evaluate_references_for_options(
        raw_items,
        rename_entity_ids=rename_entity_ids,
        disable_source_entities=disable_source_entities,
        disable_source_entries=disable_source_entries,
    )
    return evaluated, unscanned


def scan_references(
    config_dir: str | Path,
    source_entity_ids: Iterable[str],
    *,
    matches_by_source: Mapping[str, Mapping[str, Any]] | None = None,
    cross_by_source: Mapping[str, Mapping[str, Any]] | None = None,
    source_entities: Sequence[EntitySnapshot] | None = None,
    device_matches: Mapping[str, Any] | None = None,
    rename_entity_ids: bool = True,
    disable_source_entities: bool = True,
    disable_source_entries: bool = False,
) -> list[dict[str, Any]]:
    """Read-only scan of HA automations, scripts, scenes, packages, and Lovelace dashboards."""
    refs, _ = scan_references_report(
        config_dir,
        source_entity_ids,
        matches_by_source=matches_by_source,
        cross_by_source=cross_by_source,
        source_entities=source_entities,
        device_matches=device_matches,
        rename_entity_ids=rename_entity_ids,
        disable_source_entities=disable_source_entities,
        disable_source_entries=disable_source_entries,
    )
    return refs


# ---------------------------------------------------------------------------
# SHA-256 Backup Codec & Storage
# ---------------------------------------------------------------------------

def _canonical_json_bytes(payload: Mapping[str, Any]) -> bytes:
    clean = {k: v for k, v in payload.items() if k != "sha256"}
    return json.dumps(clean, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode("utf-8")


def compute_backup_sha256(payload: Mapping[str, Any]) -> str:
    return hashlib.sha256(_canonical_json_bytes(payload)).hexdigest()


def verify_backup_payload(payload: Any) -> dict[str, Any]:
    """Validate structure and SHA-256 checksum of a backup payload."""
    if not isinstance(payload, dict):
        raise MigrationIntegrityError("Backup payload must be a JSON object")
    if payload.get("schema_version") != BACKUP_SCHEMA_VERSION:
        raise MigrationIntegrityError(f"Unsupported backup schema_version: {payload.get('schema_version')!r}")
    bid = str(payload.get("backup_id") or "")
    if not _BACKUP_ID_RE.match(bid) or ".." in bid:
        raise MigrationIntegrityError(f"Invalid backup_id: {bid!r}")
    recorded = payload.get("sha256")
    if not isinstance(recorded, str) or len(recorded) != 64:
        raise MigrationIntegrityError("Backup is missing a valid sha256 checksum")
    expected = compute_backup_sha256(payload)
    if recorded.lower() != expected.lower():
        raise MigrationIntegrityError("Backup SHA-256 checksum mismatch (file corrupted or modified)")
    snap = payload.get("snapshot")
    if not isinstance(snap, dict):
        raise MigrationIntegrityError("Backup is missing snapshot data")
    return payload


def backup_dir_for(config_dir: str | Path) -> Path:
    return Path(config_dir) / ".storage" / BACKUP_SUBDIR


def validate_backup_id(backup_id: str) -> str:
    bid = str(backup_id or "").strip()
    if not _BACKUP_ID_RE.match(bid) or ".." in bid or "/" in bid or "\\" in bid:
        raise MigrationIntegrityError(f"Invalid backup_id: {backup_id!r}")
    return bid


def _atomic_write_json(path: Path, data: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(f".{path.name}.{secrets.token_hex(4)}.tmp")
    raw = json.dumps(data, indent=2, ensure_ascii=False)
    fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    try:
        os.write(fd, raw.encode("utf-8"))
        os.fsync(fd)
    finally:
        os.close(fd)
    os.replace(tmp, path)


def build_backup_payload(
    *,
    sources: Sequence[str],
    entity_snapshots: Sequence[EntitySnapshot],
    device_snapshots: Sequence[DeviceSnapshot],
    entry_snapshots: Sequence[ConfigEntrySnapshot],
    plan: Mapping[str, Any] | None = None,
    tag: str | None = None,
) -> dict[str, Any]:
    now = datetime.now(UTC)
    backup_id = f"mig_{now.strftime('%Y%m%dT%H%M%SZ')}_{secrets.token_hex(3)}"
    matches = list((plan or {}).get("matches") or [])
    pairs = [
        {
            "source_entity_id": m["source_entity_id"],
            "target_entity_id": m["target_entity_id"],
        }
        for m in matches
    ]
    ent_dicts = [e.to_dict() for e in entity_snapshots]
    dev_dicts = [d.to_dict() for d in device_snapshots]
    entry_dicts = [c.to_dict() for c in entry_snapshots]

    payload: dict[str, Any] = {
        "schema_version": BACKUP_SCHEMA_VERSION,
        "backup_id": backup_id,
        "created_at": now.isoformat().replace("+00:00", "Z"),
        "tag": str(tag).strip() if tag else None,
        "sources": list(sources),
        "snapshot": {
            "entity_registry": ent_dicts,
            "device_registry": dev_dicts,
            "config_entries": entry_dicts,
        },
        "summary": {
            "entity_count": len(ent_dicts),
            "device_count": len(dev_dicts),
            "config_entry_count": len(entry_dicts),
            "matched_pairs": pairs,
            "description": (
                f"Snapshot of {len(ent_dicts)} entities, {len(dev_dicts)} devices, "
                f"and {len(entry_dicts)} config entries across {', '.join(sources) or 'none'}."
            ),
        },
    }
    payload["sha256"] = compute_backup_sha256(payload)
    return payload


def save_backup_file(config_dir: str | Path, payload: Mapping[str, Any]) -> Path:
    verified = verify_backup_payload(dict(payload))
    path = backup_dir_for(config_dir) / f"{verified['backup_id']}.json"
    _atomic_write_json(path, verified)
    return path


def load_backup_file(config_dir: str | Path, backup_id_or_path: str | Path) -> dict[str, Any]:
    candidate = Path(str(backup_id_or_path))
    if candidate.is_file():
        path = candidate
    else:
        bid = validate_backup_id(str(backup_id_or_path))
        path = backup_dir_for(config_dir) / f"{bid}.json"
    if not path.is_file():
        raise FileNotFoundError(f"Migration backup not found: {backup_id_or_path}")
    try:
        doc = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError) as exc:
        raise MigrationIntegrityError(f"Failed to read backup JSON: {exc}") from exc
    return verify_backup_payload(doc)


def list_backup_files(config_dir: str | Path) -> list[dict[str, Any]]:
    bdir = backup_dir_for(config_dir)
    if not bdir.is_dir():
        return []
    out: list[dict[str, Any]] = []
    for p in sorted(bdir.glob("*.json"), reverse=True):
        try:
            raw = json.loads(p.read_text(encoding="utf-8"))
            verify_backup_payload(raw)
            valid = True
            err = None
        except Exception as exc:
            raw = {}
            valid = False
            err = str(exc)
        if isinstance(raw, dict):
            summary = raw.get("summary") or {}
            out.append({
                "backup_id": raw.get("backup_id") or p.stem,
                "created_at": raw.get("created_at") or "",
                "tag": raw.get("tag"),
                "sources": raw.get("sources") or [],
                "sha256": raw.get("sha256") or "",
                "entity_count": summary.get("entity_count", 0),
                "device_count": summary.get("device_count", 0),
                "config_entry_count": summary.get("config_entry_count", 0),
                "summary": summary.get("description") or "",
                "valid": valid,
                "error": err,
                "path": str(p),
            })
    out.sort(key=lambda item: item.get("created_at", ""), reverse=True)
    return out


def delete_backup_file(config_dir: str | Path, backup_id: str) -> bool:
    bid = validate_backup_id(backup_id)
    path = backup_dir_for(config_dir) / f"{bid}.json"
    if not path.is_file():
        return False
    path.unlink()
    return True


def export_backup_file(
    config_dir: str | Path,
    backup_id: str,
    dest_path: str | Path | None = None,
) -> dict[str, Any]:
    payload = load_backup_file(config_dir, backup_id)
    if dest_path is not None:
        _atomic_write_json(Path(dest_path), payload)
    return payload


def import_backup_file(config_dir: str | Path, data_or_path: dict[str, Any] | str | Path) -> dict[str, Any]:
    if isinstance(data_or_path, Mapping):
        doc: Any = dict(data_or_path)
    elif isinstance(data_or_path, Path) or (
        isinstance(data_or_path, str) and not data_or_path.lstrip().startswith("{")
    ):
        p = Path(data_or_path)
        if not p.is_file():
            raise FileNotFoundError(f"Backup import file not found: {p}")
        try:
            doc = json.loads(p.read_text(encoding="utf-8"))
        except (OSError, ValueError) as exc:
            raise MigrationIntegrityError(f"Invalid backup JSON: {exc}") from exc
    else:
        try:
            doc = json.loads(str(data_or_path))
        except ValueError as exc:
            raise MigrationIntegrityError(f"Invalid backup JSON string: {exc}") from exc

    verified = verify_backup_payload(doc)
    save_backup_file(config_dir, verified)
    return verified


# ---------------------------------------------------------------------------
# Offline Home Assistant .storage Backend
# ---------------------------------------------------------------------------

def _read_storage_doc(storage_dir: Path, name: str) -> dict[str, Any]:
    path = storage_dir / name
    if not path.is_file():
        raise MigrationError(f"Missing HA storage file: {path}")
    try:
        doc = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError) as exc:
        raise MigrationError(f"Invalid JSON in {path}: {exc}") from exc
    if not isinstance(doc, dict) or not isinstance(doc.get("data"), dict):
        raise MigrationError(f"Unexpected HA storage structure in {path}")
    return doc


def _read_storage_optional(storage_dir: Path, name: str) -> dict[str, Any]:
    path = storage_dir / name
    if not path.is_file():
        return {}
    try:
        doc = json.loads(path.read_text(encoding="utf-8"))
        return doc if isinstance(doc, dict) else {}
    except (OSError, ValueError):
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


def assemble_migration_plan(
    *,
    config_dir: str | Path,
    sources: Sequence[str],
    source_entries: Sequence[ConfigEntrySnapshot],
    target_entries: Sequence[ConfigEntrySnapshot],
    source_devices: Sequence[DeviceSnapshot],
    target_devices: Sequence[DeviceSnapshot],
    source_entities: Sequence[EntitySnapshot],
    target_entities: Sequence[EntitySnapshot],
    areas: Mapping[str, str] | None = None,
    labels: Mapping[str, str] | None = None,
    floors: Mapping[str, str] | None = None,
) -> dict[str, Any]:
    """Build a complete migration plan dict from normalized snapshots."""
    target_devices_by_id = {d.id: d for d in target_devices}
    dev_matches, unmatched_devs = match_devices(source_devices, target_devices)
    matches, cross_domain, unmatched_ents = _match_entities_for_devices(
        source_entities,
        target_entities,
        dev_matches,
        target_devices_by_id,
        sources=sources,
    )

    matches_by_src = {m["source_entity_id"]: m for m in matches}
    cross_by_src = {m["source_entity_id"]: m for m in cross_domain}
    references, unscanned = scan_references_report(
        config_dir,
        [e.entity_id for e in source_entities],
        matches_by_source=matches_by_src,
        cross_by_source=cross_by_src,
        source_entities=source_entities,
        device_matches=dev_matches,
        rename_entity_ids=True,
        disable_source_entities=True,
        disable_source_entries=False,
    )
    _, preserved_refs, manual_refs = evaluate_references_for_options(
        references,
        rename_entity_ids=True,
        disable_source_entities=True,
        disable_source_entries=False,
    )

    by_source: dict[str, dict[str, int]] = {}
    for s in sources:
        by_source[s] = {
            "devices": 0,
            "matched_devices": 0,
            "entities": 0,
            "exact_matches": 0,
            "cross_domain": 0,
            "unmatched": 0,
        }
    for sd in source_devices:
        dom = sd.primary_domain()
        if dom in by_source:
            by_source[dom]["devices"] += 1
            if sd.id in dev_matches:
                by_source[dom]["matched_devices"] += 1
    for se in source_entities:
        if se.platform in by_source:
            by_source[se.platform]["entities"] += 1
    for m in matches:
        p = m["source_platform"]
        if p in by_source:
            by_source[p]["exact_matches"] += 1
    for c in cross_domain:
        p = c["source_platform"]
        if p in by_source:
            by_source[p]["cross_domain"] += 1
    for u in unmatched_ents:
        p = u["platform"]
        if p in by_source:
            by_source[p]["unmatched"] += 1

    device_pairs = []
    for sd in source_devices:
        if sd.id in dev_matches:
            td, by, conf = dev_matches[sd.id]
            device_pairs.append({
                "source_device_id": sd.id,
                "source_domain": sd.primary_domain(),
                "source_name": sd.name_by_user or sd.name or sd.id,
                "source_model": sd.model or "",
                "target_device_id": td.id,
                "target_name": td.name_by_user or td.name or td.id,
                "target_model": td.model or "",
                "match_by": by,
                "confidence": conf,
            })

    warnings: list[str] = []
    for c in cross_domain:
        warnings.append(c["warning"])
    for ref in references:
        if ref["status"] == "rename_warning" and ref.get("warning"):
            warnings.append(ref["warning"])

    return {
        "schema_version": BACKUP_SCHEMA_VERSION,
        "scanned_at": datetime.now(UTC).isoformat().replace("+00:00", "Z"),
        "config_dir": str(config_dir),
        "sources": list(sources),
        "source_entries": [e.to_dict() for e in source_entries],
        "target_entries": [e.to_dict() for e in target_entries],
        "device_matches": device_pairs,
        "unmatched_devices": [d.to_dict() for d in unmatched_devs],
        "matches": matches,
        "cross_domain": cross_domain,
        "unmatched": unmatched_ents,
        "references": references,
        "preserved": preserved_refs,
        "needs_manual_update": manual_refs,
        "unscanned": unscanned,
        "warnings": warnings,
        "by_source": by_source,
        "registries": {
            "areas": len(areas or {}),
            "labels": len(labels or {}),
            "floors": len(floors or {}),
        },
        "counts": {
            "source_devices": len(source_devices),
            "matched_devices": len(device_pairs),
            "source_entities": len(source_entities),
            "matched_entities": len(matches),
            "cross_domain": len(cross_domain),
            "unmatched_entities": len(unmatched_ents),
            "references_total": len(references),
            "references_preserved": len(preserved_refs),
            "references_warn": len(manual_refs),
            "references_needs_manual_update": len(manual_refs),
            "references_unscanned": len(unscanned),
        },
    }


def _collect_affected_snapshots(
    plan: Mapping[str, Any],
    all_entities_by_id: Mapping[str, EntitySnapshot],
    devices_by_id: Mapping[str, DeviceSnapshot],
    entries_by_id: Mapping[str, ConfigEntrySnapshot],
) -> tuple[list[EntitySnapshot], list[DeviceSnapshot], list[ConfigEntrySnapshot]]:
    ent_ids: list[str] = []
    dev_ids: list[str] = []
    entry_ids: list[str] = []

    for m in plan.get("matches") or []:
        ent_ids.extend([m["source_entity_id"], m["target_entity_id"]])
        if m.get("source_device_id"):
            dev_ids.append(m["source_device_id"])
        if m.get("target_device_id"):
            dev_ids.append(m["target_device_id"])
        if m.get("source_config_entry_id"):
            entry_ids.append(m["source_config_entry_id"])
        if m.get("target_config_entry_id"):
            entry_ids.append(m["target_config_entry_id"])
    for dm in plan.get("device_matches") or []:
        dev_ids.extend([dm["source_device_id"], dm["target_device_id"]])
    for ce in plan.get("source_entries") or []:
        if ce.get("entry_id"):
            entry_ids.append(ce["entry_id"])
    for ce in plan.get("target_entries") or []:
        if ce.get("entry_id"):
            entry_ids.append(ce["entry_id"])

    entities: list[EntitySnapshot] = []
    seen_e: set[str] = set()
    for eid in ent_ids:
        if eid and eid not in seen_e and eid in all_entities_by_id:
            seen_e.add(eid)
            entities.append(all_entities_by_id[eid])

    devices: list[DeviceSnapshot] = []
    seen_d: set[str] = set()
    for did in dev_ids:
        if did and did not in seen_d and did in devices_by_id:
            seen_d.add(did)
            devices.append(devices_by_id[did])

    entries: list[ConfigEntrySnapshot] = []
    seen_c: set[str] = set()
    for cid in entry_ids:
        if cid and cid not in seen_c and cid in entries_by_id:
            seen_c.add(cid)
            entries.append(entries_by_id[cid])

    return entities, devices, entries


def next_parked_entity_id(entity_id: str, existing_ids: Mapping[str, Any] | set[str]) -> str:
    """Choose a collision-free ``<entity_id>_migrated_backup`` name."""
    candidate = f"{entity_id}_migrated_backup"
    if candidate not in existing_ids:
        return candidate
    idx = 2
    while f"{candidate}_{idx}" in existing_ids:
        idx += 1
    return f"{candidate}_{idx}"


def offline_scan(config_dir: str | Path, sources: Sequence[str] | None = None) -> dict[str, Any]:
    snap = _load_offline_snapshots(config_dir, sources)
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


def offline_create_backup(
    config_dir: str | Path,
    plan: Mapping[str, Any] | None = None,
    *,
    tag: str | None = None,
    sources: Sequence[str] | None = None,
) -> dict[str, Any]:
    snap = _load_offline_snapshots(config_dir, sources)
    if plan is None:
        plan = assemble_migration_plan(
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


def validate_plan_sources(plan: Mapping[str, Any], sources: Sequence[str] | None) -> None:
    """Raise ``MigrationStalePlanError`` if explicitly passed ``sources`` differs from the plan."""
    if sources is None:
        return
    plan_sources = plan.get("sources") or ()
    if set(sources) != set(plan_sources):
        raise MigrationStalePlanError(
            f"Migration plan sources {sorted(plan_sources)} do not match requested sources {sorted(sources)}"
        )


def validate_match_record(match: Mapping[str, Any], sources: Sequence[str] | None = None) -> None:
    """Validate that a plan match contains required identity fields and matching sources."""
    if not match.get("source_platform") or not match.get("source_unique_id") or not match.get("target_unique_id"):
        raise MigrationStalePlanError(
            f"Migration plan match for {match.get('source_entity_id')!r} is missing identity fields; please re-scan."
        )
    if sources is not None and match.get("sources") is not None and match.get("sources") != []:
        if set(sources) != set(match["sources"]):
            raise MigrationStalePlanError(
                "Migration plan match sources do not match requested sources; please re-scan."
            )


def classify_match_action(
    match: Mapping[str, Any],
    src_found: tuple[str, Any] | None,
    tgt_found: tuple[str, Any] | None,
    occ_found: tuple[str, str] | None,
    *,
    rename_entity_ids: bool,
    disable_source_entities: bool,
) -> tuple[str, dict[str, Any] | None]:
    """Classify a plan match as ``'apply'``, ``'already_migrated'``, or ``'conflict'``, or raise ``MigrationStalePlanError``."""
    want_src_eid = str(match["source_entity_id"])
    want_tgt_eid = str(match["target_entity_id"])
    if src_found is None or tgt_found is None:
        raise MigrationStalePlanError(
            f"Plan entity {want_src_eid} -> {want_tgt_eid} no longer matches current registry identities; please re-scan."
        )

    src_eid, src_disabled = src_found
    tgt_eid, tgt_disabled = tgt_found

    if tgt_eid == want_src_eid and tgt_disabled is None and (src_eid != want_src_eid or src_disabled is not None):
        return "already_migrated", None
    if (
        not rename_entity_ids
        and tgt_eid == want_tgt_eid
        and tgt_disabled is None
        and disable_source_entities
        and src_disabled is not None
    ):
        return "already_migrated", None

    if occ_found is not None:
        occ_plat, occ_uid = occ_found
        is_src = occ_plat == match.get("source_platform") and occ_uid == match.get("source_unique_id")
        is_tgt = occ_plat == TARGET_DOMAIN and occ_uid == match.get("target_unique_id")
        if not is_src and not is_tgt:
            return "conflict", {
                "reason": "occupied_by_third_party",
                "entity_id": want_src_eid,
                "source_entity_id": want_src_eid,
                "target_entity_id": want_tgt_eid,
                "occupant_platform": occ_plat,
                "occupant_unique_id": occ_uid,
            }

    if src_eid != want_src_eid and occ_found is None:
        raise MigrationStalePlanError(
            f"Source entity {want_src_eid} moved to {src_eid}; please re-scan."
        )
    if tgt_eid != want_tgt_eid and tgt_eid != want_src_eid:
        raise MigrationStalePlanError(
            f"Target entity {want_tgt_eid} moved to {tgt_eid}; please re-scan."
        )

    return "apply", None


def build_dry_run_result(
    plan: Mapping[str, Any],
    *,
    backup: bool,
    disable_source_entries: bool,
    disable_source_entities: bool,
    rename_entity_ids: bool,
    copy_metadata: bool,
    already_migrated: Sequence[str] = (),
    conflicts: Sequence[Mapping[str, Any]] = (),
) -> dict[str, Any]:
    """Assemble a dry-run preview dict with dynamically evaluated reference categories."""
    matches = list(plan.get("matches") or [])
    skipped = list(plan.get("cross_domain") or [])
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
    eval_refs, preserved_refs, manual_refs = evaluate_references_for_options(
        plan.get("references") or [],
        rename_entity_ids=rename_entity_ids,
        disable_source_entities=disable_source_entities,
        disable_source_entries=disable_source_entries,
    )
    unscanned = list(plan.get("unscanned") or [])
    return {
        "applied": False,
        "dry_run": True,
        "would_backup": bool(backup),
        "backup_id": None,
        "entity_handovers": handovers,
        "skipped_cross_domain": skipped,
        "config_entries_to_disable": entries_to_disable,
        "already_migrated": bool(already_migrated) and len(already_migrated) == len(matches) and not conflicts,
        "already_migrated_count": len(already_migrated),
        "conflicts": [dict(c) for c in conflicts],
        "references": eval_refs,
        "preserved": preserved_refs,
        "needs_manual_update": manual_refs,
        "unscanned": unscanned,
        "reference_counts": {
            "total": len(eval_refs),
            "preserved": len(preserved_refs),
            "needs_manual_update": len(manual_refs),
            "unscanned": len(unscanned),
        },
        "warnings": list(plan.get("warnings") or []),
    }


def build_snapshot_identities(ent_snaps: Sequence[Mapping[str, Any]]) -> set[tuple[str, str]]:
    """Return ``{(platform, unique_id)}`` for all entities captured in a backup snapshot."""
    return {
        (str(s.get("platform") or ""), str(s.get("unique_id") or ""))
        for s in ent_snaps
        if s.get("platform") and s.get("unique_id")
    }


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

    matches = list(plan.get("matches") or [])
    skipped = list(plan.get("cross_domain") or [])

    storage_dir = Path(config_dir) / ".storage"
    ent_doc = snap["ent_doc"]
    dev_doc = snap["dev_doc"]
    cfg_doc = snap["cfg_doc"]
    ent_rows: list[dict[str, Any]] = ent_doc["data"]["entities"]
    dev_rows: list[dict[str, Any]] = dev_doc["data"]["devices"]
    cfg_rows: list[dict[str, Any]] = cfg_doc["data"]["entries"]

    cfg_by_id = {str(c.get("entry_id") or ""): c for c in cfg_rows if isinstance(c, dict) and c.get("entry_id")}
    for ce in list(plan.get("source_entries") or []) + list(plan.get("target_entries") or []):
        cid = ce.get("entry_id")
        if cid:
            row = cfg_by_id.get(str(cid))
            if row is None or (ce.get("domain") and row.get("domain") != ce.get("domain")):
                raise MigrationStalePlanError(f"Config entry {cid} no longer matches plan; please re-scan.")

    classified: list[tuple[Mapping[str, Any], dict[str, Any], dict[str, Any]]] = []
    already_migrated: list[str] = []
    conflicts: list[dict[str, Any]] = []

    for m in matches:
        validate_match_record(m, sources)
        src_row = _find_offline_entity_row(
            ent_rows,
            m["source_entity_id"],
            m.get("source_platform"),
            m.get("source_unique_id"),
            registry_id=m.get("source_registry_id"),
        )
        tgt_row = _find_offline_entity_row(
            ent_rows,
            m["target_entity_id"],
            TARGET_DOMAIN,
            m.get("target_unique_id"),
            registry_id=m.get("target_registry_id"),
        )
        occ_row = _get_offline_occupant(ent_rows, m["source_entity_id"])
        src_found = (str(src_row["entity_id"]), src_row.get("disabled_by")) if src_row is not None else None
        tgt_found = (str(tgt_row["entity_id"]), tgt_row.get("disabled_by")) if tgt_row is not None else None
        occ_found = (
            (str(occ_row.get("platform") or ""), str(occ_row.get("unique_id") or ""))
            if occ_row is not None
            else None
        )
        action, conflict = classify_match_action(
            m,
            src_found,
            tgt_found,
            occ_found,
            rename_entity_ids=rename_entity_ids,
            disable_source_entities=disable_source_entities,
        )
        if action == "already_migrated":
            already_migrated.append(str(m["source_entity_id"]))
        elif action == "conflict" and conflict is not None:
            conflicts.append(conflict)
        elif src_row is not None and tgt_row is not None:
            classified.append((m, src_row, tgt_row))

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
        return {
            "applied": False,
            "dry_run": False,
            "already_migrated": bool(already_migrated) and not conflicts,
            "already_migrated_count": len(already_migrated),
            "already_migrated_entities": already_migrated,
            "conflicts": conflicts,
            "backup_id": None,
            "handed_over": [],
            "metadata_copied": [],
            "disabled_entities": [],
            "disabled_entries": [],
            "skipped_cross_domain": skipped,
            "warnings": list(plan.get("warnings") or []),
        }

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

    _atomic_write_json(storage_dir / "core.entity_registry", ent_doc)
    _atomic_write_json(storage_dir / "core.device_registry", dev_doc)
    _atomic_write_json(storage_dir / "core.config_entries", cfg_doc)

    did_mutate = bool(handed_over or disabled_entities or metadata_copied or disabled_entries)
    return {
        "applied": did_mutate,
        "dry_run": False,
        "already_migrated": bool(already_migrated) and not did_mutate and not conflicts,
        "already_migrated_count": len(already_migrated),
        "already_migrated_entities": already_migrated,
        "conflicts": conflicts,
        "backup_id": backup_id,
        "handed_over": handed_over,
        "metadata_copied": metadata_copied,
        "disabled_entities": disabled_entities,
        "disabled_entries": disabled_entries,
        "skipped_cross_domain": skipped,
        "warnings": list(plan.get("warnings") or []),
    }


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

    # Restore target (UniHome) entities first so original source entity_ids are freed
    target_snaps = [s for s in ent_snaps if s.get("platform") == TARGET_DOMAIN]
    source_snaps = [s for s in ent_snaps if s.get("platform") != TARGET_DOMAIN]
    restored_entities: list[str] = []
    conflicts: list[dict[str, Any]] = []

    for s in target_snaps + source_snaps:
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
                    conflicts.append({
                        "reason": "occupied_by_third_party",
                        "entity_id": orig_eid,
                        "expected_platform": s.get("platform"),
                        "expected_unique_id": s.get("unique_id"),
                        "occupant_platform": occ_ident[0],
                        "occupant_unique_id": occ_ident[1],
                    })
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

    _atomic_write_json(storage_dir / "core.entity_registry", ent_doc)
    _atomic_write_json(storage_dir / "core.device_registry", dev_doc)
    _atomic_write_json(storage_dir / "core.config_entries", cfg_doc)

    return {
        "restored": len(conflicts) == 0,
        "partial": bool(conflicts and restored_entities),
        "conflicts": conflicts,
        "backup_id": payload["backup_id"],
        "restored_entities": restored_entities,
        "restored_devices": restored_devices,
        "restored_config_entries": restored_entries,
    }


# ---------------------------------------------------------------------------
# CLI Subcommand Registration & Execution
# ---------------------------------------------------------------------------

def register_parser(subparsers: argparse._SubParsersAction[argparse.ArgumentParser]) -> None:
    """Register ``unihome migrate ...`` subcommands."""
    m = subparsers.add_parser(
        "migrate",
        help="scan, back up, apply, or roll back HA migration to UniHome",
    )
    msub = m.add_subparsers(dest="migrate_cmd", required=True)

    def _add_common(sp: argparse.ArgumentParser) -> None:
        sp.add_argument("--ha-config", required=True, help="Home Assistant config directory path")
        sp.add_argument("--json", action="store_true", help="print raw JSON")

    p_scan = msub.add_parser("scan", help="scan HA .storage and YAML/dashboards offline")
    _add_common(p_scan)
    p_scan.add_argument("--sources", nargs="*", choices=SUPPORTED_SOURCES, help="filter source integrations")

    p_bkp = msub.add_parser("backup", help="create a SHA-256 verified migration backup")
    _add_common(p_bkp)
    p_bkp.add_argument("--sources", nargs="*", choices=SUPPORTED_SOURCES, help="filter source integrations")
    p_bkp.add_argument("--tag", help="optional backup tag")
    p_bkp.add_argument("--out", help="optional destination JSON path to export the backup")

    p_apply = msub.add_parser("apply", help="apply migration handover offline to HA .storage")
    _add_common(p_apply)
    p_apply.add_argument("--sources", nargs="*", choices=SUPPORTED_SOURCES, help="filter source integrations")
    p_apply.add_argument("--dry-run", action="store_true", help="preview changes without writing files")
    p_apply.add_argument("--disable-sources", action="store_true", help="disable source config_entries after handover")
    p_apply.add_argument("--no-disable-entities", action="store_true", help="keep source entities enabled")
    p_apply.add_argument("--no-rename", action="store_true", help="do not rename entity_ids")
    p_apply.add_argument("--no-copy-metadata", action="store_true", help="do not copy name/area/labels/aliases/options")
    p_apply.add_argument("--no-backup", action="store_true", help="skip automatic pre-migration backup")
    p_apply.add_argument("--tag", help="optional backup tag")

    p_res = msub.add_parser("restore", help="lossless rollback from a verified backup")
    _add_common(p_res)
    p_res.add_argument("--backup", required=True, help="backup_id or path to backup JSON")

    p_list = msub.add_parser("backups", help="list available migration backups")
    _add_common(p_list)


def _fmt_scan(plan: Mapping[str, Any]) -> str:
    c = plan.get("counts") or {}
    lines = [
        f"UniHome Migration Scan ({plan.get('config_dir', '')})",
        f"  Devices : {c.get('matched_devices', 0)} / {c.get('source_devices', 0)} matched",
        f"  Entities: {c.get('matched_entities', 0)} exact, "
        f"{c.get('cross_domain', 0)} cross-domain, "
        f"{c.get('unmatched_entities', 0)} unmatched (of {c.get('source_entities', 0)})",
        f"  Refs    : {c.get('references_total', 0)} found "
        f"({c.get('references_preserved', 0)} preserved, {c.get('references_warn', 0)} warnings)",
    ]
    by_src = plan.get("by_source") or {}
    active = [(k, v) for k, v in by_src.items() if v.get("devices") or v.get("entities")]
    if active:
        lines.append("\nSources:")
        for k, v in active:
            lines.append(
                f"  - {k}: {v['matched_devices']}/{v['devices']} devices, "
                f"{v['exact_matches']} exact / {v['cross_domain']} cross / {v['unmatched']} unmatched"
            )
    if plan.get("warnings"):
        lines.append("\nWarnings:")
        for w in plan["warnings"]:
            lines.append(f"  ! {w}")
    return "\n".join(lines)


def _fmt_backups(items: Sequence[Mapping[str, Any]]) -> str:
    if not items:
        return "No migration backups found."
    rows = [("BACKUP_ID", "CREATED_AT", "VALID", "ENTITIES", "TAG", "SHA256")]
    for b in items:
        rows.append((
            str(b.get("backup_id") or ""),
            str(b.get("created_at") or ""),
            "yes" if b.get("valid") else "NO",
            str(b.get("entity_count", 0)),
            str(b.get("tag") or "-"),
            str(b.get("sha256") or "")[:12],
        ))
    widths = [max(len(r[i]) for r in rows) for i in range(6)]
    return "\n".join("  ".join(c.ljust(w) for c, w in zip(r, widths, strict=True)).rstrip() for r in rows)


def run_migrate(args: argparse.Namespace) -> int:
    """Execute ``unihome migrate ...`` and return process exit code."""
    ha_config = Path(args.ha_config)
    if not ha_config.is_dir():
        print(f"error: HA config directory not found: {ha_config}", file=sys.stderr)
        return 2
    sub = args.migrate_cmd
    try:
        if sub == "scan":
            res = offline_scan(ha_config, getattr(args, "sources", None))
            print(json.dumps(res, indent=2, ensure_ascii=False) if args.json else _fmt_scan(res))
            return 0
        if sub == "backup":
            bkp = offline_create_backup(
                ha_config,
                tag=getattr(args, "tag", None),
                sources=getattr(args, "sources", None),
            )
            if getattr(args, "out", None):
                export_backup_file(ha_config, bkp["backup_id"], args.out)
            if args.json:
                print(json.dumps(bkp, indent=2, ensure_ascii=False))
            else:
                print(f"Backup created: {bkp['backup_id']} (sha256={bkp['sha256'][:12]}...)")
            return 0
        if sub == "apply":
            res = offline_apply_migration(
                ha_config,
                backup=not getattr(args, "no_backup", False),
                disable_source_entries=bool(getattr(args, "disable_sources", False)),
                disable_source_entities=not getattr(args, "no_disable_entities", False),
                rename_entity_ids=not getattr(args, "no_rename", False),
                copy_metadata=not getattr(args, "no_copy_metadata", False),
                dry_run=bool(getattr(args, "dry_run", False)),
                tag=getattr(args, "tag", None),
                sources=getattr(args, "sources", None),
            )
            if args.json:
                print(json.dumps(res, indent=2, ensure_ascii=False))
            elif res.get("dry_run"):
                print(f"DRY-RUN: {len(res['entity_handovers'])} handovers, {len(res['skipped_cross_domain'])} cross-domain skipped")
            else:
                print(
                    f"Applied migration: {len(res['handed_over'])} handed over, "
                    f"backup={res.get('backup_id') or 'none'}"
                )
            return 0
        if sub == "restore":
            res = offline_restore_backup(ha_config, args.backup)
            if args.json:
                print(json.dumps(res, indent=2, ensure_ascii=False))
            else:
                print(
                    f"Restored backup {res['backup_id']}: "
                    f"{len(res['restored_entities'])} entities, "
                    f"{len(res['restored_config_entries'])} config entries"
                )
            return 0
        if sub == "backups":
            items = list_backup_files(ha_config)
            print(json.dumps(items, indent=2, ensure_ascii=False) if args.json else _fmt_backups(items))
            return 0
    except MigrationIntegrityError as exc:
        print(f"error: integrity check failed: {exc}", file=sys.stderr)
        return 1
    except (MigrationError, FileNotFoundError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 1
    return 2
