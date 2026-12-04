"""R14 UI beauty & Chinese localization tests for all lazy frontend views."""
from __future__ import annotations

import json
import re
import shutil
import subprocess
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
FE = ROOT / "custom_components" / "unihome" / "frontend"
SHIM = Path(__file__).resolve().parent / "dom_shim.mjs"

OWNED_LAZY_VIEWS = (
    "device-view.js",
    "ecosystems-view.js",
    "ai-view.js",
    "energy-view.js",
    "migration-view.js",
    "customizes-view.js",
    "root-view.js",
)


def test_lazy_views_styles_icons_and_no_private_ips():
    mdi_src = (FE / "mdi-icons.js").read_text(encoding="utf-8")
    mdi_names = set(re.findall(r'"([a-z0-9-]+)":"M', mdi_src))
    lan_ip_re = re.compile(r"\b192" + r"\.168\.\d+\.\d+\b")

    for name in OWNED_LAZY_VIEWS:
        src = (FE / name).read_text(encoding="utf-8")
        assert not lan_ip_re.search(src), name
        assert str(ROOT) not in src and str(Path.home()) not in src, name
        assert "in oklch" not in src, name
        for m in re.finditer(r'icon\(\s*"([a-z0-9-]+)"', src):
            assert m.group(1) in mdi_names, f"{name} references unknown icon {m.group(1)}"

    dev_src = (FE / "device-view.js").read_text(encoding="utf-8")
    assert "export const STYLES" in dev_src
    assert "tabular-nums" in dev_src
    assert ".mi-seg-btn" in dev_src
    assert "in oklab" in dev_src


@pytest.mark.skipif(shutil.which("node") is None, reason="node not installed")
@pytest.mark.parametrize("name", OWNED_LAZY_VIEWS)
def test_lazy_views_node_check(name: str):
    r = subprocess.run(
        ["node", "--check", str(FE / name)],
        capture_output=True,
        text=True,
        timeout=30,
    )
    assert r.returncode == 0, r.stderr


