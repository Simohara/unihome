// perf5: the panel's cached `t` and `_effLang` give exactly what strings(pickLang(..)) gave.
// Run: node --import ../panel/dom_shim.mjs panel_t_equiv.mjs <frontend dir>
import assert from "node:assert/strict";
import { pathToFileURL } from "node:url";

const dir = process.argv[2];
const P = await import(pathToFileURL(`${dir}/unihome-panel.js`));
const { STR, strings, pickLang, loadAllLangs, loadLang, langLoaded, LANGS } = await import(pathToFileURL(`${dir}/i18n.js`));
const Root = await import(pathToFileURL(`${dir}/root-view.js`));
await loadAllLangs();

const devices = [
  { did: "1", name: "<b>x</b>", model: "yeelink.light.a", room: "R", protocol: "wifi", online: true, path: "xiaomihub", kind: "xiaomihub", p50_ms: 5, paths: [{ name: "xiaomihub", kind: "xiaomihub", p50_ms: 5 }], fallbacks: ["cloud_http"],
    entities: [{ key: "light_2", platform: "light", name: "L", primary: true, entity_id: "light.a" }, { key: "sensor_3", platform: "sensor", name: "T", entity_id: "sensor.t", unit: "°C" }] },
  { did: "2", name: "BLE", model: "a.sensor_ht.b", protocol: "ble", online: false, mac: "AA:BB:CC:DD:EE:FF", bindkey: "missing", entities: [], badge: { locality: "cloud", code: "local_down", why: "lan timed out", order: ["cloud_http", "xiaomihub"] } },
];
const hass = {
  language: "en", states: { "light.a": { state: "on", attributes: { brightness: 128 } } },
  connection: { sendMessagePromise: async () => ({}), subscribeMessage: async () => () => {} },
  callService: async () => {},
};
const mk = () => {
  const el = new P.UniHomePanel();
  el._hass = hass;
  Object.assign(el._s, {
    status: { counts: {}, transports: [{ name: "xiaomihub", kind: "xiaomihub", state: "connected", rtt_ms: 5 }], cloud: { logged_in: false, methods: ["qr", "oauth"] },
      hubs: { xiaomihub: { found: true, host: "10.0.0.5", state: "connected" }, central: [], gateways: [] } },
    hist: { xiaomihub: [4, 5, 6] }, settings: { a: true }, schema: [{ key: "a", type: "bool", default: true, section: "s" }],
    logs: [{ ts: 1, level: "INFO", logger: "u", msg: "hi" }],
  });
  el._setDevices({ devices, rooms: ["R"] });
  el._mods = { ...el._mods, root: Root };
  return el;
};

const pages = ["devices", "paths", "import", "hubs", "root", "cloud", "keys", "logs", "settings"];
const proto = P.UniHomePanel.prototype;
const cachedT = Object.getOwnPropertyDescriptor(proto, "t");
const oldT = { configurable: true, get() { return strings(pickLang(this._s.langPref, this._hassLang())); } };

// 1. every page in every language: same markup with the cache and with the old getter
const render = (el, lang) => { el._s.langPref = lang; return pages.map((p) => el[`_p_${p}`]()); };
const withCache = mk(), plain = mk();
for (const [lang] of LANGS) {
  const a = render(withCache, lang);
  Object.defineProperty(plain, "t", oldT);
  const b = render(plain, lang);
  assert.deepEqual(a, b, `markup differs in ${lang}`);
}
// language follows HA when the preference is "auto", and the cache follows it too
const el = mk();
el._s.langPref = "auto";
for (const [ha, want] of [["en", "en"], ["de", "de"], ["pt-BR", "pt-BR"], ["zh-TW", "zh-Hant"], ["sv", "en"], ["", "zh"]]) {
  el._hass = { ...hass, language: ha };
  assert.equal(el._effLang(), pickLang("auto", ha));
  assert.equal(el._effLang(), want);
  assert.deepEqual(el.t, strings(want), `t for HA language ${ha}`);
}

// 2. same object while nothing changes (the point of the cache), new object when it must be
const e2 = mk();
e2._s.langPref = "de";
const t1 = e2.t;
assert.equal(e2.t, t1);
e2._s.langPref = "fr";
assert.notEqual(e2.t, t1);
assert.deepEqual(e2.t, strings("fr"));
e2._s.langPref = "de";
assert.deepEqual(e2.t, strings("de"));

// 3. a table that is replaced is picked up (a language loaded later, a swapped table)
const saved = STR.ja;
delete STR.ja;
const e3 = mk();
e3._s.langPref = "ja";
assert.deepEqual(e3.t, strings("ja"), "an unloaded language reads as English");
assert.equal(e3.t.subtitle, STR.en.subtitle);
STR.ja = saved;
assert.deepEqual(e3.t, strings("ja"));
assert.equal(e3.t.subtitle, saved.subtitle);
const en = STR.en;
STR.en = { ...en, subtitle: "swapped" };
e3._s.langPref = "xx-none";
e3._s.langPref = "en";
assert.equal(e3.t.subtitle, "swapped");
STR.en = en;
assert.equal(e3.t.subtitle, en.subtitle);

// 4. the cache is the only thing that changed
assert.equal(typeof cachedT.get, "function");
console.log("panel t equivalence ok");
