"""Multi-ecosystem & zero-overhead protocol hub aggregator for UniHome."""

from __future__ import annotations

import asyncio
import contextlib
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
from .eco_config import (
    _CAMERA_BRANDS, _clean_host, _clean_url, _DOMAIN_LABELS, _HOSTNAME_RE, _MAX_PROTO_DEVICES,
    _PROBE_TIMEOUT_S, _tri_name, _tri_value, _ZIGBEE_BACKENDS, apply_aqara_update,
    ECOSYSTEM_DOMAINS, normalize_ecosystems_config, PROTOCOL_DEFAULTS, PROTOCOL_ENTRY_DOMAINS,
    PROTOCOL_IDS, validate_protocol_config,
)
from .eco_collect import (
    _collect_ha_ecosystem_data, _dev_mac, _dev_record, _deviceless_cam_record,
    _entity_entry_to_summary, _entity_summary, _is_z2m_device, _iter_pairs,
)
from .eco_payload import (
    _match_spec_id, build_ecosystems_payload, is_esphome_enabled, redact_haier_devices,
    sync_esphome_specs,
)

# Pure parts live in eco_config / eco_collect / eco_payload; this module keeps every old name.
__all__ = [
    "apply_aqara_update", "_aqara_udp_whois", "async_build_ecosystems_payload",
    "async_probe_protocol", "async_sync_esphome_specs", "build_ecosystems_payload",
    "_CAMERA_BRANDS", "_clean_host", "_clean_url", "_collect_ha_ecosystem_data", "_dev_mac",
    "_dev_record", "_deviceless_cam_record", "_DOMAIN_LABELS", "ECOSYSTEM_DOMAINS",
    "_entity_entry_to_summary", "_entity_summary", "EspHomeManager", "EspHomeNodeSpec",
    "get_esphome_versions", "_HOSTNAME_RE", "_http_get_probe", "hub_rows", "is_esphome_enabled",
    "is_fake_ip", "_is_z2m_device", "_iter_pairs", "known_hubs", "MASK", "_match_spec_id",
    "_MAX_PROTO_DEVICES", "merge_esphome_specs", "normalize_ecosystems_config", "_PROBE_TIMEOUT_S",
    "PROTOCOL_DEFAULTS", "PROTOCOL_ENTRY_DOMAINS", "PROTOCOL_IDS", "redact_haier_devices",
    "scan_yaml_dir", "_scan_yaml_offload", "sync_esphome_specs", "_tcp_probe", "_tri_name",
    "_tri_value", "validate_protocol_config", "_ZIGBEE_BACKENDS",
]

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
