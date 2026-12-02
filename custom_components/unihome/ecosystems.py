"""Multi-ecosystem & zero-overhead protocol hub aggregator for UniHome."""

from __future__ import annotations

import asyncio
import contextlib
import ipaddress
import json
import re
import time
from collections.abc import Iterable, Mapping
from typing import Any
from urllib.parse import urlsplit

from unihome.platforms.esphome import (
    EspHomeManager,
    EspHomeNodeSpec,
    get_esphome_versions,
    is_fake_ip,
    merge_esphome_specs,
    scan_yaml_dir,
)

from .aqara import hub_rows, known_hubs
from .redact import MASK

ECOSYSTEM_DOMAINS: dict[str, tuple[str, str]] = {
    "esphome": ("esphome", "ESPHome"),
    "bthome": ("ble", "BTHome"),
    "xiaomi_ble": ("ble", "Xiaomi BLE"),
    "switchbot": ("ble", "SwitchBot"),
    "govee_ble": ("ble", "Govee BLE"),
    "inkbird": ("ble", "Inkbird"),
    "ruuvitag_ble": ("ble", "RuuviTag"),
    "haier": ("appliances", "Haier"),
    "homeconnect_ws": ("appliances", "Bosch / Home Connect"),
    "home_connect": ("appliances", "Bosch / Home Connect"),
    "smartthings": ("appliances", "Samsung SmartThings"),
    "aqara_gateway": ("cameras", "Aqara"),
    "homekit_controller": ("cameras", "HomeKit"),
    "homekit": ("cameras", "HomeKit"),
    "onvif": ("cameras", "ONVIF"),
    "generic": ("cameras", "Generic Camera"),
    "frigate": ("cameras", "Frigate"),
    "reolink": ("cameras", "Reolink"),
    "camera": ("cameras", "Camera"),
}

_CAMERA_BRANDS: dict[str, str] = {
    "aqara_gateway": "Aqara",
    "homekit_controller": "HomeKit",
    "homekit": "HomeKit",
    "onvif": "ONVIF",
    "generic": "Generic Camera",
    "frigate": "Frigate",
    "reolink": "Reolink",
    "camera": "Camera",
}

PROTOCOL_IDS: tuple[str, ...] = (
    "thread",
    "zigbee",
    "aqara",
    "matter",
    "homekit",
    "ble",
    "lan_iot",
)

PROTOCOL_DEFAULTS: dict[str, dict[str, Any]] = {
    "thread": {"enabled": True, "otbr_url": "", "dataset_name": ""},
    "zigbee": {"enabled": True, "backend": "auto", "z2m_url": "", "mqtt_topic": "zigbee2mqtt"},
    "aqara": {"enabled": "auto", "hosts": [], "has_password": False},
    "matter": {"enabled": True, "server_url": ""},
    "homekit": {"enabled": True, "include_bridges": True},
    "ble": {"enabled": True},
    "lan_iot": {"enabled": True, "mqtt_host": "", "mqtt_port": 1883},
}

PROTOCOL_ENTRY_DOMAINS: dict[str, str] = {
    "thread": "thread",
    "otbr": "thread",
    "zha": "zigbee",
    "deconz": "zigbee",
    "zigbee2mqtt": "zigbee",
    "aqara_gateway": "aqara",
    "aqara": "aqara",
    "matter": "matter",
    "homekit_controller": "homekit",
    "homekit": "homekit",
    "bthome": "ble",
    "xiaomi_ble": "ble",
    "switchbot": "ble",
    "govee_ble": "ble",
    "inkbird": "ble",
    "ruuvitag_ble": "ble",
    "bluetooth": "ble",
    "mqtt": "lan_iot",
    "hue": "lan_iot",
    "shelly": "lan_iot",
    "wled": "lan_iot",
    "tuya": "lan_iot",
    "localtuya": "lan_iot",
    "tuya_local": "lan_iot",
    "knx": "lan_iot",
    "modbus": "lan_iot",
    "yeelight": "lan_iot",
    "sonos": "lan_iot",
    "dlna_dmr": "lan_iot",
    "apple_tv": "lan_iot",
    "cast": "lan_iot",
}

_DOMAIN_LABELS: dict[str, str] = {
    "thread": "Thread",
    "otbr": "OpenThread BR",
    "zha": "ZHA",
    "deconz": "deCONZ",
    "zigbee2mqtt": "Zigbee2MQTT",
    "aqara_gateway": "Aqara Gateway",
    "aqara": "Aqara LAN",
    "matter": "Matter",
    "homekit_controller": "HomeKit",
    "homekit": "HomeKit Bridge",
    "bthome": "BTHome",
    "xiaomi_ble": "Xiaomi BLE",
    "switchbot": "SwitchBot",
    "govee_ble": "Govee BLE",
    "inkbird": "Inkbird",
    "ruuvitag_ble": "RuuviTag",
    "bluetooth": "Bluetooth",
    "mqtt": "MQTT",
    "hue": "Philips Hue",
    "shelly": "Shelly",
    "wled": "WLED",
    "tuya": "Tuya",
    "localtuya": "LocalTuya",
    "tuya_local": "Tuya Local",
    "knx": "KNX",
    "modbus": "Modbus",
    "yeelight": "Yeelight",
    "sonos": "Sonos",
    "dlna_dmr": "DLNA",
    "apple_tv": "Apple TV",
    "cast": "Google Cast",
}

_ZIGBEE_BACKENDS = frozenset({"auto", "zha", "zigbee2mqtt", "deconz"})
_HOSTNAME_RE = re.compile(
    r"^(?=.{1,253}$)[A-Za-z0-9](?:[A-Za-z0-9-]{0,61}[A-Za-z0-9])?(?:\.[A-Za-z0-9](?:[A-Za-z0-9-]{0,61}[A-Za-z0-9])?)*\.?$"
)
_MAX_PROTO_DEVICES = 24
_PROBE_TIMEOUT_S = 2.5


def _iter_pairs(items: Any) -> Iterable[tuple[Any, Any]]:
    """Yield (first, second) safely for 2- or 3-tuples in HA device registries."""
    for item in items or ():
        if isinstance(item, (tuple, list)) and len(item) >= 2:
            yield item[0], item[1]


