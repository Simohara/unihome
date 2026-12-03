// Real-browser probe for the devices page. Loaded by scripts/ui_probe.py into frontend/demo.html
// (fake data, loopback only). bench(): cost of a first paint and of one push of each kind, with
// the browser's own parse, style and layout included. survive(): scroll, focus, typed text and an
// open dialog must stay put while many pushes arrive.
const panel = () => document.querySelector("unihome-panel");
const root = () => panel().shadowRoot;
const sleep = (ms) => new Promise((r) => setTimeout(r, ms));
const frames = (n = 2) => new Promise((r) => { const f = () => (--n <= 0 ? r() : requestAnimationFrame(f)); requestAnimationFrame(f); });
const median = (a) => { const s = [...a].sort((x, y) => x - y); return s.length ? s[Math.floor(s.length / 2)] : 0; };
const r2 = (x) => Math.round(x * 100) / 100;

function mainHeight() { const m = root().querySelector("main"); return m ? m.getBoundingClientRect().height : 0; }
// run the pending paint now (the same _paint the animation frame would run) and force style + layout
function flush() {
  const p = panel();
  if (p._raf) { cancelAnimationFrame(p._raf); p._raf = 0; }
  p._paint();
  return mainHeight();
}
const cards = () => [...root().querySelectorAll("article.dev")];
const tag = () => { for (const a of cards()) a.__keep = 1; };
const replaced = () => cards().filter((a) => !a.__keep).length;

// the pushes: each one really changes what the page shows (online flips, path flips, brightness steps);
// device choice and values come from per-kind counters, so a device is flipped and then flipped back
let PUSHES = null;
function makePushes() {
  if (PUSHES) return PUSHES;
  const p = panel();
  const devs = () => p._s.devices;
  const lights = devs().filter((d) => (d.entities || []).some((e) => e.platform === "light" && e.entity_id));
  const pick = (list, c, skip) => {
    let d = list[(Math.floor(c / 2) * 37 + 11) % list.length];
    if (skip && d.did === skip) d = list[(Math.floor(c / 2) * 37 + 12) % list.length];
    return d;
  };
  const n = { noop: 0, online: 0, path: 0, state: 0 };
  PUSHES = {
    noop: () => { const d = pick(devs(), n.noop++); p._onPush({ event: "device", data: { did: d.did, p50_ms: 100 + (n.noop % 9) } }); },
    online: (skip) => {
      const d = pick(devs(), n.online++, skip);
      p._onPush({ event: "device", data: { did: d.did, online: !d.online } });
    },
    path: (skip) => {
      const d = pick(devs(), n.path++, skip), cloud = d.path !== "cloud_http";
      p._onPush({ event: "device", data: { did: d.did, path: cloud ? "cloud_http" : "xiaomihub", kind: cloud ? "cloud_http" : "xiaomihub",
        badge: { locality: cloud ? "cloud" : "local", code: cloud ? "local_down" : "best", why: null, order: [] } } });
    },
    state: (skip) => {
      const d = pick(lights, n.state++, skip);
      const e = d.entities.find((x) => x.platform === "light" && x.entity_id);
      const old = p._hass.states[e.entity_id] || { state: "on", attributes: {} };
      p.hass = { ...p._hass, states: { ...p._hass.states, [e.entity_id]: { ...old, state: "on", attributes: { ...old.attributes, brightness: 20 + ((n.state * 13) % 230) } } } };
    },
  };
  return PUSHES;
}

// the patched page must equal a from-scratch repaint (the typed search text lives in the input, not in the attribute)
const norm = (h) => h.replace(/(<input type="search"[^>]*?) value="[^"]*"/g, "$1").replace(/>\s+</g, "><").trim();
async function sameAsFull(label) {
  const p = panel();
  await frames(2);
  const patched = norm(root().querySelector("main").innerHTML);
  p._lastHtml = ""; p._dtree = null;
  flush();
  const full = norm(root().querySelector("main").innerHTML);
  return patched === full ? "" : `${label}: patched page differs from a full repaint`;
}

