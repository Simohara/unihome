// Lazy-loaded App-style Device Detail & Advanced Settings <dialog> view.

const L = {
  zh: {
    tab_control: "控制",
    tab_settings: "高级设置",
    tab_sensors: "状态与诊断",
    tab_link: "链路与信息",
    close: "关闭",
    online: "在线",
    offline: "离线",
    room_none: "未分配房间",
    power: "开关",
    on: "开启",
    off: "关闭",
    brightness: "亮度",
    color_temp: "色温",
    warm: "暖光",
    neutral: "自然光",
    cool: "冷白",
    rgb_color: "彩光颜色",
    effect: "灯效",
    hvac_mode: "运行模式",
    target_temp: "目标温度",
    current_temp: "当前温度",
    fan_mode: "风速模式",
    swing_mode: "扫风",
    preset_mode: "预设模式",
    position: "开合度",
    tilt: "角度",
    open: "打开",
    stop: "停止",
    close_cover: "关闭",
    fan_speed: "风速",
    oscillate: "摇头",
    humidity: "目标湿度",
    op_mode: "工作模式",
    start: "清扫",
    pause: "暂停",
    locate: "定位",
    dock: "回充",
    lock: "上锁",
    unlock: "解锁",
    confirm_unlock: "确认要远程解锁门锁吗？",
    volume: "音量",
    mute: "静音",
    source: "音源",
    play_pause: "播放/暂停",
    press: "执行",
    apply: "应用",
    speaker_title: "小爱语音与指令",
    speaker_text: "播报内容或执行指令（如：打开客厅灯）",
    speaker_play: "语音播报 (TTS)",
    speaker_exec: "静默/执行指令",
    speaker_wake: "唤醒",
    speaker_silent: "静默回复",
    speaker_send: "发送",
    speaker_ok: "已发送到小爱音箱",
    primary_ctl: "主控面板",
    other_ctl: "附加控制",
    no_controls: "该设备没有可直接控制的实体，请查看「高级设置」或「状态与诊断」。",
    cfg_title: "设备功能与参数设置",
    cfg_hint: "对应米家 App 的「更多设置 / 设备功能设置」（上电状态、指示灯、童锁、延时、灵敏度等）。已禁用的扩展实体也可通过 MIoT 直连实时调节。",
    cfg_empty: "该设备在当前规格下没有可调的配置参数实体。",
    miot_direct: "MIoT 直连",
    disabled_ent: "HA 未启用",
    ha_more: "在 HA 中打开 / 历史记录",
    ha_btn: "HA 详情",
    disp_title: "传感器与控制显示微调",
    disp_binary: "二值展示",
    disp_bool: "开/关状态",
    disp_text: "文本描述",
    disp_both: "双实体",
    disp_dead_zone: "死区阈值",
    disp_reverse: "反转方向",
    tools_title: "规格与型号定制",
    spec_refresh: "刷新设备 MIoT 规格",
    customizes_btn: "编辑此型号定制规则",
    raw_title: "MIoT 原始属性 / 动作调试",
    raw_read: "读取属性",
    raw_write: "写入属性",
    raw_action: "调用动作",
    raw_siid: "服务 SIID",
    raw_piid: "属性 PIID / 动作 AIID",
    raw_val: "值或 JSON 参数（如 true、50 或 [1,\"hi\"]）",
    raw_res: "返回结果",
    sens_title: "实时状态与传感器",
    sens_empty: "暂无传感器或状态实体。",
    diag_title: "设备诊断信息",
    path_select: "路由链路选择（优先自动 / 手动固定）",
    path_auto: "自动（延迟与可用性最优）",
    path_list: "可用传输路径",
    path_cur: "当前使用",
    path_pinned: "已固定",
    fallbacks: "降级备用顺序",
    circuit_open: "熔断保护中",
    info_title: "硬件与协议信息",
    did: "设备 ID (DID)",
    model: "型号",
    urn: "MIoT URN",
    fw: "固件版本",
    protocol: "接入协议",
    ip: "局域网 IP",
    mac: "MAC 地址",
    bindkey: "蓝牙密钥 (Bindkey)",
    key_set: "已配置",
    key_missing: "缺失（点击前往配置）",
    latency: "链路延迟",
    copy: "复制",
    copied: "已复制",
    saved: "已应用",
    sent: "指令已下发",
    spec: "MIoT 规格",
    ms: "毫秒",
  },
  en: {
    tab_control: "Controls",
    tab_settings: "Advanced Settings",
    tab_sensors: "Status & Diag",
    tab_link: "Link & Info",
    close: "Close",
    online: "Online",
    offline: "Offline",
    room_none: "Unassigned",
    power: "Power",
    on: "On",
    off: "Off",
    brightness: "Brightness",
    color_temp: "Color Temperature",
    warm: "Warm",
    neutral: "Neutral",
    cool: "Cool",
    rgb_color: "Color",
    effect: "Effect",
    hvac_mode: "HVAC Mode",
    target_temp: "Target Temperature",
    current_temp: "Current",
    fan_mode: "Fan Mode",
    swing_mode: "Swing Mode",
    preset_mode: "Preset Mode",
    position: "Position",
    tilt: "Tilt",
    open: "Open",
    stop: "Stop",
    close_cover: "Close",
    fan_speed: "Speed",
    oscillate: "Oscillate",
    humidity: "Target Humidity",
    op_mode: "Operation Mode",
    start: "Start",
    pause: "Pause",
    locate: "Locate",
    dock: "Dock",
    lock: "Lock",
    unlock: "Unlock",
    confirm_unlock: "Unlock this smart lock remotely?",
    volume: "Volume",
    mute: "Mute",
    source: "Source",
    play_pause: "Play / Pause",
    press: "Trigger",
    apply: "Apply",
    speaker_title: "XiaoAI Voice & Command",
    speaker_text: "Text to speak or command to execute",
    speaker_play: "Speak (TTS)",
    speaker_exec: "Execute Command",
    speaker_wake: "Wake Up",
    speaker_silent: "Silent reply",
    speaker_send: "Send",
    speaker_ok: "Sent to XiaoAI speaker",
    primary_ctl: "Primary Control",
    other_ctl: "Additional Controls",
    no_controls: "No direct control entities on this device. Check Advanced Settings or Status & Diagnostics.",
    cfg_title: "Device Function & Config Settings",
    cfg_hint: "App-style advanced device settings (power-on state, indicator LED, child lock, delay-off, radar sensitivity, etc.). Disabled entities with MIoT IDs can still be adjusted directly.",
    cfg_empty: "No configurable parameter entities found for this device.",
    miot_direct: "MIoT Direct",
    disabled_ent: "Disabled in HA",
    ha_more: "Open HA History & Entity Settings",
    ha_btn: "HA Info",
    disp_title: "Display & Sensor Tuning",
    disp_binary: "Binary format",
    disp_bool: "On/Off state",
    disp_text: "Text label",
    disp_both: "Both",
    disp_dead_zone: "Dead zone",
    disp_reverse: "Reverse direction",
    tools_title: "Spec & Model Customizes",
    spec_refresh: "Refresh Device MIoT Spec",
    customizes_btn: "Edit Model Customizes",
    raw_title: "MIoT Raw Property / Action Debug",
    raw_read: "Get Prop",
    raw_write: "Set Prop",
    raw_action: "Call Action",
    raw_siid: "SIID",
    raw_piid: "PIID / AIID",
    raw_val: "Value or JSON params (e.g. true, 50, [1,\"hi\"])",
    raw_res: "Response",
    sens_title: "Live Status & Sensors",
    sens_empty: "No sensor or status entities.",
    diag_title: "Diagnostic Entities",
    path_select: "Routing Policy (Auto / Manual Pin)",
    path_auto: "Auto (fastest healthy path)",
    path_list: "Available Transport Paths",
    path_cur: "Active",
    path_pinned: "Pinned",
    fallbacks: "Fallback chain",
    circuit_open: "Circuit Open",
    info_title: "Hardware & Protocol Info",
    did: "Device ID (DID)",
    model: "Model",
    urn: "MIoT URN",
    fw: "Firmware",
    protocol: "Protocol",
    ip: "IP Address",
    mac: "MAC Address",
    bindkey: "BLE Bindkey",
    key_set: "Configured",
    key_missing: "Missing (click to set)",
    latency: "Path Latency",
    copy: "Copy",
    copied: "Copied",
    saved: "Applied",
    sent: "Command sent",
    spec: "MIoT Spec",
    ms: "ms",
  },
};