def _tri_name(val: Any) -> str:
    if val is True or val == "on":
        return "on"
    if val is False or val == "off":
        return "off"
    return "auto"


def _tri_value(val: Any) -> bool | None:
    if val is True or val == "on":
        return True
    if val is False or val == "off":
        return False
    return None


def _clean_host(raw: Any, label: str = "host") -> str:
    host = str(raw or "").strip()
    if not host:
        return ""
    if any(ch.isspace() for ch in host) or len(host) > 253:
        raise ValueError(f"invalid {label}")
    if is_fake_ip(host):
        raise ValueError(f"fake IP rejected for {label}")
    try:
        ipaddress.ip_address(host)
        return host
    except ValueError:
        if _HOSTNAME_RE.match(host):
            return host
    raise ValueError(f"invalid {label}")


def _clean_url(raw: Any, schemes: tuple[str, ...], label: str) -> str:
    url = str(raw or "").strip()
    if not url:
        return ""
    parsed = urlsplit(url)
    if parsed.scheme.lower() not in schemes or not parsed.hostname:
        raise ValueError(f"invalid {label}")
    if is_fake_ip(parsed.hostname):
        raise ValueError(f"fake IP rejected for {label}")
    if parsed.port is not None and not (1 <= parsed.port <= 65535):
        raise ValueError(f"invalid {label} port")
    return url.rstrip("/")


def normalize_ecosystems_config(options: Mapping[str, Any] | None) -> dict[str, dict[str, Any]]:
    """Return normalized, redacted configuration for every supported protocol."""
    opts = options or {}
    eco = opts.get("ecosystems") if isinstance(opts.get("ecosystems"), Mapping) else {}
    aq = opts.get("aqara") if isinstance(opts.get("aqara"), Mapping) else {}

    t_raw = eco.get("thread") if isinstance(eco.get("thread"), Mapping) else {}
    z_raw = eco.get("zigbee") if isinstance(eco.get("zigbee"), Mapping) else {}
    m_raw = eco.get("matter") if isinstance(eco.get("matter"), Mapping) else {}
    h_raw = eco.get("homekit") if isinstance(eco.get("homekit"), Mapping) else {}
    b_raw = eco.get("ble") if isinstance(eco.get("ble"), Mapping) else {}
    l_raw = eco.get("lan_iot") if isinstance(eco.get("lan_iot"), Mapping) else {}

    backend = str(z_raw.get("backend") or "auto").strip().lower()
    if backend not in _ZIGBEE_BACKENDS:
        backend = "auto"

    try:
        mqtt_port = max(1, min(65535, int(l_raw.get("mqtt_port") or 1883)))
    except (TypeError, ValueError):
        mqtt_port = 1883

    return {
        "thread": {
            "enabled": bool(t_raw.get("enabled", True)),
            "otbr_url": str(t_raw.get("otbr_url") or ""),
            "dataset_name": str(t_raw.get("dataset_name") or ""),
        },
        "zigbee": {
            "enabled": bool(z_raw.get("enabled", True)),
            "backend": backend,
            "z2m_url": str(z_raw.get("z2m_url") or ""),
            "mqtt_topic": str(z_raw.get("mqtt_topic") or "zigbee2mqtt"),
        },
        "aqara": {
            "enabled": _tri_name(aq.get("enabled")),
            "hosts": [str(h).strip() for h in (aq.get("hosts") or []) if str(h).strip()],
            "has_password": bool(aq.get("lan_password")),
        },
        "matter": {
            "enabled": bool(m_raw.get("enabled", True)),
            "server_url": str(m_raw.get("server_url") or ""),
        },
        "homekit": {
            "enabled": bool(h_raw.get("enabled", True)),
            "include_bridges": bool(h_raw.get("include_bridges", True)),
        },
        "ble": {
            "enabled": bool(b_raw.get("enabled", True)),
        },
        "lan_iot": {
            "enabled": bool(l_raw.get("enabled", True)),
            "mqtt_host": str(l_raw.get("mqtt_host") or ""),
            "mqtt_port": mqtt_port,
        },
    }


def validate_protocol_config(
    protocol: str,
    raw: Mapping[str, Any] | None,
    cur_options: Mapping[str, Any] | None = None,
) -> dict[str, Any]:
    """Validate and sanitize configuration for non-Aqara ecosystem protocols."""
    if protocol not in PROTOCOL_IDS or protocol == "aqara":
        raise ValueError(f"unsupported protocol {protocol!r}")
    cur = normalize_ecosystems_config(cur_options).get(protocol, {})
    inp = dict(cur)
    if isinstance(raw, Mapping):
        inp.update(raw)

    enabled = bool(inp.get("enabled", True))
    if protocol == "thread":
        return {
            "enabled": enabled,
            "otbr_url": _clean_url(inp.get("otbr_url"), ("http", "https"), "otbr_url"),
            "dataset_name": str(inp.get("dataset_name") or "").strip()[:64],
        }
    if protocol == "zigbee":
        backend = str(inp.get("backend") or "auto").strip().lower()
        if backend not in _ZIGBEE_BACKENDS:
            raise ValueError("invalid zigbee backend")
        topic = str(inp.get("mqtt_topic") or "zigbee2mqtt").strip()
        if not topic or len(topic) > 64 or any(ch.isspace() for ch in topic):
            raise ValueError("invalid mqtt_topic")
        return {
            "enabled": enabled,
            "backend": backend,
            "z2m_url": _clean_url(inp.get("z2m_url"), ("http", "https"), "z2m_url"),
            "mqtt_topic": topic,
        }
    if protocol == "matter":
        return {
            "enabled": enabled,
            "server_url": _clean_url(inp.get("server_url"), ("ws", "wss", "http", "https"), "server_url"),
        }
    if protocol == "homekit":
        return {
            "enabled": enabled,
            "include_bridges": bool(inp.get("include_bridges", True)),
        }
    if protocol == "ble":
        return {"enabled": enabled}
    # lan_iot
    try:
        port = int(inp.get("mqtt_port") if inp.get("mqtt_port") not in (None, "") else 1883)
    except (TypeError, ValueError) as exc:
        raise ValueError("invalid mqtt_port") from exc
    if not (1 <= port <= 65535):
        raise ValueError("invalid mqtt_port")
    return {
        "enabled": enabled,
        "mqtt_host": _clean_host(inp.get("mqtt_host"), "mqtt_host"),
        "mqtt_port": port,
    }