// layout changes (a new room, a removed device, a room change, a whole new list) fall back to a full repaint
export async function layoutChanges() {
  const p = panel();
  const fails = [];
  const first = p._s.devices[0];
  const step = async (label, fn) => { fn(); const bad = await sameAsFull(label); if (bad) fails.push(bad); };
  await step("new device in a new room", () => p._onPush({ event: "device", data: { ...first, did: "999001", name: "新设备", room: "新房间", entities: [] } }));
  await step("new device in an old room", () => p._onPush({ event: "device", data: { ...first, did: "999002", name: "另一个", entities: [] } }));
  await step("device changes room", () => p._onPush({ event: "device", data: { did: "999002", room: "新房间" } }));
  await step("device removed", () => p._onPush({ event: "device", data: { did: "999001", removed: true } }));
  await step("last device of a room removed", () => p._onPush({ event: "device", data: { did: "999002", removed: true } }));
  await step("device renamed (card order)", () => p._onPush({ event: "device", data: { did: first.did, name: "Zzz 最后" } }));
  await step("whole list replaced, reversed", () => p._onPush({ event: "devices", data: { devices: [...p._s.devices].reverse(), rooms: [] } }));
  const q = root().querySelector('input[data-bind="q"]');
  await step("search text", () => { q.value = "灯"; q.dispatchEvent(new Event("input", { bubbles: true })); });
  await step("search text cleared", () => { q.value = ""; q.dispatchEvent(new Event("input", { bubbles: true })); });
  await step("room chip", () => { const c = root().querySelector('.chips.rooms button[data-a="room"][data-v]:not([data-v=""])'); if (c) c.click(); });
  await step("room chip off", () => { const c = root().querySelector('.chips.rooms button.on'); if (c) c.click(); });
  await step("online flips", () => { for (let i = 0; i < 5; i++) makePushes().online(); });
  return { layout_failures: fails, layout_steps: 12 };
}

export async function bench(rounds = 20) {
  const p = panel();
  const N = p._s.devices.length;
  const out = { devices: N, cards: cards().length };
  // first paint: empty mount, devices arrive, one paint with layout (cold = first try, warm = median of the rest)
  const firsts = [];
  for (let i = 0; i < 6; i++) {
    p._lastHtml = ""; p._dtree = null; p._mount.replaceChildren();
    const t0 = performance.now();
    p._setDevices({ devices: p._s.devices, rooms: [] });
    p._render();
    flush();
    firsts.push(performance.now() - t0);
  }
  out.first_cold_ms = r2(firsts[0]);
  out.first_warm_ms = r2(median(firsts.slice(1)));
  const push = makePushes();
  for (const kind of ["noop", "online", "path", "state"]) {
    const ts = [], rep = [];
    for (let i = 0; i < rounds; i++) {
      tag();
      const t0 = performance.now();
      push[kind]();
      flush();
      ts.push(performance.now() - t0);
      rep.push(replaced());
    }
    out[`${kind}_ms`] = r2(median(ts));
    out[`${kind}_p90_ms`] = r2([...ts].sort((x, y) => x - y)[Math.floor(ts.length * 0.9)]);
    out[`${kind}_replaced`] = median(rep);
  }
  return out;
}

async function pushLoop(pushes, skip, check) {
  const push = makePushes();
  const kinds = ["online", "state", "path", "noop"];
  const fails = [];
  const replacedPer = [];
  for (let i = 0; i < pushes; i++) {
    tag();
    push[kinds[i % kinds.length]](skip);
    await frames(2);                      // the real animation-frame paint, not the flush shortcut
    replacedPer.push(replaced());
    const bad = check(i);
    if (bad) fails.push(`push ${i} (${kinds[i % kinds.length]}): ${bad}`);
  }
  return { fails, replaced_median: median(replacedPer), replaced_max: Math.max(...replacedPer) };
}