function loc(lang) {
  return lang && lang.startsWith("zh") ? L.zh : L.en;
}

function escHtml(v) {
  return String(v ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
}

const fmtMs = (v) => (v == null || isNaN(v) ? "–" : v < 10 ? Number(v).toFixed(1) : Math.round(v));

const DEV_CSS = `
dialog.dev-dlg{padding:0;border:1px solid var(--uh-div);border-radius:20px;background:var(--uh-s0);color:var(--primary-text-color);width:min(94vw,600px);max-width:600px;max-height:min(88dvh,840px);box-shadow:var(--uh-elev);margin:auto;overflow:hidden}
dialog.dev-dlg[open]{display:flex;flex-direction:column}
dialog.dev-dlg:modal{overscroll-behavior:contain}
dialog.dev-dlg::backdrop{background:rgba(15,23,42,.48);backdrop-filter:blur(4px);overflow:hidden;overscroll-behavior:contain}
.dlg-hd{display:flex;align-items:center;gap:12px;padding:16px 18px 12px;background:var(--uh-s1);border-bottom:1px solid var(--uh-div);flex:none}
.dlg-hd .di{width:44px;height:44px;border-radius:14px;display:flex;align-items:center;justify-content:center;background:color-mix(in oklab,var(--uh-sec) 12%,transparent);color:var(--uh-sec);flex:none}
.dlg-hd .di.hk-light{color:var(--uh-hkl,var(--uh-pri));background:color-mix(in oklab,var(--uh-hkl,var(--uh-pri)) 14%,transparent)}
.dlg-hd .di.hk-clim{color:var(--uh-hkc,var(--uh-pri));background:color-mix(in oklab,var(--uh-hkc,var(--uh-pri)) 14%,transparent)}
.dlg-hd .di.hk-sec{color:var(--uh-hks,var(--uh-ok));background:color-mix(in oklab,var(--uh-hks,var(--uh-ok)) 14%,transparent)}
.dlg-hd .di.hk-sw{color:var(--uh-pri);background:var(--uh-soft)}
.dlg-hd .di.act{background:var(--uh-pri);color:#fff}
.dlg-hd .di.act.hk-light{background:var(--uh-hkl,var(--uh-pri));color:#fff}
.dlg-hd .di.act.hk-clim{background:var(--uh-hkc,var(--uh-pri));color:#fff}
.dlg-hd .di.act.hk-sec{background:var(--uh-hks,var(--uh-ok));color:#fff}
.dlg-hd-txt{flex:1;min-inline-size:0}
.dlg-hd h1{font-size:17px;font-weight:600;margin:0;line-height:1.25;overflow:hidden;text-overflow:ellipsis;white-space:nowrap}
.dlg-hd .dlg-sub{display:flex;align-items:center;gap:6px;flex-wrap:wrap;margin-top:4px;font-size:12px;color:var(--uh-sec)}
.dev-tabs{display:flex;gap:4px;padding:0 14px;background:var(--uh-s1);border-bottom:1px solid var(--uh-div);overflow-x:auto;flex:none;scrollbar-width:thin}
.dev-tabs [role="tab"]{position:relative;flex:none;display:inline-flex;align-items:center;gap:6px;background:none;border:0;color:var(--uh-sec);font:inherit;font-size:13.5px;font-weight:500;padding:11px 12px;cursor:pointer;white-space:nowrap}
.dev-tabs [role="tab"]:hover{color:var(--primary-text-color)}
.dev-tabs [role="tab"][aria-selected="true"]{color:var(--uh-pri);font-weight:600}
.dev-tabs [role="tab"][aria-selected="true"]::after{content:"";position:absolute;left:10px;right:10px;bottom:0;border-block-end:2.5px solid currentColor;border-radius:2px}
.dev-tabs .tcnt{font-size:11px;padding:1px 6px;border-radius:999px;background:color-mix(in oklab,currentColor 11%,transparent);font-variant-numeric:tabular-nums}
.dlg-body{flex:1;min-height:0;overflow-y:auto;padding:16px 18px 22px;display:grid;gap:14px;align-content:start;overscroll-behavior:contain}
.dev-sec{background:var(--uh-s1);border:1px solid var(--uh-div);border-radius:16px;padding:14px 16px;display:grid;gap:12px}
.dev-sec h3{font-size:14px;font-weight:600;margin:0;display:flex;align-items:center;gap:8px;flex-wrap:wrap}
.dev-sec h3 .sp{flex:1}
.dev-row{display:grid;gap:8px;padding:10px 0;border-top:1px solid var(--uh-div)}
.dev-row:first-of-type{border-top:0;padding-top:2px}
.dev-row-top{display:flex;align-items:center;gap:10px;min-inline-size:0}
.dev-row-info{flex:1;min-inline-size:0;display:grid;gap:2px}
.dev-row-info b{font-size:13.5px;font-weight:500;overflow:hidden;text-overflow:ellipsis;white-space:nowrap}
.dev-row-info small{font-size:11.5px;color:var(--uh-sec);display:flex;align-items:center;gap:6px;flex-wrap:wrap}
.dev-srow{display:flex;align-items:center;gap:10px;font-size:13px}
.dev-srow .lbl{color:var(--uh-sec);min-width:68px;font-size:12.5px}
.dev-srow input[type=range]{flex:1;min-width:110px;min-height:0;height:6px;padding:0;border:0;accent-color:var(--uh-pri);cursor:pointer}
.dev-srow input[type=range].kt{height:8px;border-radius:999px;background:linear-gradient(90deg,hsl(32 95% 74%),#fff,hsl(208 90% 78%))}
.dev-srow output{min-width:52px;text-align:right;font-variant-numeric:tabular-nums;font-weight:500;font-size:12.5px}
.dev-color{width:46px;height:32px;min-height:0;padding:2px;border-radius:8px;cursor:pointer}
.dev-presets{display:flex;flex-wrap:wrap;gap:6px}
.dev-step{display:inline-flex;align-items:center;gap:6px}
.dev-val{font-size:14px;font-weight:600;font-variant-numeric:tabular-nums;white-space:nowrap}
.raw-grid{display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:10px}
@media (max-width:600px){
  dialog.dev-dlg{width:100vw;max-width:100vw;max-height:90dvh;margin:auto 0 0 0;border-radius:20px 20px 0 0}
  .dlg-body{padding:14px 14px 20px}
  .raw-grid{grid-template-columns:1fr}
}
@media (forced-colors:active){
  dialog.dev-dlg{border:2px solid CanvasText}
  .dev-sec{border:1px solid CanvasText}
  .dev-tabs [role="tab"][aria-selected="true"]{color:Highlight}
  .dev-tabs [role="tab"][aria-selected="true"]::after{border-block-end:3px solid Highlight}
}
`;

export function ensureDeviceStyle(root) {
  if (typeof document === "undefined" || !root || !root.querySelector) return;
  if (root.querySelector("style[data-uh-dev]")) return;
  const st = document.createElement("style");
  st.setAttribute("data-uh-dev", "1");
  st.textContent = DEV_CSS;
  root.appendChild(st);
}

export function initDialog(dlg, panel) {
  if (!dlg || dlg._uhInit) return;
  dlg._uhInit = true;
  dlg.addEventListener("close", () => {
    if (panel._s.devDid) {
      panel._s.devDid = "";
      panel._s.devTab = "";
    }
    dlg.innerHTML = "";
  });
  if (typeof HTMLDialogElement === "undefined" || !("closedBy" in HTMLDialogElement.prototype)) {
    dlg.addEventListener("click", (ev) => {
      if (ev.target !== dlg) return;
      const r = dlg.getBoundingClientRect();
      if (ev.clientX < r.left || ev.clientX > r.right || ev.clientY < r.top || ev.clientY > r.bottom) dlg.close();
    });
  }
  dlg.addEventListener("keydown", (ev) => {
    const tab = ev.target && ev.target.closest && ev.target.closest('[role="tab"]');
    if (!tab || (ev.key !== "ArrowRight" && ev.key !== "ArrowLeft")) return;
    ev.preventDefault();
    const order = ["control", "settings", "sensors", "link"];
    const idx = order.indexOf(tab.dataset.tab);
    if (idx < 0) return;
    const next = order[(idx + (ev.key === "ArrowRight" ? 1 : order.length - 1)) % order.length];
    panel._s.devTab = next;
    panel._render();
    requestAnimationFrame(() => { const n = dlg.querySelector(`#uh-tab-${next}`); if (n) n.focus(); });
  });
}

function rgbToHex(rgb) {
  if (!Array.isArray(rgb) || rgb.length < 3) return "#ffffff";
  return "#" + rgb.slice(0, 3).map((n) => Math.max(0, Math.min(255, Number(n) || 0)).toString(16).padStart(2, "0")).join("");
}

function hexToRgb(hex) {
  const m = /^#?([0-9a-f]{6})$/i.exec(String(hex || "").trim());
  if (!m) return [255, 255, 255];
  const v = parseInt(m[1], 16);
  return [(v >> 16) & 255, (v >> 8) & 255, v & 255];
}

function parseJsonOrPrim(raw) {
  const s = String(raw ?? "").trim();
  if (s === "true") return true;
  if (s === "false") return false;
  if (s === "null") return null;
  if (s !== "" && !isNaN(Number(s))) return Number(s);
  if ((s.startsWith("[") && s.endsWith("]")) || (s.startsWith("{") && s.endsWith("}")) || (s.startsWith('"') && s.endsWith('"'))) {
    try { return JSON.parse(s); } catch (e) { /* treat as string */ }
  }
  return s;
}

function entState(panel, e) {
  if (panel && typeof panel._entState === "function") return panel._entState(e);
  return { state: e.cur_val != null ? String(e.cur_val) : "unknown", attributes: {} };
}

function miotTag(e) {
  if (e.siid == null) return "";
  if (e.aiid != null) return `S${e.siid}.A${e.aiid}`;
  if (e.piid != null) return `S${e.siid}.P${e.piid}`;
  return "";
}

function haInfoBtn(e, esc, icon, s) {
  if (!e.entity_id) return "";
  return `<button type="button" class="icb" data-a="lazy" data-mod="device" data-fn="more_info" data-eid="${esc(e.entity_id)}" title="${esc(s.ha_more)}" aria-label="${esc(s.ha_more)}">${icon("information-outline", 15)}</button>`;
}

function renderControlEntity(dev, e, st, s, esc, icon) {
  const a = st.attributes || {};
  const eid = e.entity_id || "";
  const activeInHa = !!eid && !e.disabled && st.state !== "unavailable";
  const disHa = !eid ? "disabled" : "";
  const did = dev.did;
  const specId = miotTag(e);

  const miotDirectToggle = (curBool) => `<button type="button" class="tog ${curBool ? "on" : ""}" aria-pressed="${!!curBool}" data-a="lazy" data-mod="device" data-fn="miot_toggle" data-did="${esc(did)}" data-siid="${e.siid}" data-piid="${e.piid}" data-cur="${curBool ? "1" : "0"}"></button>`;

  const rowWrap = (rightCtrl, extraHtml = "") => `<div class="dev-row">
    <div class="dev-row-top">
      <div class="dev-row-info">
        <b>${esc(e.name)}</b>
        <small>${e.platform ? `<span class="cat-tag">${esc(e.platform)}</span>` : ""}${specId ? `<code>${esc(specId)}</code>` : ""}${!activeInHa && e.siid != null ? `<span class="pill pri">${esc(s.miot_direct)}</span>` : ""}${e.disabled ? `<span class="pill warn">${esc(s.disabled_ent)}</span>` : ""}</small>
      </div>
      ${rightCtrl}
      ${haInfoBtn(e, esc, icon, s)}
    </div>
    ${extraHtml}
  </div>`;

  // Direct MIoT fallback when HA entity is disabled / not registered but MIoT props/actions exist
  if (!activeInHa && e.siid != null) {
    if (e.aiid != null && e.platform === "button") {
      return rowWrap(`<button type="button" class="btn sm" data-a="lazy" data-mod="device" data-fn="miot_action" data-did="${esc(did)}" data-siid="${e.siid}" data-aiid="${e.aiid}">${icon("gesture-tap-button", 15)}${esc(s.press)}</button>`);
    }
    if (e.piid != null) {
      if (Array.isArray(e.choices) && e.choices.length) {
        const cur = e.cur_val;
        const opts = e.choices.map((c) => `<option value="${esc(c.v)}" ${String(c.v) === String(cur) ? "selected" : ""}>${esc(c.l)}</option>`).join("");
        return rowWrap(`<select data-ch="dev_ctl" data-mode="miot_prop" data-did="${esc(did)}" data-siid="${e.siid}" data-piid="${e.piid}" data-vtype="${typeof e.choices[0].v}">${opts}</select>`);
      }
      if (e.platform === "number" || Array.isArray(e.vrange)) {
        const [mn, mx, step] = e.vrange || [0, 100, 1];
        const cur = e.cur_val != null ? Number(e.cur_val) : mn;
        const unit = e.unit ? ` ${esc(e.unit)}` : "";
        return rowWrap(`<span class="dev-val num">${esc(cur)}${unit}</span>`, `<div class="dev-srow"><input type="range" min="${mn}" max="${mx}" step="${step}" value="${esc(cur)}" data-preview="1" data-unit="${unit}" data-ch="dev_ctl" data-mode="miot_prop" data-did="${esc(did)}" data-siid="${e.siid}" data-piid="${e.piid}" data-vtype="number"><output>${esc(cur)}${unit}</output></div>`);
      }
      if (e.platform === "switch" || e.platform === "light" || typeof e.cur_val === "boolean") {
        const on = e.cur_val === true || e.cur_val === 1 || st.state === "on";
        return rowWrap(miotDirectToggle(on));
      }
    }
  }

  switch (e.platform) {
    case "light": {
      const on = st.state === "on";
      const modes = Array.isArray(a.supported_color_modes) ? a.supported_color_modes : [];
      const hasBr = a.brightness != null || modes.some((m) => m !== "onoff");
      const br = a.brightness != null ? Math.round((a.brightness / 255) * 100) : (on ? 100 : 0);
      let minK = a.min_color_temp_kelvin, maxK = a.max_color_temp_kelvin;
      if (!minK && a.max_mireds) minK = Math.round(1000000 / a.max_mireds);
      if (!maxK && a.min_mireds) maxK = Math.round(1000000 / a.min_mireds);
      const curK = a.color_temp_kelvin || (a.color_temp ? Math.round(1000000 / a.color_temp) : (minK && maxK ? Math.round((minK + maxK) / 2) : null));
      const hasKt = (modes.includes("color_temp") || curK != null) && minK && maxK && maxK > minK;
      const hasRgb = modes.some((m) => ["rgb", "rgbw", "rgbww", "hs", "xy"].includes(m)) || Array.isArray(a.rgb_color);
      const effects = Array.isArray(a.effect_list) ? a.effect_list : [];
      const clampK = (k) => Math.max(minK, Math.min(maxK, k));
      let extra = "";
      if (hasBr) {
        extra += `<div class="dev-srow"><span class="lbl">${esc(s.brightness)}</span><input type="range" min="1" max="100" value="${br || 1}" ${disHa} data-preview="1" data-unit="%" data-ch="dev_ctl" data-mode="light_br" data-eid="${esc(eid)}"><output>${br}%</output></div>`;
      }
      if (hasKt) {
        const kv = clampK(curK || minK);
        const presets = [[2700, s.warm], [4000, s.neutral], [5700, s.cool]].map(([k, l]) => `<button type="button" class="btn sm" ${disHa} data-a="lazy" data-mod="device" data-fn="light_kt" data-eid="${esc(eid)}" data-k="${clampK(k)}">${esc(l)} ${clampK(k)}K</button>`).join("");
        extra += `<div class="dev-srow"><span class="lbl">${esc(s.color_temp)}</span><input class="kt" type="range" min="${minK}" max="${maxK}" step="50" value="${kv}" ${disHa} data-preview="1" data-unit="K" data-ch="dev_ctl" data-mode="light_kt" data-eid="${esc(eid)}"><output>${kv}K</output></div><div class="dev-presets">${presets}</div>`;
      }
      if (hasRgb) {
        extra += `<div class="dev-srow"><span class="lbl">${esc(s.rgb_color)}</span><input class="dev-color" type="color" value="${rgbToHex(a.rgb_color)}" ${disHa} data-ch="dev_ctl" data-mode="light_rgb" data-eid="${esc(eid)}"><span class="muted num">${Array.isArray(a.rgb_color) ? esc(a.rgb_color.join(", ")) : ""}</span></div>`;
      }
      if (effects.length) {
        extra += `<div class="dev-srow"><span class="lbl">${esc(s.effect)}</span><select ${disHa} data-ch="dev_ctl" data-mode="light_fx" data-eid="${esc(eid)}" style="flex:1">${effects.map((fx) => `<option value="${esc(fx)}" ${fx === a.effect ? "selected" : ""}>${esc(fx)}</option>`).join("")}</select></div>`;
      }
      return rowWrap(`<button type="button" class="tog ${on ? "on" : ""}" ${disHa} aria-pressed="${on}" data-a="svc" data-domain="light" data-svc="${on ? "turn_off" : "turn_on"}" data-eid="${esc(eid)}"></button>`, extra);
    }
    case "climate": {
      const on = st.state !== "off" && st.state !== "unavailable" && st.state !== "unknown";
      const hvacModes = Array.isArray(a.hvac_modes) ? a.hvac_modes : [];
      const minT = a.min_temp ?? 16, maxT = a.max_temp ?? 30, step = a.target_temp_step ?? 0.5;
      const curT = a.temperature;
      let extra = "";
      if (curT != null || a.current_temperature != null) {
        const tv = curT != null ? Number(curT) : 24;
        extra += `<div class="dev-srow"><span class="lbl">${esc(s.target_temp)}</span>
          <div class="dev-step"><button type="button" class="icb" ${disHa} data-a="lazy" data-mod="device" data-fn="clim_step" data-eid="${esc(eid)}" data-val="${Math.max(minT, tv - step)}">${icon("minus", 14)}</button>
          <output style="min-width:44px;text-align:center">${esc(tv)}°</output>
          <button type="button" class="icb" ${disHa} data-a="lazy" data-mod="device" data-fn="clim_step" data-eid="${esc(eid)}" data-val="${Math.min(maxT, tv + step)}">${icon("plus", 14)}</button></div>
          <input type="range" min="${minT}" max="${maxT}" step="${step}" value="${tv}" ${disHa} data-preview="1" data-unit="°" data-ch="dev_ctl" data-mode="clim_temp" data-eid="${esc(eid)}">
          ${a.current_temperature != null ? `<span class="muted num">${esc(s.current_temp)} ${esc(a.current_temperature)}°</span>` : ""}</div>`;
      }
      if (hvacModes.length) {
        extra += `<div class="dev-presets">${hvacModes.map((m) => `<button type="button" class="btn sm ${st.state === m ? "pri" : ""}" ${disHa} data-a="lazy" data-mod="device" data-fn="clim_mode" data-eid="${esc(eid)}" data-mode="${esc(m)}">${esc(m)}</button>`).join("")}</div>`;
      }
      const sels = [
        ["fan_modes", "fan_mode", s.fan_mode, "clim_fan"],
        ["swing_modes", "swing_mode", s.swing_mode, "clim_swing"],
        ["preset_modes", "preset_mode", s.preset_mode, "clim_preset"],
      ];
      for (const [listK, curK, lbl, modeFn] of sels) {
        if (Array.isArray(a[listK]) && a[listK].length) {
          extra += `<div class="dev-srow"><span class="lbl">${esc(lbl)}</span><select ${disHa} data-ch="dev_ctl" data-mode="${modeFn}" data-eid="${esc(eid)}" style="flex:1">${a[listK].map((v) => `<option value="${esc(v)}" ${v === a[curK] ? "selected" : ""}>${esc(v)}</option>`).join("")}</select></div>`;
        }
      }
      return rowWrap(`<button type="button" class="tog ${on ? "on" : ""}" ${disHa} aria-pressed="${on}" data-a="svc" data-domain="climate" data-svc="${on ? "turn_off" : "turn_on"}" data-eid="${esc(eid)}"></button>`, extra);
    }
    case "cover": {
      const pos = a.current_position;
      const tilt = a.current_tilt_position;
      const btns = `<div class="icbs"><button type="button" class="btn sm" ${disHa} data-a="svc" data-domain="cover" data-svc="open_cover" data-eid="${esc(eid)}">${icon("arrow-up", 14)}${esc(s.open)}</button><button type="button" class="btn sm" ${disHa} data-a="svc" data-domain="cover" data-svc="stop_cover" data-eid="${esc(eid)}">${icon("stop", 14)}${esc(s.stop)}</button><button type="button" class="btn sm" ${disHa} data-a="svc" data-domain="cover" data-svc="close_cover" data-eid="${esc(eid)}">${icon("arrow-down", 14)}${esc(s.close_cover)}</button></div>`;
      let extra = "";
      if (pos != null) extra += `<div class="dev-srow"><span class="lbl">${esc(s.position)}</span><input type="range" min="0" max="100" value="${pos}" ${disHa} data-preview="1" data-unit="%" data-ch="dev_ctl" data-mode="cover_pos" data-eid="${esc(eid)}"><output>${pos}%</output></div>`;
      if (tilt != null) extra += `<div class="dev-srow"><span class="lbl">${esc(s.tilt)}</span><input type="range" min="0" max="100" value="${tilt}" ${disHa} data-preview="1" data-unit="%" data-ch="dev_ctl" data-mode="cover_tilt" data-eid="${esc(eid)}"><output>${tilt}%</output></div>`;
      return rowWrap(btns, extra);
    }
    case "fan": {
      const on = st.state === "on";
      let extra = "";
      if (a.percentage != null) {
        extra += `<div class="dev-srow"><span class="lbl">${esc(s.fan_speed)}</span><input type="range" min="0" max="100" step="${a.percentage_step || 1}" value="${a.percentage}" ${disHa} data-preview="1" data-unit="%" data-ch="dev_ctl" data-mode="fan_pct" data-eid="${esc(eid)}"><output>${a.percentage}%</output></div>`;
      }
      if (a.oscillating != null) {
        extra += `<div class="dev-srow"><span class="lbl">${esc(s.oscillate)}</span><button type="button" class="tog ${a.oscillating ? "on" : ""}" ${disHa} aria-pressed="${!!a.oscillating}" data-a="lazy" data-mod="device" data-fn="fan_osc" data-eid="${esc(eid)}" data-cur="${a.oscillating ? "1" : "0"}"></button></div>`;
      }
      if (Array.isArray(a.preset_modes) && a.preset_modes.length) {
        extra += `<div class="dev-srow"><span class="lbl">${esc(s.preset_mode)}</span><select ${disHa} data-ch="dev_ctl" data-mode="fan_preset" data-eid="${esc(eid)}" style="flex:1">${a.preset_modes.map((v) => `<option value="${esc(v)}" ${v === a.preset_mode ? "selected" : ""}>${esc(v)}</option>`).join("")}</select></div>`;
      }
      return rowWrap(`<button type="button" class="tog ${on ? "on" : ""}" ${disHa} aria-pressed="${on}" data-a="svc" data-domain="fan" data-svc="${on ? "turn_off" : "turn_on"}" data-eid="${esc(eid)}"></button>`, extra);
    }
    case "humidifier": {
      const on = st.state === "on";
      let extra = "";
      if (a.humidity != null) {
        extra += `<div class="dev-srow"><span class="lbl">${esc(s.humidity)}</span><input type="range" min="${a.min_humidity ?? 30}" max="${a.max_humidity ?? 80}" value="${a.humidity}" ${disHa} data-preview="1" data-unit="%" data-ch="dev_ctl" data-mode="hum_pct" data-eid="${esc(eid)}"><output>${a.humidity}%</output></div>`;
      }
      if (Array.isArray(a.available_modes) && a.available_modes.length) {
        extra += `<div class="dev-srow"><span class="lbl">${esc(s.op_mode)}</span><select ${disHa} data-ch="dev_ctl" data-mode="hum_mode" data-eid="${esc(eid)}" style="flex:1">${a.available_modes.map((v) => `<option value="${esc(v)}" ${v === a.mode ? "selected" : ""}>${esc(v)}</option>`).join("")}</select></div>`;
      }
      return rowWrap(`<button type="button" class="tog ${on ? "on" : ""}" ${disHa} aria-pressed="${on}" data-a="svc" data-domain="humidifier" data-svc="${on ? "turn_off" : "turn_on"}" data-eid="${esc(eid)}"></button>`, extra);
    }
    case "water_heater": {
      let extra = "";
      if (a.temperature != null) {
        extra += `<div class="dev-srow"><span class="lbl">${esc(s.target_temp)}</span><input type="range" min="${a.min_temp ?? 30}" max="${a.max_temp ?? 75}" value="${a.temperature}" ${disHa} data-preview="1" data-unit="°" data-ch="dev_ctl" data-mode="wh_temp" data-eid="${esc(eid)}"><output>${a.temperature}°</output></div>`;
      }
      if (Array.isArray(a.operation_list) && a.operation_list.length) {
        extra += `<div class="dev-srow"><span class="lbl">${esc(s.op_mode)}</span><select ${disHa} data-ch="dev_ctl" data-mode="wh_mode" data-eid="${esc(eid)}" style="flex:1">${a.operation_list.map((v) => `<option value="${esc(v)}" ${v === a.current_operation ? "selected" : ""}>${esc(v)}</option>`).join("")}</select></div>`;
      }
      return rowWrap(`<span class="pill">${esc(st.state)}</span>`, extra);
    }
    case "vacuum": {
      const cmds = [
        ["start", "play", s.start],
        ["pause", "pause", s.pause],
        ["stop", "stop", s.stop],
        ["locate", "radar", s.locate],
        ["return_to_base", "home-import-outline", s.dock],
      ];
      let extra = `<div class="dev-presets">${cmds.map(([svc, ic, lbl]) => `<button type="button" class="btn sm" ${disHa} data-a="svc" data-domain="vacuum" data-svc="${svc}" data-eid="${esc(eid)}">${icon(ic, 14)}${esc(lbl)}</button>`).join("")}</div>`;
      if (Array.isArray(a.fan_speed_list) && a.fan_speed_list.length) {
        extra += `<div class="dev-srow"><span class="lbl">${esc(s.fan_speed)}</span><select ${disHa} data-ch="dev_ctl" data-mode="vac_speed" data-eid="${esc(eid)}" style="flex:1">${a.fan_speed_list.map((v) => `<option value="${esc(v)}" ${v === a.fan_speed ? "selected" : ""}>${esc(v)}</option>`).join("")}</select></div>`;
      }
      return rowWrap(`<span class="pill pri">${esc(st.state)}${a.battery_level != null ? ` · ${a.battery_level}%` : ""}</span>`, extra);
    }
    case "lock": {
      const locked = st.state === "locked";
      const btn = locked
        ? `<button type="button" class="btn sm" ${disHa} data-a="svc" data-domain="lock" data-svc="unlock" data-eid="${esc(eid)}" data-confirm="confirm_unlock">${icon("lock-open-variant", 14)}${esc(s.unlock)}</button>`
        : `<button type="button" class="btn pri sm" ${disHa} data-a="svc" data-domain="lock" data-svc="lock" data-eid="${esc(eid)}">${icon("lock", 14)}${esc(s.lock)}</button>`;
      return rowWrap(btn);
    }
    case "media_player": {
      const vol = a.volume_level != null ? Math.round(a.volume_level * 100) : null;
      const btns = `<div class="icbs"><button type="button" class="btn sm" ${disHa} data-a="svc" data-domain="media_player" data-svc="media_play_pause" data-eid="${esc(eid)}">${icon(st.state === "playing" ? "pause" : "play", 14)}${esc(s.play_pause)}</button><button type="button" class="icb" ${disHa} data-a="svc" data-domain="media_player" data-svc="media_stop" data-eid="${esc(eid)}" aria-label="${esc(s.stop)}">${icon("stop", 14)}</button></div>`;
      let extra = "";
      if (vol != null) extra += `<div class="dev-srow"><span class="lbl">${esc(s.volume)}</span><input type="range" min="0" max="100" value="${vol}" ${disHa} data-preview="1" data-unit="%" data-ch="dev_ctl" data-mode="mp_vol" data-eid="${esc(eid)}"><output>${vol}%</output></div>`;
      if (a.is_volume_muted != null) extra += `<div class="dev-srow"><span class="lbl">${esc(s.mute)}</span><button type="button" class="tog ${a.is_volume_muted ? "on" : ""}" ${disHa} aria-pressed="${!!a.is_volume_muted}" data-a="lazy" data-mod="device" data-fn="mp_mute" data-eid="${esc(eid)}" data-cur="${a.is_volume_muted ? "1" : "0"}"></button></div>`;
      if (Array.isArray(a.source_list) && a.source_list.length) extra += `<div class="dev-srow"><span class="lbl">${esc(s.source)}</span><select ${disHa} data-ch="dev_ctl" data-mode="mp_src" data-eid="${esc(eid)}" style="flex:1">${a.source_list.map((v) => `<option value="${esc(v)}" ${v === a.source ? "selected" : ""}>${esc(v)}</option>`).join("")}</select></div>`;
      return rowWrap(btns, extra);
    }
    case "select": {
      const opts = Array.isArray(a.options) && a.options.length ? a.options : (Array.isArray(e.choices) ? e.choices.map((c) => c.l) : []);
      if (!opts.length) return rowWrap(`<span class="dev-val">${esc(st.state)}</span>`);
      return rowWrap(`<select ${disHa} data-ch="dev_ctl" data-mode="sel_opt" data-eid="${esc(eid)}" style="max-width:210px">${opts.map((v) => `<option value="${esc(v)}" ${String(v) === String(st.state) ? "selected" : ""}>${esc(v)}</option>`).join("")}</select>`);
    }
    case "number": {
      const mn = a.min ?? (e.vrange ? e.vrange[0] : 0), mx = a.max ?? (e.vrange ? e.vrange[1] : 100), step = a.step ?? (e.vrange ? e.vrange[2] : 1);
      const val = isNaN(Number(st.state)) ? mn : Number(st.state);
      const unit = a.unit_of_measurement || e.unit || "";
      const uTxt = unit ? ` ${esc(unit)}` : "";
      return rowWrap(`<span class="dev-val num">${esc(st.state)}${uTxt}</span>`, `<div class="dev-srow"><input type="range" min="${mn}" max="${mx}" step="${step}" value="${val}" ${disHa} data-preview="1" data-unit="${uTxt}" data-ch="dev_ctl" data-mode="num_val" data-eid="${esc(eid)}"><output>${esc(val)}${uTxt}</output></div>`);
    }
    case "button":
      return rowWrap(`<button type="button" class="btn sm" ${disHa} data-a="svc" data-domain="button" data-svc="press" data-eid="${esc(eid)}">${icon("gesture-tap-button", 15)}${esc(s.press)}</button>`);
    case "text":
      return rowWrap(`<span class="dev-val">${esc(st.state)}</span>`, `<div class="dev-srow"><input type="text" data-bind="lazy.device.txt_${esc(e.key)}" value="${esc(st.state === "unknown" || st.state === "unavailable" ? "" : st.state)}" style="flex:1"><button type="button" class="btn sm" ${disHa} data-a="lazy" data-mod="device" data-fn="text_set" data-eid="${esc(eid)}" data-key="${esc(e.key)}">${esc(s.apply)}</button></div>`);
    case "switch":
    case "valve":
    case "siren": {
      const on = st.state === "on";
      return rowWrap(`<button type="button" class="tog ${on ? "on" : ""}" ${disHa} aria-pressed="${on}" data-a="svc" data-domain="${esc(e.platform)}" data-svc="${on ? "turn_off" : "turn_on"}" data-eid="${esc(eid)}"></button>`);
    }
    default:
      return rowWrap(`<span class="dev-val">${esc(st.state)}</span>`);
  }
}

function renderDispBlock(dev, s, esc, icon) {
  const ents = (dev.entities || []).filter((e) => e.display);
  if (!ents.length) return "";
  const attrs = (e, opt) => `data-ch="dispset" data-did="${esc(dev.did)}" data-key="${esc(e.key)}" data-opt="${opt}"`;
  return `<section class="dev-sec"><h3>${icon("tune", 18)}${esc(s.disp_title)}</h3>
    ${ents.map((e) => {
      const v = e.display;
      const ctl = e.platform === "binary_sensor"
        ? `<select ${attrs(e, "binary")}>${["bool", "text", "both"].map((m) => `<option value="${m}" ${v.binary === m ? "selected" : ""}>${esc(s["disp_" + m])}</option>`).join("")}</select>`
        : `<div style="display:flex;align-items:center;gap:10px;flex-wrap:wrap"><label style="font-size:12.5px">${esc(s.disp_dead_zone)} <input type="number" min="0" max="5" value="${esc(v.dead_zone)}" ${attrs(e, "dead_zone")} style="width:62px">%</label><label style="display:inline-flex;align-items:center;gap:6px;font-size:12.5px"><input type="checkbox" ${v.reverse ? "checked" : ""} ${attrs(e, "reverse")}>${esc(s.disp_reverse)}</label></div>`;
      return `<div class="dev-row"><div class="dev-row-top"><div class="dev-row-info"><b>${esc(e.name)}</b></div>${ctl}</div></div>`;
    }).join("")}</section>`;
}

export function renderDeviceDialog({ dev, panel, esc = escHtml, icon, sparkline, localityOf, deviceType, deviceIcon, KIND_ICONS, lang, tab, draft, busy }) {
  const s = loc(lang);
  const d = draft || {};
  const ents = dev.entities || [];
  const cfgEnts = ents.filter((e) => e.entity_category === "config");
  const diagEnts = ents.filter((e) => e.entity_category === "diagnostic");
  const sensEnts = ents.filter((e) => e.entity_category !== "config" && e.entity_category !== "diagnostic" && ["sensor", "binary_sensor", "event"].includes(e.platform));
  const ctlEnts = ents.filter((e) => e.entity_category !== "config" && e.entity_category !== "diagnostic" && !["sensor", "binary_sensor", "event"].includes(e.platform));
  const isSpeaker = /wifispeaker|speaker|soundbox/i.test(dev.model || "") || ctlEnts.some((e) => e.platform === "media_player");
  const dispCount = ents.filter((e) => e.display).length;

  const prim = ctlEnts.find((e) => e.primary) || ctlEnts[0] || null;
  const primSt = prim ? entState(panel, prim) : { state: "unknown", attributes: {} };
  const active = dev.online && ["on", "open", "opening", "cleaning", "heat", "cool", "auto", "dry", "fan_only", "unlocked", "playing"].includes(primSt.state);
  const type = deviceType ? deviceType(dev) : "other";
  const tone = panel && typeof panel._hkTone === "function" ? panel._hkTone(dev, type) : "hk-sw";
  const locCode = localityOf ? localityOf(dev) : (dev.path ? "local" : "none");
  const whyText = panel && typeof panel._why === "function" ? panel._why(dev) : "";
  const pathLabel = (n) => (panel && typeof panel._pathLabel === "function" ? panel._pathLabel(n) : n);

  let activeTab = tab || (ctlEnts.length || isSpeaker ? "control" : (cfgEnts.length || dispCount ? "settings" : "sensors"));
  if (!["control", "settings", "sensors", "link"].includes(activeTab)) activeTab = "control";

  const tabs = [
    ["control", "tune", s.tab_control, ctlEnts.length],
    ["settings", "cog-outline", s.tab_settings, cfgEnts.length + dispCount],
    ["sensors", "thermometer", s.tab_sensors, sensEnts.length + diagEnts.length],
    ["link", "lan-connect", s.tab_link, (dev.paths || []).length],
  ];

  // 1. Controls tab
  const primHtml = prim ? `<section class="dev-sec"><h3>${icon("flash", 17)}${esc(s.primary_ctl)}</h3>${renderControlEntity(dev, prim, primSt, s, esc, icon)}</section>` : "";
  const otherCtl = ctlEnts.filter((e) => e !== prim);
  const otherHtml = otherCtl.length ? `<section class="dev-sec"><h3>${icon("tune", 17)}${esc(s.other_ctl)}</h3>${otherCtl.map((e) => renderControlEntity(dev, e, entState(panel, e), s, esc, icon)).join("")}</section>` : "";
  const speakerHtml = isSpeaker ? `<section class="dev-sec"><h3>${icon("speaker", 17)}${esc(s.speaker_title)}</h3>
    <div class="raw-grid">
      <label class="field span2"><span>${esc(s.speaker_text)}</span><input type="text" data-bind="lazy.device.spk_text" value="${esc(d.spk_text || "")}" placeholder="${esc(s.speaker_text)}"></label>
      <label class="field"><span>${esc(s.op_mode)}</span><select data-bind="lazy.device.spk_mode"><option value="play" ${d.spk_mode !== "execute" && d.spk_mode !== "wake_up" ? "selected" : ""}>${esc(s.speaker_play)}</option><option value="execute" ${d.spk_mode === "execute" ? "selected" : ""}>${esc(s.speaker_exec)}</option><option value="wake_up" ${d.spk_mode === "wake_up" ? "selected" : ""}>${esc(s.speaker_wake)}</option></select></label>
      <label class="tog-row" style="align-self:end"><input type="checkbox" class="sw" data-bind="lazy.device.spk_silent" ${d.spk_silent ? "checked" : ""}><span>${esc(s.speaker_silent)}</span></label>
    </div>
    <div><button type="button" class="btn pri sm" data-a="lazy" data-mod="device" data-fn="spk_send" data-did="${esc(dev.did)}">${icon("play", 15)}${esc(s.speaker_send)}</button></div>
  </section>` : "";
  const ctlPanel = primHtml || otherHtml || speakerHtml ? `${primHtml}${otherHtml}${speakerHtml}` : `<div class="empty" style="padding:28px 16px">${icon("tune", 36)}<p>${esc(s.no_controls)}</p></div>`;

  // 2. Advanced Settings tab (Mi Home App More Settings style)
  const cfgHtml = `<section class="dev-sec"><h3>${icon("cog-outline", 17)}${esc(s.cfg_title)}</h3>
    <p class="muted" style="margin:0;font-size:12.5px">${esc(s.cfg_hint)}</p>
    ${cfgEnts.length ? cfgEnts.map((e) => renderControlEntity(dev, e, entState(panel, e), s, esc, icon)).join("") : `<div class="muted" style="font-size:13px">${esc(s.cfg_empty)}</div>`}
  </section>`;
  const dispHtml = renderDispBlock(dev, s, esc, icon);
  const specBusy = busy && busy.has("spec:" + dev.did);
  const toolsHtml = `<section class="dev-sec"><h3>${icon("swap-horizontal", 17)}${esc(s.tools_title)}</h3>
    <div class="acts">
      <button type="button" class="btn sm" data-a="spec_refresh" data-did="${esc(dev.did)}" ${specBusy ? "disabled" : ""}>${icon("refresh", 15, specBusy ? "spin" : "")}${esc(s.spec_refresh)}</button>
      ${dev.model ? `<button type="button" class="btn pri sm" data-a="lazy" data-mod="device" data-fn="go_customizes" data-model="${esc(dev.model)}">${icon("tune", 15)}${esc(s.customizes_btn)}</button>` : ""}
    </div>
  </section>`;
  const rawHtml = `<details class="sub-card" data-bind="lazy.device.raw_open" ${d.raw_open ? "open" : ""}>
    <summary>${icon("console", 16)}<span>${esc(s.raw_title)}</span><span class="sp"></span>${icon("chevron-down", 18, "chev")}</summary>
    <div class="sub-card-body">
      <div class="raw-grid">
        <label class="field"><span>${esc(s.raw_siid)}</span><input type="number" min="1" max="999" data-bind="lazy.device.raw_siid" value="${esc(d.raw_siid ?? 2)}"></label>
        <label class="field"><span>${esc(s.raw_piid)}</span><input type="number" min="1" max="999" data-bind="lazy.device.raw_piid" value="${esc(d.raw_piid ?? 1)}"></label>
        <label class="field span2"><span>${esc(s.raw_val)}</span><input type="text" data-bind="lazy.device.raw_val" value="${esc(d.raw_val ?? "")}" placeholder="true / 50 / []"></label>
      </div>
      <div class="acts">
        <button type="button" class="btn sm" data-a="lazy" data-mod="device" data-fn="raw_get" data-did="${esc(dev.did)}">${esc(s.raw_read)}</button>
        <button type="button" class="btn pri sm" data-a="lazy" data-mod="device" data-fn="raw_set" data-did="${esc(dev.did)}">${esc(s.raw_write)}</button>
        <button type="button" class="btn sm" data-a="lazy" data-mod="device" data-fn="raw_act" data-did="${esc(dev.did)}">${esc(s.raw_action)}</button>
      </div>
      ${d.raw_out ? `<pre>${esc(d.raw_out)}</pre>` : ""}
    </div>
  </details>`;
  const setPanel = `${cfgHtml}${dispHtml}${toolsHtml}${rawHtml}`;

  // 3. Status & Diagnostics tab
  const renderStatRow = (e) => {
    const st = entState(panel, e);
    const a = st.attributes || {};
    const unit = a.unit_of_measurement || e.unit || "";
    const val = st.state !== "unknown" && st.state !== "unavailable" ? st.state : (e.cur_val != null ? String(e.cur_val) : st.state);
    const tag = miotTag(e);
    return `<div class="dev-row"><div class="dev-row-top">
      <div class="dev-row-info"><b>${esc(e.name)}</b><small><span class="cat-tag">${esc(e.platform)}</span>${tag ? `<code>${esc(tag)}</code>` : ""}${e.disabled ? `<span class="pill warn">${esc(s.disabled_ent)}</span>` : ""}</small></div>
      <span class="dev-val num">${esc(val)}${unit ? ` <small class="muted">${esc(unit)}</small>` : ""}</span>
      ${haInfoBtn(e, esc, icon, s)}
    </div></div>`;
  };
  const sensHtml = sensEnts.length ? `<section class="dev-sec"><h3>${icon("thermometer", 17)}${esc(s.sens_title)}</h3>${sensEnts.map(renderStatRow).join("")}</section>` : "";
  const diagHtml = diagEnts.length ? `<section class="dev-sec"><h3>${icon("information-outline", 17)}${esc(s.diag_title)}</h3>${diagEnts.map(renderStatRow).join("")}</section>` : "";
  const sensPanel = sensHtml || diagHtml ? `${sensHtml}${diagHtml}` : `<div class="empty" style="padding:28px 16px">${icon("thermometer", 36)}<p>${esc(s.sens_empty)}</p></div>`;

  // 4. Link & Device Info tab
  const paths = dev.paths || [];
  const pathOpts = [`<option value="">${esc(s.path_auto)}</option>`].concat(
    paths.map((p) => `<option value="${esc(p.name)}" ${dev.pinned === p.name ? "selected" : ""} ${p.available === false ? "disabled" : ""}>${esc(pathLabel(p.name))} · ${fmtMs(p.p50_ms)} ${esc(s.ms)}</option>`)
  );
  const pathSection = `<section class="dev-sec"><h3>${icon("lan-connect", 17)}${esc(s.path_list)}</h3>
    <label class="field"><span>${esc(s.path_select)}</span><select data-ch="pathset" data-did="${esc(dev.did)}">${pathOpts.join("")}</select></label>
    ${paths.map((p) => `<div class="row" style="padding:7px 4px">${icon((KIND_ICONS && KIND_ICONS[p.kind]) || "lan-connect", 17, "muted")}<div class="name"><b>${esc(pathLabel(p.name))}</b></div><span class="muted">${sparkline ? sparkline(p.history, 70, 20) : ""}</span><span class="num">${fmtMs(p.p50_ms)} ${esc(s.ms)}</span>${p.name === dev.path ? `<span class="pill ok">${icon("radiobox-marked", 12)}${esc(s.path_cur)}</span>` : ""}</div>`).join("")}
  </section>`;
  const bkPill = dev.bindkey === "set"
    ? `<span class="pill ok">${icon("key-variant", 13)}${esc(s.key_set)}</span>`
    : (dev.protocol === "ble" || dev.protocol === "mesh" || dev.bindkey ? `<button type="button" class="btn sm" data-a="lazy" data-mod="device" data-fn="go_keys">${icon("shield-key-outline", 14)}${esc(s.key_missing)}</button>` : "");
  const specUrl = dev.spec_url && /^https:\/\/home\.miot-spec\.com\//.test(dev.spec_url) ? dev.spec_url : "";
  const infoSection = `<section class="dev-sec"><h3>${icon("information-outline", 17)}${esc(s.info_title)}</h3>
    <div class="kv">
      <span>${esc(s.did)}</span><span><code>${esc(dev.did)}</code> <button type="button" class="btn sm" style="min-height:24px;padding:2px 8px;font-size:11.5px" data-a="lazy" data-mod="device" data-fn="copy_txt" data-txt="${esc(dev.did)}">${esc(s.copy)}</button></span>
      <span>${esc(s.model)}</span><span>${specUrl ? `<a class="speclnk" href="${esc(specUrl)}" target="_blank" rel="noopener noreferrer"><code>${esc(dev.model)}</code> · ${esc(s.spec)} ↗</a>` : `<code>${esc(dev.model || "–")}</code>`}</span>
      ${dev.urn ? `<span>${esc(s.urn)}</span><span><code>${esc(dev.urn)}</code></span>` : ""}
      ${dev.fw_version ? `<span>${esc(s.fw)}</span><span><code>${esc(dev.fw_version)}</code></span>` : ""}
      <span>${esc(s.protocol)}</span><span>${esc(dev.protocol || "–")}</span>
      ${dev.ip ? `<span>${esc(s.ip)}</span><span><code>${esc(dev.ip)}</code></span>` : ""}
      ${dev.mac ? `<span>${esc(s.mac)}</span><span><code>${esc(dev.mac)}</code></span>` : ""}
      ${bkPill ? `<span>${esc(s.bindkey)}</span><span>${bkPill}</span>` : ""}
      <span>${esc(s.latency)}</span><span class="num">p50 ${fmtMs(dev.p50_ms)} · p95 ${fmtMs(dev.p95_ms)} ${esc(s.ms)}${dev.circuit === "open" ? ` · <span class="err">${esc(s.circuit_open)}</span>` : ""}</span>
      ${(dev.fallbacks || []).length ? `<span>${esc(s.fallbacks)}</span><span>${dev.fallbacks.map((f) => esc(pathLabel(f))).join(" → ")}</span>` : ""}
    </div>
  </section>`;
  const linkPanel = `${pathSection}${infoSection}`;

  const panels = { control: ctlPanel, settings: setPanel, sensors: sensPanel, link: linkPanel };

  return `<div class="dlg-hd">
    <div class="di ${tone} ${active ? "act" : ""}">${icon(deviceIcon ? deviceIcon(dev, active) : "devices", 22)}</div>
    <div class="dlg-hd-txt">
      <h1 id="uh-dev-title">${esc(dev.name || dev.did)}</h1>
      <div class="dlg-sub">
        <span>${esc(dev.room || s.room_none)}</span>
        <span class="pill ${dev.online ? "ok" : "err"}">${esc(dev.online ? s.online : s.offline)}</span>
        ${dev.path ? `<span class="badge ${locCode}" title="${esc(whyText)}">${esc(pathLabel(dev.path))} · ${fmtMs(dev.p50_ms)} ${esc(s.ms)}</span>` : ""}
        ${specUrl ? `<a class="speclnk" href="${esc(specUrl)}" target="_blank" rel="noopener noreferrer"><code>${esc(dev.model)}</code> ↗</a>` : `<code>${esc(dev.model || "")}</code>`}
      </div>
    </div>
    <button type="button" class="ib" data-a="dev_close" title="${esc(s.close)}" aria-label="${esc(s.close)}">${icon("close", 20)}</button>
  </div>
  <div class="dev-tabs" role="tablist" aria-label="${esc(dev.name || dev.did)}">
    ${tabs.map(([id, ic, label, cnt]) => {
      const sel = id === activeTab;
      return `<button type="button" role="tab" id="uh-tab-${id}" aria-selected="${sel}" aria-controls="uh-tp-${id}" tabindex="${sel ? "0" : "-1"}" data-a="lazy" data-mod="device" data-fn="tab" data-tab="${id}">${icon(ic, 16)}<span>${esc(label)}</span>${cnt ? `<span class="tcnt">${cnt}</span>` : ""}</button>`;
    }).join("")}
  </div>
  <div class="dlg-body">
    ${tabs.map(([id]) => `<div role="tabpanel" id="uh-tp-${id}" aria-labelledby="uh-tab-${id}" ${id === activeTab ? "" : "hidden"}>${id === activeTab ? panels[id] : ""}</div>`).join("")}
  </div>`;
}

export async function handleAction({ fn, ds, panel }) {
  const s = loc(panel._effLang && panel._effLang());
  const draft = ((panel._s.lazyDraft = panel._s.lazyDraft || {}).device = panel._s.lazyDraft.device || {});
  switch (fn) {
    case "tab":
      panel._s.devTab = ds.tab || "control";
      return panel._render();
    case "more_info":
      if (ds.eid) panel.dispatchEvent(new CustomEvent("hass-more-info", { detail: { entityId: ds.eid }, bubbles: true, composed: true }));
      return;
    case "go_customizes":
      panel._s.devDid = "";
      if (panel._dlg && panel._dlg.open) panel._dlg.close();
      if (ds.model) {
        panel._s.lazyDraft = panel._s.lazyDraft || {};
        panel._s.lazyDraft.customizes = { ...(panel._s.lazyDraft.customizes || {}), model: ds.model, scope: "home" };
      }
      return panel._go("customizes");
    case "go_keys":
      panel._s.devDid = "";
      if (panel._dlg && panel._dlg.open) panel._dlg.close();
      return panel._go("keys");
    case "copy_txt":
      if (typeof navigator !== "undefined" && navigator.clipboard) {
        await navigator.clipboard.writeText(ds.txt || "");
        panel._toast(s.copied);
      }
      return;
    case "light_kt":
      return panel._hass.callService("light", "turn_on", { entity_id: ds.eid, color_temp_kelvin: Number(ds.k) });
    case "clim_step":
      return panel._hass.callService("climate", "set_temperature", { entity_id: ds.eid, temperature: Number(ds.val) });
    case "clim_mode":
      return panel._hass.callService("climate", "set_hvac_mode", { entity_id: ds.eid, hvac_mode: ds.mode });
    case "fan_osc":
      return panel._hass.callService("fan", "oscillate", { entity_id: ds.eid, oscillating: ds.cur !== "1" });
    case "mp_mute":
      return panel._hass.callService("media_player", "volume_mute", { entity_id: ds.eid, is_volume_muted: ds.cur !== "1" });
    case "text_set": {
      const val = draft[`txt_${ds.key}`] ?? "";
      return panel._hass.callService("text", "set_value", { entity_id: ds.eid, value: String(val) });
    }
    case "miot_toggle": {
      const next = ds.cur !== "1";
      await panel._hass.callService("unihome", "set_property", { did: ds.did, siid: Number(ds.siid), piid: Number(ds.piid), value: next });
      const dev = (panel._s.devices || []).find((x) => x.did === ds.did);
      const ent = dev && (dev.entities || []).find((e) => e.siid === Number(ds.siid) && e.piid === Number(ds.piid));
      if (ent) ent.cur_val = next;
      panel._toast(s.saved);
      return panel._render();
    }
    case "miot_action":
      await panel._hass.callService("unihome", "call_action", { did: ds.did, siid: Number(ds.siid), aiid: Number(ds.aiid), params: [] });
      return panel._toast(s.sent);
    case "spk_send": {
      const text = String(draft.spk_text || "").trim();
      const mode = draft.spk_mode || "play";
      await panel._hass.callService("unihome", "intelligent_speaker", { did: ds.did, text, mode, silent: !!draft.spk_silent });
      return panel._toast(s.speaker_ok);
    }
    case "raw_get": {
      const r = await panel._hass.callService("unihome", "get_property", { did: ds.did, siid: Number(draft.raw_siid ?? 2), piid: Number(draft.raw_piid ?? 1) }, undefined, true, true);
      draft.raw_out = JSON.stringify(r?.response ?? r ?? {}, null, 2);
      return panel._render();
    }
    case "raw_set": {
      const value = parseJsonOrPrim(draft.raw_val);
      const r = await panel._hass.callService("unihome", "set_property", { did: ds.did, siid: Number(draft.raw_siid ?? 2), piid: Number(draft.raw_piid ?? 1), value }, undefined, true, true);
      draft.raw_out = JSON.stringify(r?.response ?? r ?? { ok: true }, null, 2);
      panel._toast(s.saved);
      return panel._render();
    }
    case "raw_act": {
      const p = parseJsonOrPrim(draft.raw_val);
      const params = Array.isArray(p) ? p : (draft.raw_val ? [p] : []);
      const r = await panel._hass.callService("unihome", "call_action", { did: ds.did, siid: Number(draft.raw_siid ?? 2), aiid: Number(draft.raw_piid ?? 1), params }, undefined, true, true);
      draft.raw_out = JSON.stringify(r?.response ?? r ?? { ok: true }, null, 2);
      panel._toast(s.sent);
      return panel._render();
    }
  }
}

export async function handleChange({ el, ds, panel }) {
  const s = loc(panel._effLang && panel._effLang());
  switch (ds.mode) {
    case "light_br": return panel._hass.callService("light", "turn_on", { entity_id: ds.eid, brightness_pct: Number(el.value) });
    case "light_kt": return panel._hass.callService("light", "turn_on", { entity_id: ds.eid, color_temp_kelvin: Number(el.value) });
    case "light_rgb": return panel._hass.callService("light", "turn_on", { entity_id: ds.eid, rgb_color: hexToRgb(el.value) });
    case "light_fx": return panel._hass.callService("light", "turn_on", { entity_id: ds.eid, effect: el.value });
    case "clim_temp": return panel._hass.callService("climate", "set_temperature", { entity_id: ds.eid, temperature: Number(el.value) });
    case "clim_fan": return panel._hass.callService("climate", "set_fan_mode", { entity_id: ds.eid, fan_mode: el.value });
    case "clim_swing": return panel._hass.callService("climate", "set_swing_mode", { entity_id: ds.eid, swing_mode: el.value });
    case "clim_preset": return panel._hass.callService("climate", "set_preset_mode", { entity_id: ds.eid, preset_mode: el.value });
    case "cover_pos": return panel._hass.callService("cover", "set_cover_position", { entity_id: ds.eid, position: Number(el.value) });
    case "cover_tilt": return panel._hass.callService("cover", "set_cover_tilt_position", { entity_id: ds.eid, tilt_position: Number(el.value) });
    case "fan_pct": return panel._hass.callService("fan", "set_percentage", { entity_id: ds.eid, percentage: Number(el.value) });
    case "fan_preset": return panel._hass.callService("fan", "set_preset_mode", { entity_id: ds.eid, preset_mode: el.value });
    case "hum_pct": return panel._hass.callService("humidifier", "set_humidity", { entity_id: ds.eid, humidity: Number(el.value) });
    case "hum_mode": return panel._hass.callService("humidifier", "set_mode", { entity_id: ds.eid, mode: el.value });
    case "wh_temp": return panel._hass.callService("water_heater", "set_temperature", { entity_id: ds.eid, temperature: Number(el.value) });
    case "wh_mode": return panel._hass.callService("water_heater", "set_operation_mode", { entity_id: ds.eid, operation_mode: el.value });
    case "vac_speed": return panel._hass.callService("vacuum", "set_fan_speed", { entity_id: ds.eid, fan_speed: el.value });
    case "mp_vol": return panel._hass.callService("media_player", "volume_set", { entity_id: ds.eid, volume_level: Number(el.value) / 100 });
    case "mp_src": return panel._hass.callService("media_player", "select_source", { entity_id: ds.eid, source: el.value });
    case "sel_opt": return panel._hass.callService("select", "select_option", { entity_id: ds.eid, option: el.value });
    case "num_val": return panel._hass.callService("number", "set_value", { entity_id: ds.eid, value: Number(el.value) });
    case "miot_prop": {
      const val = ds.vtype === "number" ? Number(el.value) : (ds.vtype === "boolean" ? el.value === "true" : el.value);
      await panel._hass.callService("unihome", "set_property", { did: ds.did, siid: Number(ds.siid), piid: Number(ds.piid), value: val });
      const dev = (panel._s.devices || []).find((x) => x.did === ds.did);
      const ent = dev && (dev.entities || []).find((e) => e.siid === Number(ds.siid) && e.piid === Number(ds.piid));
      if (ent) ent.cur_val = val;
      return panel._toast(s.saved);
    }
  }
}