@pytest.mark.skipif(shutil.which("node") is None, reason="node not installed")
def test_device_view_vrf_ac_fan_pills_fault_badges_and_raw_service_calls():
    script = r"""
import assert from "node:assert/strict";
import { pathToFileURL } from "node:url";

const fe = process.argv[1];
const P = await import(pathToFileURL(`${fe}/unihome-panel.js`));
const Dev = await import(pathToFileURL(`${fe}/device-view.js`));

assert.ok(Dev.STYLES.includes(".mi-seg-btn"));
assert.ok(Dev.STYLES.includes("tabular-nums"));

const FAN_CASES = [
  ["Auto", "自动"],
  ["Breeze", "微风"],
  ["Low", "低风"],
  ["Medium Low", "中低"],
  ["Medium", "中风"],
  ["Medium High", "中高"],
  ["High", "高风"],
  ["Quiet", "静音"],
  ["Turbo", "强力"],
];
for (const [raw, zh] of FAN_CASES) {
  assert.equal(Dev.fmtFanMode(raw, true), zh, `zh fan mode for ${raw}`);
  assert.equal(Dev.fmtFanMode(raw, false), raw, `en fan mode for ${raw}`);
}

const svcCalls = [];
const states = {
  "climate.vrf_1_1": {
    state: "cool",
    attributes: {
      hvac_modes: ["off", "cool", "heat", "dry", "fan_only", "auto"],
      fan_modes: FAN_CASES.map(([k]) => k),
      fan_mode: "Medium High",
      preset_modes: ["none", "eco", "sleep", "boost"],
      preset_mode: "eco",
      swing_modes: ["off", "vertical", "both"],
      swing_mode: "vertical",
      min_temp: 16,
      max_temp: 32,
      target_temp_step: 0.5,
      temperature: 24.5,
      current_temperature: 26,
      current_humidity: 54,
    },
  },
  "sensor.vrf_room": { state: "26", attributes: { unit_of_measurement: "celsius" } },
  "sensor.vrf_fault": { state: "0", attributes: {} },
};

const vrfDev = {
  did: "zhonghong:gw:1-1",
  name: "客厅中央空调 <script>x</script>",
  model: "zhonghong.vrf.indoor",
  room: "客厅",
  protocol: "zhonghong",
  online: true,
  path: "miio_lan",
  kind: "miio_lan",
  p50_ms: 6.4,
  p95_ms: 11.2,
  paths: [{ name: "miio_lan", kind: "miio_lan", p50_ms: 6.4, history: [6, 7] }],
  entities: [
    { key: "climate_2", platform: "climate", name: "空调", primary: true, entity_id: "climate.vrf_1_1" },
    { key: "sensor_4_1", platform: "sensor", name: "Indoor Temperature", unit: "celsius", entity_id: "sensor.vrf_room" },
    { key: "sensor_2_4", platform: "sensor", name: "空调故障", entity_id: "sensor.vrf_fault" },
  ],
};

const panel = {
  _s: { devices: [vrfDev], rooms: ["客厅"], lazyDraft: {} },
  _devs: [vrfDev],
  _favs: new Set(["zhonghong:gw:1-1"]),
  _entState: (e) => states[e.entity_id] || { state: "unknown", attributes: {} },
  _hkTone: () => "hk-clim",
  _why: () => "local",
  _pathLabel: (n) => (n === "miio_lan" ? "局域网直连" : n),
  _effLang: () => "zh-Hans",
  _render: () => {},
  _toast: () => {},
  _hass: {
    callService: async (dom, svc, payload) => {
      svcCalls.push([dom, svc, payload]);
      return {};
    },
  },
};

for (const lang of ["zh-Hans", "en"]) {
  for (const tab of ["control", "settings", "sensors", "link"]) {
    const html = Dev.renderDeviceDialog({
      dev: vrfDev, panel, esc: P.esc, icon: P.icon, sparkline: P.sparkline,
      localityOf: P.localityOf, deviceType: P.deviceType, deviceIcon: P.deviceIcon, KIND_ICONS: P.KIND_ICONS,
      lang, tab, draft: {}, busy: new Set(),
    });
    assert.doesNotMatch(html, /undefined|NaN|\[object |<script>/);
    assert.match(html, /id="uh-dev-fav"/);
    assert.match(html, /class="dlg-body"/);
  }
}

const ctlZh = Dev.renderDeviceDialog({
  dev: vrfDev, panel, esc: P.esc, icon: P.icon, sparkline: P.sparkline,
  localityOf: P.localityOf, deviceType: P.deviceType, deviceIcon: P.deviceIcon, KIND_ICONS: P.KIND_ICONS,
  lang: "zh-Hans", tab: "control", draft: {}, busy: new Set(),
});
for (const [raw, zh] of FAN_CASES) {
  assert.ok(ctlZh.includes(`data-fn="clim_fan" data-eid="climate.vrf_1_1" data-val="${raw}" data-dv="clim_fan">${zh}</button>`), `missing pill ${raw} -> ${zh}`);
}
for (const [raw, zh] of [["off", "关闭"], ["cool", "制冷"], ["heat", "制热"], ["dry", "除湿"], ["fan_only", "送风"], ["auto", "自动"]]) {
  assert.ok(ctlZh.includes(`data-fn="clim_mode" data-eid="climate.vrf_1_1" data-mode="${raw}" data-dv="clim_mode">${zh}</button>`), `missing hvac ${raw} -> ${zh}`);
}
assert.match(ctlZh, /节能/);
assert.match(ctlZh, /上下扫风/);
assert.match(ctlZh, /class="pill ok"[^>]*>.*正常<\/span>/);
assert.doesNotMatch(ctlZh, /<b>0<\/b>/);

const sensZhZero = Dev.renderDeviceDialog({
  dev: vrfDev, panel, esc: P.esc, icon: P.icon, sparkline: P.sparkline,
  localityOf: P.localityOf, deviceType: P.deviceType, deviceIcon: P.deviceIcon, KIND_ICONS: P.KIND_ICONS,
  lang: "zh-Hans", tab: "sensors", draft: {}, busy: new Set(),
});
assert.match(sensZhZero, /class="pill ok"[^>]*>.*正常<\/span>/);
assert.match(sensZhZero, /26 <small[^>]*>°C<\/small>/);
assert.doesNotMatch(sensZhZero, />0<\/div>/);

states["sensor.vrf_fault"] = { state: "No Faults", attributes: {} };
const sensZhNoFaults = Dev.renderDeviceDialog({
  dev: vrfDev, panel, esc: P.esc, icon: P.icon, sparkline: P.sparkline,
  localityOf: P.localityOf, deviceType: P.deviceType, deviceIcon: P.deviceIcon, KIND_ICONS: P.KIND_ICONS,
  lang: "zh-Hans", tab: "sensors", draft: {}, busy: new Set(),
});
assert.match(sensZhNoFaults, /class="pill ok"[^>]*>.*正常<\/span>/);

states["sensor.vrf_fault"] = { state: "5", attributes: {} };
const sensZhFault = Dev.renderDeviceDialog({
  dev: vrfDev, panel, esc: P.esc, icon: P.icon, sparkline: P.sparkline,
  localityOf: P.localityOf, deviceType: P.deviceType, deviceIcon: P.deviceIcon, KIND_ICONS: P.KIND_ICONS,
  lang: "zh-Hans", tab: "sensors", draft: {}, busy: new Set(),
});
assert.match(sensZhFault, /class="pill warn"[^>]*>.*故障 \(5\)<\/span>/);

const linkZh = Dev.renderDeviceDialog({
  dev: vrfDev, panel, esc: P.esc, icon: P.icon, sparkline: P.sparkline,
  localityOf: P.localityOf, deviceType: P.deviceType, deviceIcon: P.deviceIcon, KIND_ICONS: P.KIND_ICONS,
  lang: "zh-Hans", tab: "link", draft: {}, busy: new Set(),
});
assert.match(linkZh, /中弘中央空调网关/);

const ctlEn = Dev.renderDeviceDialog({
  dev: vrfDev, panel, esc: P.esc, icon: P.icon, sparkline: P.sparkline,
  localityOf: P.localityOf, deviceType: P.deviceType, deviceIcon: P.deviceIcon, KIND_ICONS: P.KIND_ICONS,
  lang: "en", tab: "control", draft: {}, busy: new Set(),
});
assert.ok(ctlEn.includes(`data-val="Medium High" data-dv="clim_fan">Medium High</button>`));

// Service calls must send raw HA option strings even when UI language is zh-Hans
await Dev.handleAction({ fn: "clim_fan", ds: { eid: "climate.vrf_1_1", val: "Medium Low" }, panel });
await Dev.handleAction({ fn: "clim_fan", ds: { eid: "climate.vrf_1_1", val: "Breeze" }, panel });
await Dev.handleAction({ fn: "clim_mode", ds: { eid: "climate.vrf_1_1", mode: "fan_only" }, panel });
await Dev.handleAction({ fn: "clim_preset", ds: { eid: "climate.vrf_1_1", val: "eco" }, panel });
await Dev.handleAction({ fn: "clim_swing", ds: { eid: "climate.vrf_1_1", val: "vertical" }, panel });
await Dev.handleAction({ fn: "clim_step", ds: { eid: "climate.vrf_1_1", val: "25" }, panel });

assert.deepEqual(svcCalls, [
  ["climate", "set_fan_mode", { entity_id: "climate.vrf_1_1", fan_mode: "Medium Low" }],
  ["climate", "set_fan_mode", { entity_id: "climate.vrf_1_1", fan_mode: "Breeze" }],
  ["climate", "set_hvac_mode", { entity_id: "climate.vrf_1_1", hvac_mode: "fan_only" }],
  ["climate", "set_preset_mode", { entity_id: "climate.vrf_1_1", preset_mode: "eco" }],
  ["climate", "set_swing_mode", { entity_id: "climate.vrf_1_1", swing_mode: "vertical" }],
  ["climate", "set_temperature", { entity_id: "climate.vrf_1_1", temperature: 25 }],
]);

console.log(JSON.stringify({ ok: true }));
"""
    r = subprocess.run(
        ["node", "--import", str(SHIM), "--input-type=module", "-e", script, str(FE)],
        capture_output=True,
        text=True,
        timeout=30,
    )
    assert r.returncode == 0, r.stderr + r.stdout
    assert json.loads(r.stdout.strip().splitlines()[-1]) == {"ok": True}