def apply_aqara_update(
    cur_aqara: Mapping[str, Any] | None,
    raw: Mapping[str, Any] | None,
    *,
    enabled_override: Any = None,
    has_enabled_override: bool = False,
) -> dict[str, Any]:
    """Validate and merge Aqara options into ``options['aqara']`` without leaking secrets."""
    cur = dict(cur_aqara or {})
    inp = dict(raw or {})
    if has_enabled_override:
        next_enabled = _tri_value(enabled_override)
    elif "enabled" in inp:
        next_enabled = _tri_value(inp["enabled"])
    else:
        next_enabled = cur.get("enabled")

    if "hosts" in inp:
        raw_hosts = inp["hosts"]
        if isinstance(raw_hosts, str):
            parts = re.split(r"[\s,;]+", raw_hosts.strip())
        elif isinstance(raw_hosts, list):
            parts = [str(x).strip() for x in raw_hosts]
        else:
            raise ValueError("invalid aqara hosts")
        seen: list[str] = []
        for item in parts:
            if not item:
                continue
            host = _clean_host(item, "aqara host")
            if host and host not in seen:
                seen.append(host)
            if len(seen) >= 32:
                break
        next_hosts = seen
    else:
        next_hosts = [str(x).strip() for x in (cur.get("hosts") or []) if str(x).strip()]

    if "lan_password" in inp:
        pw = str(inp.get("lan_password") or "")
        if pw == MASK or (not pw and bool(inp.get("keep_password", True))):
            next_pw = str(cur.get("lan_password") or "")
        else:
            next_pw = pw
    else:
        next_pw = str(cur.get("lan_password") or "")

    return {
        "enabled": next_enabled,
        "hosts": next_hosts,
        "lan_password": next_pw,
    }


def sync_esphome_specs(
    hass: Any,
    manager: EspHomeManager,
    yaml_dir: str = "",
    *,
    yaml_specs: Iterable[EspHomeNodeSpec] | None = None,
    options: dict[str, Any] | None = None,
) -> list[EspHomeNodeSpec]:
    """Merge HA ESPHome config/unihome nodes with local YAML specs and update *manager*."""
    specs_list = list(scan_yaml_dir(yaml_dir) if yaml_specs is None else yaml_specs)
    opts = dict(options or {})
    if not opts and hass is not None:
        try:
            u_entries = hass.config_entries.async_entries("unihome")
            if u_entries:
                opts = dict(getattr(u_entries[0], "options", {}) or {})
        except Exception:
            pass

    merged_list = merge_esphome_specs(opts, specs_list)
    by_id: dict[str, EspHomeNodeSpec] = {s.node_id: s for s in merged_list}

    if hass is not None:
        try:
            entries = hass.config_entries.async_entries("esphome")
        except Exception:
            entries = ()
        for entry in entries:
            if getattr(entry, "source", None) == "ignore" or getattr(entry, "disabled_by", None) is not None:
                continue
            data = getattr(entry, "data", {}) or {}
            host = str(data.get("host") or "").strip()
            port = int(data.get("port") or 6053)
            noise_psk = data.get("noise_psk") or None
            password = str(data.get("password") or "")
            raw_name = str(data.get("device_name") or getattr(entry, "title", "") or "")
            node_id = _match_spec_id(by_id, raw_name, host) or (raw_name or getattr(entry, "entry_id", ""))
            existing = by_id.get(node_id)
            if existing is not None:
                if host:
                    existing.host = host
                existing.port = port
                if noise_psk:
                    existing.noise_psk = str(noise_psk)
                if password:
                    existing.password = password
                existing.ha_entry_id = str(getattr(entry, "entry_id", "") or "")
            elif node_id and host:
                by_id[node_id] = EspHomeNodeSpec(
                    node_id=node_id,
                    name=node_id,
                    friendly_name=str(getattr(entry, "title", "") or node_id),
                    host=host,
                    port=port,
                    noise_psk=str(noise_psk) if noise_psk else None,
                    password=password,
                    ha_entry_id=str(getattr(entry, "entry_id", "") or ""),
                )

    specs = sorted(by_id.values(), key=lambda s: s.friendly_name or s.node_id)
    manager.set_specs(specs)
    return specs


def _match_spec_id(by_id: dict[str, EspHomeNodeSpec], title: str, host: str) -> str | None:
    norm_title = title.strip().lower().replace("_", "-")
    for node_id, spec in by_id.items():
        if node_id.lower().replace("_", "-") == norm_title:
            return node_id
        if spec.friendly_name and spec.friendly_name == title:
            return node_id
        if host and spec.host == host:
            return node_id
    return None


def _entity_entry_to_summary(hass: Any, ent: Any) -> dict[str, Any]:
    state_obj = hass.states.get(ent.entity_id) if getattr(hass, "states", None) is not None else None
    attrs = getattr(state_obj, "attributes", None) or {}
    sf = attrs.get("supported_features") if state_obj is not None else None
    if sf is None:
        sf = getattr(ent, "supported_features", 0)
    return {
        "entity_id": ent.entity_id,
        "name": getattr(ent, "name", None) or getattr(ent, "original_name", None) or attrs.get("friendly_name") or ent.entity_id,
        "domain": getattr(ent, "domain", None) or str(ent.entity_id).split(".", 1)[0],
        "state": state_obj.state if state_obj is not None else "unavailable",
        "unit": attrs.get("unit_of_measurement") or "",
        "supported_features": int(sf or 0),
    }


def _entity_summary(hass: Any, dev_id: str) -> list[dict[str, Any]]:
    try:
        from homeassistant.helpers import entity_registry as er
    except Exception:
        return []
    reg = er.async_get(hass)
    entries = er.async_entries_for_device(reg, dev_id)
    out: list[dict[str, Any]] = []
    for ent in entries:
        if getattr(ent, "disabled_by", None) is not None:
            continue
        out.append(_entity_entry_to_summary(hass, ent))
    return out


