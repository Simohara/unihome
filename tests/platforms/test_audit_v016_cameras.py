"""Regression tests for entity-indexed camera discovery, Aqara G2H/G2H Pro catalog, and ecosystems-view.js."""
from __future__ import annotations

import json
import shutil
import subprocess
import sys
from pathlib import Path
from types import SimpleNamespace

import pytest

from unihome.platforms.aqara.catalog import build_catalog
from unihome.platforms.esphome import EspHomeManager

ROOT = Path(__file__).resolve().parents[2]
FE_DIR = ROOT / "custom_components" / "unihome" / "frontend"
SHIM = ROOT / "tests" / "panel" / "dom_shim.mjs"


def _ensure_ha_stubs() -> None:
    stubs = str(ROOT / "tests" / "ha" / "stubs")
    if stubs not in sys.path:
        sys.path.insert(0, stubs)


def test_aqara_catalog_g2h_and_g2h_pro_camera_metadata() -> None:
    cat = build_catalog()
    g2h = cat.get("lumi.camera.gwag03")
    g2h_pro = cat.get("lumi.camera.agl001")
    g3 = cat.get("lumi.camera.gwagl02")
    assert g2h is not None and g2h.family == "G2H"
    assert g2h_pro is not None and g2h_pro.family == "G2H"
    assert "G2H Pro" in g2h_pro.name
    assert g2h.extra.get("camera") is True and g2h.extra.get("homekit") is True
    assert g2h_pro.extra.get("camera") is True and g2h_pro.extra.get("homekit") is True
    assert g3 is not None and g3.extra.get("camera") is True