@pytest.mark.skipif(shutil.which("node") is None, reason="node not installed")
def test_all_five_lazy_views_and_root_zh_hans_and_en_polish():
    script = r"""
import assert from "node:assert/strict";
import { pathToFileURL } from "node:url";

const fe = process.argv[1];
const P = await import(pathToFileURL(`${fe}/unihome-panel.js`));
const { strings } = await import(pathToFileURL(`${fe}/i18n.js`));
const Eco = await import(pathToFileURL(`${fe}/ecosystems-view.js`));
const Eng = await import(pathToFileURL(`${fe}/energy-view.js`));
const Ai = await import(pathToFileURL(`${fe}/ai-view.js`));
const Mig = await import(pathToFileURL(`${fe}/migration-view.js`));
const Cus = await import(pathToFileURL(`${fe}/customizes-view.js`));
const Root = await import(pathToFileURL(`${fe}/root-view.js`));

// 1. Loading states in zh-Hans must not leak English "Loading…"
for (const html of [
  Eco.renderEcosystems({ data: null, busy: new Set(), esc: P.esc, icon: P.icon, lang: "zh-Hans" }),
  Eng.render({ data: null, busy: new Set(), esc: P.esc, icon: P.icon, lang: "zh-Hans" }),
  Ai.render({ data: null, busy: new Set(), esc: P.esc, icon: P.icon, lang: "zh-Hans" }),
  Cus.render({ data: null, busy: new Set(), esc: P.esc, icon: P.icon, lang: "zh-Hans" }),
]) {
  assert.match(html, /加载中/);
  assert.doesNotMatch(html, /Loading…/);
}

// 2. ecosystems-view.js in zh-Hans vs en
const ecoData = {
  esphome: {
    enabled: true, yaml_dir: "/cfg/esp", idle_ttl_s: 120, persistent: true, versions: { cli_version: "2026.11.0" },
    nodes: [{
      node_id: "n1", name: "n1", friendly_name: "客厅插排", host: "10.0.0.12", port: 6053, connected: false,
      metrics: { uptime: { name: "运行", value: 90060, unit: "s" } },
      switches: [{ name: "总控", state: true }],
    }, {
      node_id: "n2", name: "n2", friendly_name: "阳台节点", host: "10.0.0.13", port: 6053, connected: true,
      metrics: {}, switches: [],
      ha_entities: [{ name: "网关状态", state: "online", unit: "" }, { name: "延时", state: "10", unit: "min" }],
      ha_entity_count: 2,
    }],
  },
  protocols: {
    aqara: {
      id: "aqara", enabled: true, ha_detected: true, ha_entries: [], config: { enabled: "auto", hosts: ["10.0.0.6"] },
      hints: {}, devices: [], device_count: 1,
      hubs: [{ host: "10.0.0.6", name: "G3 网关", running: false }],
    },
  },
  appliances: [{
    id: "a1", name: "空气能热水器", brand: "Haier", manufacturer: "Haier", model: "LHPA200", entity_count: 2,
    entities: [{ entity_id: "sensor.hp_st", name: "工作状态", domain: "sensor", state: "idle", unit: "" }],
  }],
  cameras: [{
    id: "c1", entity_id: "camera.g2h", name: "门厅 G2H", brand: "HomeKit", domain: "homekit_controller",
    manufacturer: "Aqara", model: "G2H Pro", state: "streaming", entity_count: 2,
    streams: [
      { entity_id: "camera.g2h", name: "主码流", domain: "camera", state: "streaming" },
      { entity_id: "camera.g2h_sub", name: "子码流", domain: "camera", state: "idle" },
    ],
    entities: [{ entity_id: "binary_sensor.g2h_online", name: "连接", domain: "binary_sensor", state: "offline", unit: "" }],
    subdevices: [],
  }],
  haier_lan: [{ host: "10.0.0.8", port: 56800, model: "LHPA200", has_key: true }],
  counts: { esphome: 2, esphome_connected: 1, appliances: 1, cameras: 1, aqara: 1 },
};
const ecoZh = Eco.renderEcosystems({
  data: ecoData, busy: new Set(), esc: P.esc, icon: P.icon, lang: "zh-Hans",
  espDraft: null, draft: null, haierProbe: { reachable: false, error: "" },
  protoProbe: { aqara: { reachable: true, rtt_ms: 3.8, detail: "" } },
});
assert.match(ecoZh, /推流中/);
assert.match(ecoZh, /空闲/);
assert.match(ecoZh, /在线/);
assert.match(ecoZh, /离线/);
assert.match(ecoZh, /1天 1小时/);
assert.match(ecoZh, /10 分钟/);
assert.match(ecoZh, /3\.8 毫秒/);
assert.doesNotMatch(ecoZh, />streaming<|>offline<|>failed</);
assert.doesNotMatch(ecoZh, /undefined|NaN|\[object /);

const ecoEn = Eco.renderEcosystems({
  data: ecoData, busy: new Set(), esc: P.esc, icon: P.icon, lang: "en",
  espDraft: null, draft: null, haierProbe: null, protoProbe: {},
});
assert.match(ecoEn, /streaming/);
assert.match(ecoEn, /1d 1h/);
assert.doesNotMatch(ecoEn, /undefined|NaN|\[object /);

// 3. energy-view.js in zh-Hans vs en
const engData = {
  enabled: true, account_masked: "***8899", has_password: true, tariff_override: "fj_resident_tou",
  daily_budget: { used: 1, budget: 2, remaining: 1 }, fresh_hours: 8,
  cooldown_active: true, last_sync_at: Math.floor(Date.now() / 1000) - 60, last_error: "",
  accounts: [{
    tag: "···8899", org_name: "国网福建电力", balance: 86.5, last_day_usage: 9.4, last_day_date: "2026-12-03",
    month: { tariff: "fj_resident_tou", usage: 215.6, cost: 118.4, projected_usage: 360, projected_cost: 198, tier_name: "tier_1" },
    statistic_usage_id: "sgcc:electricity_usage_8899", statistic_cost_id: "sgcc:electricity_cost_8899",
  }],
};
const engZh = Eng.render({ data: engData, busy: new Set(), esc: P.esc, icon: P.icon, lang: "zh-Hans", draft: null });
assert.match(engZh, /自动同步/);
assert.match(engZh, /缓存有效/);
assert.match(engZh, /冷却保护中/);
assert.match(engZh, /福建居民·峰谷阶梯/);
assert.match(engZh, /第一阶梯/);
assert.doesNotMatch(engZh, /undefined|NaN|\[object /);
const engEn = Eng.render({ data: { ...engData, last_sync_at: 0 }, busy: new Set(), esc: P.esc, icon: P.icon, lang: "en", draft: null });
assert.match(engEn, /Auto-sync/);
assert.match(engEn, /Never/);
assert.doesNotMatch(engEn, /undefined|NaN|\[object /);

// 4. ai-view.js in zh-Hans vs en
const aiData = {
  st: {
    enabled: true, actions_enabled: true, endpoint: "http://127.0.0.1:8092/v1", model: "qwen", detected: true, key_set: true,
    steward: { enabled: true, interval_s: 900, last: { answer: "一切正常", error: null } },
    devices: [{ did: "1", name: "客厅灯", allowed: true, risk: null, has_spec: true }],
    rule_list: [{
      id: "r1", name: "夜间关灯", text: "23点关灯", status: "enabled", summary: "", error: "",
      triggers: [{ type: "time", at: "23:00", days: [0, 1, 2, 3, 4, 5, 6] }], conditions: [],
      actions: [{ device: "1", prop: "light.on", value: false }], cooldown_s: 60, max_per_hour: 6, skipped: "cooldown",
    }],
    pending_list: [],
  },
  audit: [{
    ts: 1764560100, batch: 1, source: "conversation", did: "1", name: "客厅灯",
    kind: "set", target: "light.on", value: false, before: true, after: false, ok: true, error: "", undone: false,
  }],
  settings: { ai_enabled: true, ai_steward: true, ai_model: "" },
  voice: {
    voice: { enabled: true, mode: "first", speak_answers: true, speak_alerts: true, tts_entity: "", quiet: { from: "", to: "" }, targets: [{ kind: "xiaoai", id: "sp1", name: "书房小爱" }] },
    candidates: { media_players: [{ id: "media_player.hp", name: "HomePod", via: "apple_tv" }], xiaoai: [{ did: "sp1", name: "书房小爱" }], tts: [] },
    pipeline: { available: true, exists: true, prefer_local_intents: true },
  },
  voiceRes: { ok: false, skipped: "quiet_hours", attempts: [] },
};
const aiZh = Ai.render({ data: aiData, busy: new Set(), esc: P.esc, icon: P.icon, draft: {}, lang: "zh-Hans", rooms: { "1": "客厅" } });
assert.match(aiZh, /开启 AI 控制/);
assert.match(aiZh, /语音对话/);
assert.match(aiZh, /小爱音箱/);
assert.match(aiZh, /免打扰时段/);
assert.match(aiZh, /冷却保护中/);
assert.doesNotMatch(aiZh, />conversation<|>quiet_hours<|Turn on AI control/);
assert.doesNotMatch(aiZh, /undefined|NaN|\[object /);
const aiEn = Ai.render({ data: aiData, busy: new Set(), esc: P.esc, icon: P.icon, draft: {}, lang: "en", rooms: { "1": "Living" } });
assert.match(aiEn, /Turn on AI control/);
assert.match(aiEn, />conversation</);
assert.doesNotMatch(aiEn, /undefined|NaN|\[object /);

// 5. migration-view.js in zh-Hans vs en
const migData = {
  plan: {
    counts: { source_devices: 4, matched_devices: 4, matched_entities: 12, cross_domain: 1, references_total: 2, references_preserved: 1, references_warn: 1 },
    by_source: { xiaomi_home: { devices: 4, matched_devices: 4, entities: 12, exact_matches: 12, cross_domain: 1, unmatched: 0 } },
    matches: [{ source_entity_id: "light.a", target_entity_id: "light.uh_a", source_platform: "xiaomi_home", match_reason: "prop:2.1" }],
    cross_domain: [],
    references: [{ device_id: "dev_1", ref_type: "device_id", status: "rename_warning", locations: [{ file: "automations.yaml", count: 1 }] }],
    unscanned: [{ file: "huge.yaml", reason: "too_large" }],
  },
  dry_run: { dry_run: true, conflicts: [{ entity_id: "light.dup", reason: "occupied_by_third_party", occupant_platform: "hue" }] },
  backups: [{ backup_id: "mig-1", created_at: "2026-12-04T00:00:00Z", entity_count: 12, sha256: "1234567890abcdef", valid: true }],
};
const migZh = Mig.render({ data: migData, busy: new Set(), esc: P.esc, icon: P.icon, lang: "zh-Hans", draft: {} });
assert.match(migZh, /小米官方米家/);
assert.match(migZh, /属性 S2\.P1/);
assert.match(migZh, /第三方实体占用/);
assert.match(migZh, /文件过大/);
assert.match(migZh, /设备 ID 引用/);
assert.match(migZh, /预演结果/);
assert.doesNotMatch(migZh, />prop:2\.1<|>occupied_by_third_party<|>too_large<|DRY-RUN/);
assert.doesNotMatch(migZh, /undefined|NaN|\[object /);
const migEn = Mig.render({ data: migData, busy: new Set(), esc: P.esc, icon: P.icon, lang: "en", draft: {} });
assert.match(migEn, /DRY-RUN/);
assert.match(migEn, /prop:2\.1/);
assert.doesNotMatch(migEn, /undefined|NaN|\[object /);

// 6. customizes-view.js in zh-Hans vs en
const cusData = {
  shipped: { model_count: 1500 },
  market: { model_count: 15185 },
  user: {},
  loaded_models: [{ model: "yeelink.light.ceiling22", name: "客厅吸顶灯", count: 1, category: "light", has_shipped: true, has_user: false }],
};
const cusZh = Cus.render({
  data: cusData, busy: new Set(), esc: P.esc, icon: P.icon, lang: "zh-Hans",
  draft: { scope: "market", searchRes: { total: 2, items: [
    { model: "lumi.curtain.hagl05", name: "智能窗帘", category: "curtain", has_shipped: true },
    { model: "zhonghong.vrf.indoor", name: "中央空调", category: "air-conditioner", has_shipped: false },
  ] } },
});
assert.match(cusZh, /智能窗帘/);
assert.match(cusZh, /空调温控/);
assert.doesNotMatch(cusZh, />curtain<|>air-conditioner</);
assert.doesNotMatch(cusZh, /undefined|NaN|\[object /);
const cusEn = Cus.render({ data: cusData, busy: new Set(), esc: P.esc, icon: P.icon, lang: "en", draft: {} });
assert.match(cusEn, />light</);
assert.doesNotMatch(cusEn, /undefined|NaN|\[object /);

// 7. root-view.js in zh and en
for (const l of ["zh", "en"]) {
  const rHtml = Root.render({
    data: {
      step: 3, host: "10.0.0.20", model: "lumi.gateway.mgl03", det: null,
      plan: { confirm_token: "I-UNDERSTAND", steps: [] }, confirm: "I-UNDERSTAND",
      result: { executed: true, message: "ok", results: [{ ok: true, description: "done", stdout: "", stderr: "" }] },
    },
    busy: false, esc: P.esc, icon: P.icon, t: strings(l),
  });
  assert.doesNotMatch(rHtml, /undefined|NaN|\[object |<p class="muted">ok<\/p>/);
}

console.log(JSON.stringify({ ok: true }));
"""
    r = subprocess.run(
        ["node", "--import", str(SHIM), "--input-type=module", "-e", script, str(FE)],
        capture_output=True,
        text=True,
        timeout=30,
    )
    assert r.returncode == 0, r.stderr + r.stdout
    assert json.loads(r.stdout.strip().splitlines()[-1]) == {"ok": True}