export async function survive(pushes = 100) {
  const p = panel();
  const res = { pushes, devices: p._s.devices.length };
  await frames(2);
  // A: scroll position, typed text with caret, and a focused card control
  const q = root().querySelector('input[data-bind="q"]');
  q.focus(); q.value = "灯"; q.setSelectionRange(1, 1);
  q.dispatchEvent(new Event("input", { bubbles: true }));
  await frames(3);
  const room = document.documentElement.scrollHeight - innerHeight;
  res.scrollable_px = room;
  window.scrollTo(0, Math.min(400, Math.floor(room / 2)));
  await frames(2);
  const y0 = window.scrollY;
  let q2 = root().querySelector('input[data-bind="q"]');
  q2.focus(); q2.setSelectionRange(1, 1);
  const A1 = await pushLoop(pushes, "", () => {
    const e = root().querySelector('input[data-bind="q"]');
    if (!e || root().activeElement !== e) return "search input lost focus";
    if (e.value !== "灯") return `search text is "${e.value}"`;
    if (e.selectionStart !== 1) return `caret moved to ${e.selectionStart}`;
    if (Math.abs(window.scrollY - y0) > 1) return `scroll moved ${y0} -> ${window.scrollY}`;
    return "";
  });
  res.search_scroll_y = y0;
  res.search_failures = A1.fails;
  res.search_cards_replaced_median = A1.replaced_median;
  res.search_cards_replaced_max = A1.replaced_max;
  // a card control keeps focus (and is the very same element) while other devices change
  res.shown_cards = cards().length;
  const btn = cards()[Math.floor(cards().length / 2)].querySelector("button.dev-more");
  btn.focus({ preventScroll: true });
  const skipDid = btn.closest("article").dataset.did;
  const A2 = await pushLoop(pushes, skipDid, () => {
    if (root().activeElement !== btn) return "card button lost focus or was replaced";
    if (Math.abs(window.scrollY - y0) > 1) return `scroll moved ${y0} -> ${window.scrollY}`;
    return "";
  });
  res.card_focus_failures = A2.fails;
  // B: open dialog, typed text and its focus
  q2 = root().querySelector('input[data-bind="q"]');
  q2.value = ""; q2.dispatchEvent(new Event("input", { bubbles: true }));
  await frames(3);
  await p._act("dev_open", { dataset: { did: "100001", tab: "link" } });
  for (let i = 0; i < 50 && !root().querySelector("dialog.dev-dlg input[data-bind='lazy.device.edit_name']"); i++) await sleep(50);
  const dlg = root().querySelector("dialog.dev-dlg");
  let inp = dlg.querySelector("input[data-bind='lazy.device.edit_name']");
  inp.focus(); inp.value = "客厅灯 test"; inp.setSelectionRange(2, 4);
  inp.dispatchEvent(new Event("input", { bubbles: true }));
  await frames(3);
  inp = dlg.querySelector("input[data-bind='lazy.device.edit_name']");
  inp.focus(); inp.setSelectionRange(2, 4);
  res.dialog_open_before = dlg.open;
  const B = await pushLoop(pushes, "", () => {
    const e = dlg.querySelector("input[data-bind='lazy.device.edit_name']");
    if (!dlg.open) return "dialog closed";
    if (!e) return "dialog input gone";
    if (root().activeElement !== e) return "dialog input lost focus";
    if (e.value !== "客厅灯 test") return `dialog text is "${e.value}"`;
    if (e.selectionStart !== 2 || e.selectionEnd !== 4) return `selection ${e.selectionStart}-${e.selectionEnd}`;
    if (Math.abs(window.scrollY - y0) > 1) return `scroll moved ${y0} -> ${window.scrollY}`;
    return "";
  });
  res.dialog_failures = B.fails;
  res.dialog_open_after = dlg.open;
  const eq = await sameAsFull("after the pushes");
  res.same_as_full_repaint = !eq;
  res.ok = !A1.fails.length && !A2.fails.length && !B.fails.length && dlg.open && !eq;
  return res;
}