def test_entity_indexed_camera_discovery_all_sources_and_subdevices(monkeypatch) -> None:
    _ensure_ha_stubs()
    from custom_components.unihome import ecosystems as eco_mod
    from homeassistant.helpers import device_registry as dr_mod
    from homeassistant.helpers import entity_registry as er_mod

    entries = [
        SimpleNamespace(entry_id="e_gen", domain="generic", title="Generic Porch", source="user", disabled_by=None, data={}),
        SimpleNamespace(entry_id="e_fri", domain="frigate", title="Frigate", source="user", disabled_by=None, data={}),
        SimpleNamespace(entry_id="e_onv", domain="onvif", title="ONVIF Cam", source="user", disabled_by=None, data={}),
        SimpleNamespace(entry_id="e_reo", domain="reolink", title="Reolink Duo", source="user", disabled_by=None, data={}),
        SimpleNamespace(entry_id="e_hkc", domain="homekit_controller", title="Aqara G2H Pro", source="user", disabled_by=None, data={}),
        SimpleNamespace(entry_id="e_aq", domain="aqara_gateway", title="Aqara Hub M1S", source="user", disabled_by=None, data={}),
    ]

    def _dev(dev_id, entry_ids, name, *, manufacturer="", model="", via_device_id=None, disabled_by=None):
        return SimpleNamespace(
            id=dev_id,
            disabled_by=disabled_by,
            config_entries=entry_ids,
            identifiers={(entry_ids[0], dev_id)},
            connections=set(),
            name=name,
            name_by_user=None,
            manufacturer=manufacturer,
            model=model,
            sw_version="1.0",
            via_device_id=via_device_id,
            configuration_url="",
        )

    devices = {
        "d_gen": _dev("d_gen", ["e_gen"], "Generic Cam", manufacturer="Generic", model="RTSP"),
        "d_fri": _dev("d_fri", ["e_fri"], "Frigate Front", manufacturer="Frigate", model="Birdseye"),
        "d_onv": _dev("d_onv", ["e_onv"], "ONVIF Entry", manufacturer="TP-Link", model="C200"),
        "d_reo": _dev("d_reo", ["e_reo"], "Reolink Duo", manufacturer="Reolink", model="Duo 2"),
        "d_g2h": _dev("d_g2h", ["e_hkc"], "Aqara G2H Pro", manufacturer="Aqara", model="lumi.camera.agl001"),
        # Sibling child Zigbee subdevice paired through G2H gateway
        "d_g2h_child": _dev("d_g2h_child", ["e_hkc"], "Hallway Motion", manufacturer="Aqara", model="RTCGQ11LM", via_device_id="d_g2h"),
        # Sensor-only pure gateway: zero camera.* entities -> must NEVER appear in cameras
        "d_pure_gw": _dev("d_pure_gw", ["e_aq"], "Aqara M1S Gateway", manufacturer="Aqara", model="lumi.gateway.acn01"),
    }

    reg = er_mod.EntityRegistry()
    # Renamed entity_id on generic camera
    reg.entities["camera.front_door_renamed"] = er_mod.RegistryEntry(
        entity_id="camera.front_door_renamed", unique_id="gen1", platform="generic",
        config_entry_id="e_gen", device_id="d_gen", original_name="Front Door",
    )
    reg.entities["camera.frigate_front"] = er_mod.RegistryEntry(
        entity_id="camera.frigate_front", unique_id="fri1", platform="frigate",
        config_entry_id="e_fri", device_id="d_fri", original_name="Front",
    )
    reg.entities["camera.onvif_entry"] = er_mod.RegistryEntry(
        entity_id="camera.onvif_entry", unique_id="onv1", platform="onvif",
        config_entry_id="e_onv", device_id="d_onv", original_name="Main",
    )
    # Multi-stream camera: 2 enabled lenses + 1 disabled lens
    reg.entities["camera.reolink_main"] = er_mod.RegistryEntry(
        entity_id="camera.reolink_main", unique_id="reo_main", platform="reolink",
        config_entry_id="e_reo", device_id="d_reo", original_name="Main Lens",
    )
    reg.entities["camera.reolink_sub"] = er_mod.RegistryEntry(
        entity_id="camera.reolink_sub", unique_id="reo_sub", platform="reolink",
        config_entry_id="e_reo", device_id="d_reo", original_name="Sub Lens",
    )
    reg.entities["camera.reolink_disabled"] = er_mod.RegistryEntry(
        entity_id="camera.reolink_disabled", unique_id="reo_dis", platform="reolink",
        config_entry_id="e_reo", device_id="d_reo", original_name="Disabled Lens",
        disabled_by="user",
    )
    # HomeKit Aqara G2H Pro + controllable indicator light + child sensor
    reg.entities["camera.g2h_pro_stream"] = er_mod.RegistryEntry(
        entity_id="camera.g2h_pro_stream", unique_id="g2h_cam", platform="homekit_controller",
        config_entry_id="e_hkc", device_id="d_g2h", original_name="G2H Pro",
    )
    reg.entities["light.g2h_status_led"] = er_mod.RegistryEntry(
        entity_id="light.g2h_status_led", unique_id="g2h_led", platform="homekit_controller",
        config_entry_id="e_hkc", device_id="d_g2h", original_name="Status LED",
    )
    reg.entities["binary_sensor.hallway_motion"] = er_mod.RegistryEntry(
        entity_id="binary_sensor.hallway_motion", unique_id="g2h_mot", platform="homekit_controller",
        config_entry_id="e_hkc", device_id="d_g2h_child", original_name="Motion",
    )
    # Pure gateway has only a sensor, no camera.*
    reg.entities["sensor.m1s_illuminance"] = er_mod.RegistryEntry(
        entity_id="sensor.m1s_illuminance", unique_id="m1s_lux", platform="aqara_gateway",
        config_entry_id="e_aq", device_id="d_pure_gw", original_name="Illuminance",
    )
    # Device-less camera.* entity in ER (e.g. YAML generic camera)
    reg.entities["camera.yaml_porch"] = er_mod.RegistryEntry(
        entity_id="camera.yaml_porch", unique_id="yaml_1", platform="generic",
        config_entry_id=None, device_id=None, original_name="YAML Porch",
    )

    states = {
        "camera.front_door_renamed": SimpleNamespace(entity_id="camera.front_door_renamed", state="streaming", attributes={"supported_features": 2}),
        "camera.frigate_front": SimpleNamespace(entity_id="camera.frigate_front", state="idle", attributes={"supported_features": 2}),
        "camera.onvif_entry": SimpleNamespace(entity_id="camera.onvif_entry", state="idle", attributes={"supported_features": 3}),
        "camera.reolink_main": SimpleNamespace(entity_id="camera.reolink_main", state="streaming", attributes={"supported_features": 2}),
        "camera.reolink_sub": SimpleNamespace(entity_id="camera.reolink_sub", state="idle", attributes={"supported_features": 2}),
        "camera.g2h_pro_stream": SimpleNamespace(entity_id="camera.g2h_pro_stream", state="idle", attributes={"supported_features": 2}),
        "light.g2h_status_led": SimpleNamespace(entity_id="light.g2h_status_led", state="on", attributes={}),
        "binary_sensor.hallway_motion": SimpleNamespace(entity_id="binary_sensor.hallway_motion", state="off", attributes={}),
        "sensor.m1s_illuminance": SimpleNamespace(entity_id="sensor.m1s_illuminance", state="120", attributes={"unit_of_measurement": "lx"}),
        "camera.yaml_porch": SimpleNamespace(entity_id="camera.yaml_porch", state="idle", attributes={"supported_features": 2}),
        # State-only camera.* entity (not in ER at all) -> hass.states fallback
        "camera.state_only_cam": SimpleNamespace(entity_id="camera.state_only_cam", state="recording", attributes={"friendly_name": "State Only Cam", "supported_features": 1}),
    }

    monkeypatch.setattr(dr_mod, "async_get", lambda _h: SimpleNamespace(devices=devices))
    monkeypatch.setattr(er_mod, "async_get", lambda _h: reg)
    hass = SimpleNamespace(
        data={},
        config_entries=SimpleNamespace(async_entries=lambda dom=None: [e for e in entries if dom is None or e.domain == dom]),
        states=SimpleNamespace(
            get=lambda eid: states.get(eid),
            async_all=lambda dom=None: [s for eid, s in states.items() if dom is None or eid.startswith(f"{dom}.")],
        ),
    )

    mgr = EspHomeManager(client_factory=lambda _s: None)
    payload = eco_mod.build_ecosystems_payload(hass, mgr, {"esphome": {"enabled": False}}, yaml_specs=[], versions={})
    cams = payload["cameras"]
    cam_by_id = {c["id"]: c for c in cams}

    # Pure sensor gateway NEVER appears in cameras
    assert "d_pure_gw" not in cam_by_id
    # All 5 device-backed cameras + device-less ER camera + states-fallback camera appear
    assert {
        "d_gen", "d_fri", "d_onv", "d_reo", "d_g2h",
        "camera.yaml_porch", "camera.state_only_cam",
    } <= set(cam_by_id)

    # Renamed entity_id + fields preserved
    gen = cam_by_id["d_gen"]
    assert gen["entity_id"] == "camera.front_door_renamed"
    assert gen["device_id"] == "d_gen"
    assert gen["domain"] == "generic"
    assert gen["state"] == "streaming"
    assert gen["supported_features"] == 2

    # Multi-stream camera lists both enabled lenses and excludes disabled lens
    reo = cam_by_id["d_reo"]
    stream_eids = [st["entity_id"] for st in reo["streams"]]
    assert stream_eids == ["camera.reolink_main", "camera.reolink_sub"]
    assert "camera.reolink_disabled" not in stream_eids

    # G2H Pro preserves model & attaches child subdevice via_device_id
    g2h = cam_by_id["d_g2h"]
    assert g2h["model"] == "lumi.camera.agl001"
    assert g2h["domain"] == "homekit_controller"
    assert len(g2h["subdevices"]) == 1
    assert g2h["subdevices"][0]["id"] == "d_g2h_child"
    assert g2h["subdevices"][0]["name"] == "Hallway Motion"

    # Device-less & states-fallback cameras preserve entity_id & supported_features
    assert cam_by_id["camera.yaml_porch"]["entity_id"] == "camera.yaml_porch"
    assert cam_by_id["camera.state_only_cam"]["entity_id"] == "camera.state_only_cam"
    assert cam_by_id["camera.state_only_cam"]["supported_features"] == 1