def _is_z2m_device(dev: Any, mqtt_topic: str) -> bool:
    topic = mqtt_topic.strip().lower()
    for ns, ident in _iter_pairs(getattr(dev, "identifiers", ())):
        if str(ns) == "mqtt":
            low = str(ident).lower()
            if "zigbee2mqtt" in low or (topic and (low.startswith(f"{topic}_") or low.startswith(f"{topic}/"))):
                return True
    for field in (
        getattr(dev, "manufacturer", ""),
        getattr(dev, "model", ""),
        getattr(dev, "configuration_url", ""),
    ):
        if "zigbee2mqtt" in str(field or "").lower():
            return True
    return False


def _dev_mac(dev: Any) -> str:
    for ns, ident in _iter_pairs(getattr(dev, "identifiers", ())):
        if ns == "unihome" and str(ident).startswith("esphome:"):
            return str(ident).split(":", 1)[1].strip().upper()
    for c_kind, c_val in _iter_pairs(getattr(dev, "connections", ())):
        if c_kind == "mac" and c_val:
            return str(c_val).strip().upper()
    return ""


def _dev_record(
    dev: Any,
    *,
    brand: str,
    domain: str,
    dev_mac: str,
    ents: list[dict[str, Any]],
) -> dict[str, Any]:
    return {
        "id": dev.id,
        "name": dev.name_by_user or dev.name or dev.model or dev.id,
        "mac": dev_mac,
        "brand": brand,
        "domain": domain,
        "manufacturer": dev.manufacturer or "",
        "model": dev.model or "",
        "sw_version": dev.sw_version or "",
        "entities": ents[:16],
        "entity_count": len(ents),
    }


def _deviceless_cam_record(eid: str, row: dict[str, Any], dom: str, brand: str) -> dict[str, Any]:
    return {
        "id": eid,
        "device_id": "",
        "entity_id": eid,
        "name": row["name"],
        "mac": "",
        "brand": brand,
        "domain": dom,
        "manufacturer": "",
        "model": "",
        "sw_version": "",
        "state": row["state"],
        "supported_features": row["supported_features"],
        "streams": [row],
        "entities": [row],
        "entity_count": 1,
        "subdevices": [],
    }