@pytest.mark.skipif(shutil.which("node") is None, reason="node not installed")
def test_ecosystems_view_camera_more_info_guide_and_quick_actions() -> None:
    script = f"""
import assert from "node:assert/strict";
import {{ pathToFileURL }} from "node:url";

const P = await import(pathToFileURL({str(FE_DIR / "unihome-panel.js")!r}));
const Eco = await import(pathToFileURL({str(FE_DIR / "ecosystems-view.js")!r}));

const data = {{
  esphome: {{ enabled: false, yaml_dir: "", idle_ttl_s: 120, persistent: true, versions: {{}}, nodes: [] }},
  appliances: [{{
    id: "hue1", name: "Desk Hue", brand: "Philips Hue", domain: "hue", manufacturer: "Signify", model: "LCT024",
    entity_count: 2,
    entities: [
      {{ entity_id: "light.desk_hue", name: "Desk Light", domain: "light", state: "on", unit: "" }},
      {{ entity_id: "media_player.living_sonos", name: "Sonos", domain: "media_player", state: "playing", unit: "" }},
    ],
  }}],
  ble: [],
  haier_lan: [],
  cameras: [{{
    id: "d_reo", device_id: "d_reo", entity_id: "camera.reolink_main",
    name: "Reolink Duo", brand: "Reolink", domain: "reolink", manufacturer: "Reolink", model: "Duo 2",
    state: "streaming", supported_features: 2, entity_count: 3,
    streams: [
      {{ entity_id: "camera.reolink_main", name: "Main Lens", domain: "camera", state: "streaming", supported_features: 2 }},
      {{ entity_id: "camera.reolink_sub", name: "Sub Lens", domain: "camera", state: "idle", supported_features: 2 }},
    ],
    entities: [
      {{ entity_id: "camera.reolink_main", name: "Main Lens", domain: "camera", state: "streaming" }},
      {{ entity_id: "camera.reolink_sub", name: "Sub Lens", domain: "camera", state: "idle" }},
      {{ entity_id: "switch.reolink_ir", name: "IR LED", domain: "switch", state: "off" }},
    ],
    subdevices: [{{ id: "d_child", name: "Door Sensor", model: "MCCGQ11LM", entity_count: 1, entities: [] }}],
  }}],
  counts: {{ esphome: 0, esphome_connected: 0, appliances: 1, ble: 0, cameras: 1 }},
}};

const html = Eco.renderEcosystems({{
  data, busy: new Set(), esc: P.esc, icon: P.icon, lang: "en", espDraft: null, draft: null, haierProbe: null,
}});
assert.match(html, /data-fn="open_entity"/);
assert.match(html, /data-eid="camera\\.reolink_main"/);
assert.match(html, /data-eid="camera\\.reolink_sub"/);
assert.match(html, /go2rtc/);
assert.match(html, /1\\.9\\.15/);
assert.match(html, /hass:/);
assert.match(html, /HKSV/);
assert.match(html, /Door Sensor/);
assert.match(html, /data-eid="light\\.desk_hue"/);
assert.match(html, /data-eid="switch\\.reolink_ir"/);
assert.match(html, /data-eid="media_player\\.living_sonos"/);
assert.doesNotMatch(html, /undefined|NaN|\\[object /);

// Verify open_entity dispatches hass-more-info
const events = [];
const svcCalls = [];
const panel = {{
  _s: {{ eco: data, lazyDraft: {{}} }},
  _busy: new Set(),
  _hass: {{ callService: async (d, s, p) => svcCalls.push([d, s, p]) }},
  _render: () => {{}},
  dispatchEvent: (ev) => events.push(ev),
}};

await Eco.handleAction({{ fn: "open_entity", ds: {{ eid: "camera.reolink_sub" }}, el: {{ dataset: {{ eid: "camera.reolink_sub" }} }}, panel, WS: {{}} }});
assert.equal(events.length, 1);
assert.equal(events[0].type, "hass-more-info");
assert.equal(events[0].detail.entityId, "camera.reolink_sub");

// Verify controllable ecosystem entity quick actions call HA services
await Eco.handleAction({{ fn: "ent_toggle", ds: {{ eid: "light.desk_hue", domain: "light", on: "1" }}, el: {{ dataset: {{}} }}, panel, WS: {{}} }});
await Eco.handleAction({{ fn: "ent_toggle", ds: {{ eid: "switch.reolink_ir", domain: "switch", on: "0" }}, el: {{ dataset: {{}} }}, panel, WS: {{}} }});
await Eco.handleAction({{ fn: "ent_media", ds: {{ eid: "media_player.living_sonos", svc: "media_pause" }}, el: {{ dataset: {{}} }}, panel, WS: {{}} }});
assert.equal(svcCalls.length, 3);
assert.deepEqual(svcCalls[0], ["light", "turn_off", {{ entity_id: "light.desk_hue" }}]);
assert.deepEqual(svcCalls[1], ["switch", "turn_on", {{ entity_id: "switch.reolink_ir" }}]);
assert.deepEqual(svcCalls[2], ["media_player", "media_pause", {{ entity_id: "media_player.living_sonos" }}]);
console.log(JSON.stringify({{ ok: true }}));
"""
    r = subprocess.run(
        ["node", "--import", str(SHIM), "--input-type=module", "-e", script],
        capture_output=True,
        text=True,
        timeout=30,
    )
    assert r.returncode == 0, r.stderr + r.stdout
    assert json.loads(r.stdout.strip()) == {"ok": True}