def _collect_ha_ecosystem_data(
    hass: Any,
    eco_cfg: Mapping[str, Mapping[str, Any]] | None = None,
) -> dict[str, Any]:
    """Single O(N) pass over HA config entries + device registry without network I/O."""
    groups: dict[str, list[dict[str, Any]]] = {"esphome": [], "ble": [], "appliances": [], "cameras": []}
    ha_entries: dict[str, list[dict[str, Any]]] = {p: [] for p in PROTOCOL_IDS}
    proto_devices: dict[str, list[dict[str, Any]]] = {p: [] for p in PROTOCOL_IDS}
    hints: dict[str, dict[str, Any]] = {p: {} for p in PROTOCOL_IDS}
    cfg = eco_cfg or {}

    if hass is None or not hasattr(hass, "data"):
        return {"groups": groups, "ha_entries": ha_entries, "proto_devices": proto_devices, "hints": hints}

    def _proto_enabled(pid: str) -> bool:
        val = (cfg.get(pid) or {}).get("enabled", True)
        if pid == "aqara":
            return _tri_name(val) != "off"
        return bool(val)

    entry_domain: dict[str, str] = {}
    for entry in hass.config_entries.async_entries():
        if getattr(entry, "source", None) == "ignore" or getattr(entry, "disabled_by", None) is not None:
            continue
        dom = str(getattr(entry, "domain", "") or "")
        eid = str(getattr(entry, "entry_id", "") or "")
        if eid:
            entry_domain[eid] = dom
        pid = PROTOCOL_ENTRY_DOMAINS.get(dom)
        if not pid:
            continue
        title = str(getattr(entry, "title", "") or _DOMAIN_LABELS.get(dom, dom))
        ha_entries[pid].append({
            "entry_id": eid,
            "domain": dom,
            "title": title,
            "label": _DOMAIN_LABELS.get(dom, dom),
        })
        edata = getattr(entry, "data", None)
        if isinstance(edata, Mapping):
            if pid == "thread" and dom == "otbr" and edata.get("url") and not hints["thread"].get("otbr_url"):
                hints["thread"]["otbr_url"] = str(edata["url"]).rstrip("/")
            elif pid == "matter" and edata.get("url") and not hints["matter"].get("server_url"):
                hints["matter"]["server_url"] = str(edata["url"]).rstrip("/")
            elif pid == "lan_iot" and dom == "mqtt" and edata.get("broker") and not hints["lan_iot"].get("mqtt_host"):
                hints["lan_iot"]["mqtt_host"] = str(edata["broker"]).strip()
                if edata.get("port"):
                    with contextlib.suppress(TypeError, ValueError):
                        hints["lan_iot"]["mqtt_port"] = int(edata["port"])

    er_cams_by_dev: dict[str, list[Any]] = {}
    er_ents_by_dev: dict[str, list[Any]] = {}
    has_er_index = False
    deviceless_cams: list[Any] = []
    disabled_cam_eids: set[str] = set()
    try:
        from homeassistant.helpers import entity_registry as er

        reg = er.async_get(hass)
        raw_entities = getattr(reg, "entities", None) or {}
        iter_ents = raw_entities.values() if isinstance(raw_entities, Mapping) else raw_entities
        for ent in iter_ents:
            has_er_index = True
            eid = str(getattr(ent, "entity_id", "") or "")
            dom = str(getattr(ent, "domain", "") or (eid.split(".", 1)[0] if "." in eid else ""))
            dev_id = getattr(ent, "device_id", None)
            disabled = getattr(ent, "disabled_by", None) is not None
            if not disabled and dev_id:
                er_ents_by_dev.setdefault(str(dev_id), []).append(ent)
            if dom != "camera" or not eid:
                continue
            if disabled:
                disabled_cam_eids.add(eid)
                continue
            if dev_id:
                er_cams_by_dev.setdefault(str(dev_id), []).append(ent)
            else:
                deviceless_cams.append(ent)
    except Exception:
        pass

    dev_reg = None
    try:
        from homeassistant.helpers import device_registry as dr

        dev_reg = dr.async_get(hass)
    except Exception:
        dev_reg = None

    z2m_topic = str((cfg.get("zigbee") or {}).get("mqtt_topic") or "zigbee2mqtt")
    hk_include_bridges = bool((cfg.get("homekit") or {}).get("include_bridges", True))

    children_by_parent: dict[str, list[Any]] = {}
    if dev_reg is not None:
        for dev in dev_reg.devices.values():
            if getattr(dev, "disabled_by", None) is not None:
                continue
            parent_id = getattr(dev, "via_device_id", None)
            if parent_id:
                children_by_parent.setdefault(str(parent_id), []).append(dev)

    ents_by_dev: dict[str, list[dict[str, Any]]] = {}
    seen_cam_eids: set[str] = set(disabled_cam_eids)

    def _get_dev_ents(dev_id: str) -> list[dict[str, Any]]:
        cached = ents_by_dev.get(dev_id)
        if cached is not None:
            return cached
        if has_er_index:
            out_ents = [_entity_entry_to_summary(hass, ent) for ent in er_ents_by_dev.get(dev_id, ())]
        else:
            out_ents = _entity_summary(hass, dev_id)
            if not out_ents and dev_id in er_cams_by_dev:
                out_ents = [_entity_entry_to_summary(hass, ent) for ent in er_cams_by_dev[dev_id]]
        ents_by_dev[dev_id] = out_ents
        return out_ents

    for dev in (dev_reg.devices.values() if dev_reg is not None else ()):
        if getattr(dev, "disabled_by", None) is not None:
            continue
        domains = [entry_domain.get(eid, "") for eid in (getattr(dev, "config_entries", None) or ()) if entry_domain.get(eid, "")]

        # 1) Legacy ECOSYSTEM_DOMAINS classification
        matched_cat = ""
        matched_dom = ""
        matched_label = ""
        if any(ns == "unihome" and str(ident).startswith("esphome:") for ns, ident in _iter_pairs(getattr(dev, "identifiers", ()))):
            matched_cat, matched_label, matched_dom = "esphome", "ESPHome", "esphome"
        else:
            for dom in domains:
                if dom in ECOSYSTEM_DOMAINS:
                    matched_cat, matched_label = ECOSYSTEM_DOMAINS[dom]
                    matched_dom = dom
                    break

        # 2) Unified Protocol Hub classification (only if protocol is enabled)
        proto_pid = ""
        proto_dom = ""
        proto_label = ""
        for dom in domains:
            cand = PROTOCOL_ENTRY_DOMAINS.get(dom)
            if not cand:
                continue
            if dom == "mqtt" and _is_z2m_device(dev, z2m_topic):
                cand = "zigbee"
                label = "Zigbee2MQTT"
            elif cand == "homekit" and dom == "homekit" and not hk_include_bridges:
                continue
            else:
                label = _DOMAIN_LABELS.get(dom, dom)
            if _proto_enabled(cand):
                proto_pid, proto_dom, proto_label = cand, dom, label
                break

        has_er_cam = dev.id in er_cams_by_dev
        if not matched_cat and not proto_pid and not has_er_cam:
            continue

        # Fetch entity summary AT MOST ONCE per matched device.
        ents = _get_dev_ents(dev.id)
        dev_mac = _dev_mac(dev)

        cam_ents = [e for e in ents if e.get("domain") == "camera"]
        if cam_ents:
            first_er_cam = er_cams_by_dev.get(dev.id, [None])[0]
            cam_dom = (
                str(getattr(first_er_cam, "platform", "") or "")
                or matched_dom
                or (domains[0] if domains else "")
                or "camera"
            )
            cam_brand = (
                _CAMERA_BRANDS.get(cam_dom)
                or _DOMAIN_LABELS.get(cam_dom)
                or (dev.manufacturer or cam_dom.replace("_", " ").title())
            )
            subdevices: list[dict[str, Any]] = []
            for child in children_by_parent.get(dev.id, []):
                c_ents = _get_dev_ents(child.id)
                subdevices.append({
                    "id": child.id,
                    "name": getattr(child, "name_by_user", None) or getattr(child, "name", None) or getattr(child, "model", None) or child.id,
                    "manufacturer": getattr(child, "manufacturer", None) or "",
                    "model": getattr(child, "model", None) or "",
                    "entity_count": len(c_ents),
                    "entities": c_ents[:8],
                })
            cam_rec = _dev_record(dev, brand=cam_brand, domain=cam_dom, dev_mac=dev_mac, ents=ents)
            primary = cam_ents[0]
            cam_rec.update({
                "device_id": dev.id,
                "entity_id": primary["entity_id"],
                "state": primary.get("state", "unavailable"),
                "supported_features": int(primary.get("supported_features", 0) or 0),
                "streams": list(cam_ents),
                "subdevices": subdevices,
            })
            groups["cameras"].append(cam_rec)
            seen_cam_eids.update(e["entity_id"] for e in cam_ents)

        if matched_cat and matched_cat != "cameras":
            groups[matched_cat].append(
                _dev_record(dev, brand=matched_label, domain=matched_dom, dev_mac=dev_mac, ents=ents)
            )

        if proto_pid:
            if proto_pid == "ble" and matched_cat == "ble" and groups["ble"]:
                # Reuse the already-constructed record for BLE without duplicating dict work.
                proto_devices["ble"].append(groups["ble"][-1])
            else:
                proto_devices[proto_pid].append(
                    _dev_record(dev, brand=proto_label, domain=proto_dom, dev_mac=dev_mac, ents=ents)
                )

    # Device-less camera.* entities from entity registry
    for ent in deviceless_cams:
        eid = str(ent.entity_id)
        if eid in seen_cam_eids:
            continue
        seen_cam_eids.add(eid)
        row = _entity_entry_to_summary(hass, ent)
        dom = str(getattr(ent, "platform", "") or entry_domain.get(str(getattr(ent, "config_entry_id", "") or ""), "") or "camera")
        brand = _CAMERA_BRANDS.get(dom) or _DOMAIN_LABELS.get(dom) or dom.replace("_", " ").title()
        groups["cameras"].append(_deviceless_cam_record(eid, row, dom, brand))

    # Fallback: camera.* entities present in hass.states but missing from entity_registry
    states_mgr = getattr(hass, "states", None)
    async_all = getattr(states_mgr, "async_all", None) if states_mgr is not None else None
    if callable(async_all):
        try:
            state_objs = async_all("camera")
        except TypeError:
            state_objs = async_all()
        for state_obj in state_objs or ():
            eid = str(getattr(state_obj, "entity_id", "") or "")
            if not eid.startswith("camera.") or eid in seen_cam_eids:
                continue
            seen_cam_eids.add(eid)
            attrs = getattr(state_obj, "attributes", None) or {}
            sf = int(attrs.get("supported_features") or 0)
            nm = str(attrs.get("friendly_name") or getattr(state_obj, "name", None) or eid)
            st = str(getattr(state_obj, "state", None) or "unavailable")
            row = {
                "entity_id": eid,
                "name": nm,
                "domain": "camera",
                "state": st,
                "unit": "",
                "supported_features": sf,
            }
            groups["cameras"].append(_deviceless_cam_record(eid, row, "camera", "Camera"))

    return {"groups": groups, "ha_entries": ha_entries, "proto_devices": proto_devices, "hints": hints}


def redact_haier_devices(devices: list[dict[str, Any]] | None) -> list[dict[str, Any]]:
    """Return configured Haier LAN devices with key replaced by ``has_key``."""
    out: list[dict[str, Any]] = []
    for d in devices or []:
        if not isinstance(d, dict):
            continue
        out.append({
            "host": str(d.get("host") or ""),
            "port": int(d.get("port") or 56800),
            "mac": str(d.get("mac") or ""),
            "model": str(d.get("model") or "LHPA200-1.0HU1"),
            "name": str(d.get("name") or ""),
            "enabled": bool(d.get("enabled", True)),
            "has_key": bool(d.get("key")),
        })
    return out


def is_esphome_enabled(options: dict[str, Any] | None) -> bool:
    """Return True unless the user explicitly disabled built-in ESPHome."""
    return bool(((options or {}).get("esphome") or {}).get("enabled", True))


def build_ecosystems_payload(
    hass: Any,
    esphome_manager: EspHomeManager,
    options: dict[str, Any] | None = None,
    *,
    yaml_specs: Iterable[EspHomeNodeSpec] | None = None,
    versions: dict[str, Any] | None = None,
    built_platforms: Iterable[Mapping[str, Any]] | None = None,
) -> dict[str, Any]:
    """Assemble full UniHome Ecosystems payload (ESPHome + Protocol Hub + HA devices)."""
    esp_cfg = (options or {}).get("esphome") or {}
    haier_cfg = (options or {}).get("haier") or {}
    yaml_dir = str(esp_cfg.get("yaml_dir") or "")
    enabled = is_esphome_enabled(options)
    eco_cfg = normalize_ecosystems_config(options)
    collected = _collect_ha_ecosystem_data(hass, eco_cfg)
    ha_groups = collected["groups"]
    ha_entries = collected["ha_entries"]
    proto_devices = collected["proto_devices"]
    hints = collected["hints"]

    nodes: list[dict[str, Any]] = []
    if enabled:
        sync_esphome_specs(hass, esphome_manager, yaml_dir=yaml_dir, yaml_specs=yaml_specs, options=options)
        ha_esp_by_mac = {d["mac"].upper(): d for d in ha_groups["esphome"] if d.get("mac")}
        ha_esp_by_name = {d["name"].lower(): d for d in ha_groups["esphome"]}
        nodes = esphome_manager.snapshot_all()
        for node in nodes:
            matched = (
                ha_esp_by_mac.get((node.get("mac") or "").upper())
                or ha_esp_by_name.get((node["friendly_name"] or "").lower())
                or ha_esp_by_name.get((node["name"] or "").lower())
            )
            if matched is not None:
                node["ha_entities"] = matched["entities"]
                node["ha_entity_count"] = matched["entity_count"]
            else:
                node["ha_entities"] = []
                node["ha_entity_count"] = 0

    aq_hubs = hub_rows(options or {}, [dict(b) for b in (built_platforms or ())])
    protocols: dict[str, dict[str, Any]] = {}
    for pid in PROTOCOL_IDS:
        devs = proto_devices[pid]
        ents = ha_entries[pid]
        is_on = (eco_cfg[pid]["enabled"] != "off") if pid == "aqara" else bool(eco_cfg[pid]["enabled"])
        detected = bool(ents or devs or (pid == "aqara" and aq_hubs))
        rec: dict[str, Any] = {
            "id": pid,
            "enabled": is_on,
            "ha_detected": detected,
            "ha_entries": ents,
            "config": eco_cfg[pid],
            "hints": hints[pid],
            "devices": devs[:_MAX_PROTO_DEVICES],
            "device_count": len(devs),
        }
        if pid == "aqara":
            rec["hubs"] = aq_hubs
        protocols[pid] = rec

    haier_lan = redact_haier_devices(haier_cfg.get("devices"))
    return {
        "esphome": {
            "enabled": enabled,
            "yaml_dir": yaml_dir,
            "persistent": esphome_manager.persistent,
            "idle_ttl_s": esphome_manager.idle_ttl_s,
            "versions": dict(versions or {}) if enabled else {},
            "nodes": nodes,
        },
        "protocols": protocols,
        "appliances": ha_groups["appliances"],
        "ble": ha_groups["ble"],
        "haier_lan": haier_lan,
        "cameras": ha_groups["cameras"],
        "counts": {
            "esphome": len(nodes),
            "esphome_connected": sum(1 for n in nodes if n["connected"]),
            "appliances": len(ha_groups["appliances"]),
            "ble": len(ha_groups["ble"]),
            "haier_lan": len(haier_lan),
            "cameras": len(ha_groups["cameras"]),
            "thread": len(proto_devices["thread"]),
            "zigbee": len(proto_devices["zigbee"]),
            "aqara": len(proto_devices["aqara"]) or len(aq_hubs),
            "matter": len(proto_devices["matter"]),
            "homekit": len(proto_devices["homekit"]),
            "lan_iot": len(proto_devices["lan_iot"]),
        },
    }


async def _tcp_probe(host: str, port: int, timeout: float = _PROBE_TIMEOUT_S) -> tuple[bool, float, str]:
    _clean_host(host, "probe host")
    t0 = time.monotonic()
    writer: asyncio.StreamWriter | None = None
    try:
        _, writer = await asyncio.wait_for(asyncio.open_connection(host, port), timeout=timeout)
        rtt = round((time.monotonic() - t0) * 1000.0, 1)
        return True, rtt, ""
    except Exception as exc:
        return False, round((time.monotonic() - t0) * 1000.0, 1), str(exc) or type(exc).__name__
    finally:
        if writer is not None:
            writer.close()
            with contextlib.suppress(Exception):
                await asyncio.wait_for(writer.wait_closed(), timeout=0.5)


async def _http_get_probe(url: str, path_suffix: str = "", timeout: float = _PROBE_TIMEOUT_S) -> dict[str, Any]:
    parsed = urlsplit(url.strip())
    scheme = parsed.scheme.lower()
    host = _clean_host(parsed.hostname, "probe url host")
    port = parsed.port or (443 if scheme == "https" else 80)
    base_path = parsed.path.rstrip("/")
    path = f"{base_path}{path_suffix}" or "/"
    if parsed.query and not path_suffix:
        path = f"{path}?{parsed.query}"
    host_hdr = f"{host}:{port}" if parsed.port else host

    t0 = time.monotonic()
    writer: asyncio.StreamWriter | None = None
    try:
        reader, writer = await asyncio.wait_for(
            asyncio.open_connection(host, port, ssl=(True if scheme == "https" else None)),
            timeout=timeout,
        )
        req = f"GET {path} HTTP/1.1\r\nHost: {host_hdr}\r\nConnection: close\r\nUser-Agent: UniHome/1.0\r\n\r\n"
        writer.write(req.encode("ascii"))
        await asyncio.wait_for(writer.drain(), timeout=timeout)
        raw = await asyncio.wait_for(reader.read(4096), timeout=timeout)
        rtt = round((time.monotonic() - t0) * 1000.0, 1)
        text = raw.decode("utf-8", errors="replace")
        head, _, body = text.partition("\r\n\r\n")
        status_line = head.splitlines()[0] if head else ""
        parts = status_line.split()
        status = int(parts[1]) if len(parts) >= 2 and parts[1].isdigit() else 0
        return {
            "reachable": 200 <= status < 500,
            "status": status,
            "body": body.strip(),
            "rtt_ms": rtt,
            "error": "" if 200 <= status < 400 else f"HTTP {status or 'invalid'}",
        }
    except Exception as exc:
        return {
            "reachable": False,
            "status": 0,
            "body": "",
            "rtt_ms": round((time.monotonic() - t0) * 1000.0, 1),
            "error": str(exc) or type(exc).__name__,
        }
    finally:
        if writer is not None:
            writer.close()
            with contextlib.suppress(Exception):
                await asyncio.wait_for(writer.wait_closed(), timeout=0.5)


async def _aqara_udp_whois(host: str, timeout: float = 1.2) -> tuple[bool, float]:
    class _Proto(asyncio.DatagramProtocol):
        def __init__(self, fut: asyncio.Future[bytes]) -> None:
            self._fut = fut

        def datagram_received(self, data: bytes, _addr: Any) -> None:
            if not self._fut.done():
                self._fut.set_result(data)

    loop = asyncio.get_running_loop()
    fut: asyncio.Future[bytes] = loop.create_future()
    transport = None
    t0 = time.monotonic()
    try:
        transport, _ = await loop.create_datagram_endpoint(lambda: _Proto(fut), remote_addr=(host, 9898))
        transport.sendto(b'{"cmd":"whois"}')
        await asyncio.wait_for(fut, timeout=timeout)
        return True, round((time.monotonic() - t0) * 1000.0, 1)
    except Exception:
        return False, round((time.monotonic() - t0) * 1000.0, 1)
    finally:
        if transport is not None:
            transport.close()


async def async_probe_protocol(
    hass: Any,
    protocol: str,
    config: Mapping[str, Any] | None = None,
    options: Mapping[str, Any] | None = None,
) -> dict[str, Any]:
    """Run an explicit, single-shot on-demand probe for *protocol* (no background tasks)."""
    if protocol not in PROTOCOL_IDS:
        raise ValueError(f"unsupported protocol {protocol!r}")
    eco_cfg = normalize_ecosystems_config(options)
    cur = dict(eco_cfg.get(protocol) or {})
    if isinstance(config, Mapping):
        for k, v in config.items():
            if v not in (None, ""):
                cur[k] = v

    is_enabled = (cur.get("enabled") != "off") if protocol == "aqara" else bool(cur.get("enabled", True))
    if not is_enabled:
        return {"protocol": protocol, "reachable": False, "error": "protocol_disabled"}

    collected = _collect_ha_ecosystem_data(hass, eco_cfg)
    hints = collected["hints"][protocol]
    entries = collected["ha_entries"][protocol]
    dev_count = len(collected["proto_devices"][protocol])

    if protocol == "thread":
        url = str(cur.get("otbr_url") or hints.get("otbr_url") or "").strip()
        if not url:
            return {
                "protocol": "thread",
                "reachable": bool(entries or dev_count),
                "detail": f"HA entries={len(entries)}, devices={dev_count}",
                "error": "" if (entries or dev_count) else "no_otbr_url",
            }
        res = await _http_get_probe(url, "/node/state")
        state_val = res["body"].strip().strip('"')
        if res["body"].startswith("{"):
            with contextlib.suppress(Exception):
                parsed = json.loads(res["body"])
                if isinstance(parsed, dict):
                    state_val = str(parsed.get("State") or parsed.get("state") or state_val)
        return {
            "protocol": "thread",
            "reachable": res["reachable"],
            "rtt_ms": res["rtt_ms"],
            "state": state_val or ("online" if res["reachable"] else ""),
            "detail": f"OTBR {url}" + (f" ({state_val})" if state_val else ""),
            "error": res["error"],
        }

    if protocol == "zigbee":
        url = str(cur.get("z2m_url") or "").strip()
        if url:
            res = await _http_get_probe(url)
            return {
                "protocol": "zigbee",
                "reachable": res["reachable"],
                "rtt_ms": res["rtt_ms"],
                "detail": f"Zigbee2MQTT {url} · devices={dev_count}",
                "error": res["error"],
            }
        return {
            "protocol": "zigbee",
            "reachable": bool(entries or dev_count),
            "detail": f"HA backend={cur.get('backend', 'auto')} · entries={len(entries)}, devices={dev_count}",
            "error": "" if (entries or dev_count) else "no_zigbee_detected",
        }

    if protocol == "aqara":
        hosts = [str(h).strip() for h in (cur.get("hosts") or []) if str(h).strip()]
        if isinstance(config, Mapping) and isinstance(config.get("hosts"), str):
            hosts = [h for h in re.split(r"[\s,;]+", config["hosts"].strip()) if h]
        if not hosts:
            hosts = [str(h["host"]) for h in known_hubs(options or {}) if h.get("host")]
        if not hosts:
            return {
                "protocol": "aqara",
                "reachable": bool(entries or dev_count),
                "detail": f"HA entries={len(entries)}, devices={dev_count}",
                "error": "" if (entries or dev_count) else "no_aqara_hub",
            }
        target = _clean_host(hosts[0], "aqara host")
        (ok_mqtt, rtt_mqtt, _), (ok_miio, rtt_miio, _), (ok_udp, rtt_udp) = await asyncio.gather(
            _tcp_probe(target, 1883, 1.5),
            _tcp_probe(target, 54321, 1.5),
            _aqara_udp_whois(target, 1.2),
        )
        open_ports: list[str] = []
        rtts: list[float] = []
        if ok_mqtt:
            open_ports.append("mqtt:1883")
            rtts.append(rtt_mqtt)
        if ok_miio:
            open_ports.append("miio:54321")
            rtts.append(rtt_miio)
        if ok_udp:
            open_ports.append("lumi:9898")
            rtts.append(rtt_udp)
        return {
            "protocol": "aqara",
            "reachable": bool(open_ports),
            "rtt_ms": min(rtts) if rtts else 0.0,
            "ports": open_ports,
            "detail": f"{target} ({', '.join(open_ports)})" if open_ports else target,
            "error": "" if open_ports else "hub_unreachable",
        }

    if protocol == "matter":
        url = str(cur.get("server_url") or hints.get("server_url") or "").strip()
        if not url:
            return {
                "protocol": "matter",
                "reachable": bool(entries or dev_count),
                "detail": f"HA entries={len(entries)}, devices={dev_count}",
                "error": "" if (entries or dev_count) else "no_matter_server",
            }
        parsed = urlsplit(url)
        host = _clean_host(parsed.hostname, "matter server_url")
        port = parsed.port or (443 if parsed.scheme.lower() == "wss" else 5580)
        ok, rtt, err = await _tcp_probe(host, port)
        return {
            "protocol": "matter",
            "reachable": ok,
            "rtt_ms": rtt,
            "detail": f"{host}:{port} · devices={dev_count}",
            "error": err,
        }

    if protocol in {"homekit", "ble"}:
        return {
            "protocol": protocol,
            "reachable": bool(entries or dev_count),
            "rtt_ms": 0.0,
            "detail": f"HA entries={len(entries)}, devices={dev_count}",
            "error": "" if (entries or dev_count) else f"no_{protocol}_detected",
        }

    # lan_iot
    mqtt_host = str(cur.get("mqtt_host") or hints.get("mqtt_host") or "").strip()
    mqtt_port = int(cur.get("mqtt_port") or hints.get("mqtt_port") or 1883)
    if mqtt_host:
        ok, rtt, err = await _tcp_probe(mqtt_host, mqtt_port)
        return {
            "protocol": "lan_iot",
            "reachable": ok,
            "rtt_ms": rtt,
            "detail": f"MQTT {mqtt_host}:{mqtt_port} · devices={dev_count}",
            "error": err,
        }
    return {
        "protocol": "lan_iot",
        "reachable": bool(entries or dev_count),
        "detail": f"HA entries={len(entries)}, devices={dev_count}",
        "error": "" if (entries or dev_count) else "no_lan_iot_detected",
    }


async def _scan_yaml_offload(hass: Any, yaml_dir: str) -> list[EspHomeNodeSpec]:
    if not yaml_dir:
        return []
    exec_job = getattr(hass, "async_add_executor_job", None)
    if callable(exec_job):
        return await exec_job(scan_yaml_dir, yaml_dir)
    return await asyncio.to_thread(scan_yaml_dir, yaml_dir)


async def async_sync_esphome_specs(
    hass: Any,
    manager: EspHomeManager,
    yaml_dir: str = "",
    *,
    options: dict[str, Any] | None = None,
) -> list[EspHomeNodeSpec]:
    """Non-blocking wrapper that scans YAML files in executor before reading HA registries."""
    yaml_specs = await _scan_yaml_offload(hass, yaml_dir)
    return sync_esphome_specs(hass, manager, yaml_dir=yaml_dir, yaml_specs=yaml_specs, options=options)


async def async_build_ecosystems_payload(
    hass: Any,
    esphome_manager: EspHomeManager,
    options: dict[str, Any] | None = None,
    *,
    built_platforms: Iterable[Mapping[str, Any]] | None = None,
) -> dict[str, Any]:
    """Non-blocking wrapper that scans YAML files off the event loop."""
    if not is_esphome_enabled(options):
        return build_ecosystems_payload(
            hass,
            esphome_manager,
            options,
            yaml_specs=[],
            versions={},
            built_platforms=built_platforms,
        )
    yaml_dir = str(((options or {}).get("esphome") or {}).get("yaml_dir") or "")
    yaml_specs, versions = await asyncio.gather(
        _scan_yaml_offload(hass, yaml_dir),
        get_esphome_versions(),
    )
    return build_ecosystems_payload(
        hass,
        esphome_manager,
        options,
        yaml_specs=yaml_specs,
        versions=versions,
        built_platforms=built_platforms,
    )
