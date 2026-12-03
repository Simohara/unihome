# R12 bench-brands: what the home-brand apps do best, and what UniHome should copy

Lane `bench-brands`, round R12, 2026-12-04. Research only, no code changed. Base: main `433146e`.
Scope: Mi Home (米家, device plugins, 中枢网关 local automations, 小爱), Aqara Home, Tuya / Smart Life,
Huawei HarmonyOS 智慧生活 (AI Life), Philips Hue, IKEA Dirigera, SmartThings, Homey.
Focus: UniHome's single sidebar panel with one QR scan (`docs/ui.md`, `docs/ui/*.png`, `docs/PARITY.md`).

Evidence grades used below: **[S]** vendor or official source fetched, **[C]** community or forum
report (one user's account, treat as a lead), **[V]** vendor-measured number, **[U]** not verifiable from
public sources in this round (marked so nobody builds on it blindly).

---

## 0. UniHome today (read from the repo at 433146e)

* One panel, five top-level tabs in the screenshots: 设备, 多生态, 能源, 切换助理, 高级 (plus the AI page).
  `docs/ui/devices.png`: a search box, filter chips for 全部/本地/云端/离线 with counts, room chips, device-type
  chips, then room sections with cards. A card shows name, state, live control and one badge
  (本地 green, 云端 amber, 无链路 red). Offline cards are greyed.
* `docs/ui/device-dialog.png`: a tabbed dialog (设备控制, 功能设置, 状态与日志, 通用与网络) with a header
  chip such as "本地中枢服务 · 5.8 毫秒". The light dialog has four presets (明亮日光, 温馨暖光, 专注阅读, 柔和夜灯),
  brightness, colour temperature, colour dots and effects.
* `docs/ui/cloud-qr.png`: the QR login lives under 高级 -> 云账号 today. It says one scan fetches device
  list, rooms, miio tokens, BLE keys and the central-hub certificate.
* Panel files: `unihome-panel.js` 111 KB and `device-view.js` 83 KB (so the "three modules under 150 KB"
  line in `docs/ui.md` is out of date; the panel now loads several lazy views).
* Mi Home manual cloud scenes are synced and runnable as HA `scene` entities (`cloud.py`
  `async_run_scene`, `PARITY.md` section 3), but a grep of `unihome-panel.js` and `device-view.js` finds no scene
  row on the Devices page. The only "scenes" in the panel are the light presets inside the dialog.
* Same grep finds no favourites, no recents, no `localStorage`/`sessionStorage` cache of the device list
  (`localStorage` is used only for the language) and no optimistic-state code. Optimistic write feedback is
  planned in the R12 `hub2` lane at the entity level; the panel still has to show it.
* Transport facts that matter here: the router already ranks paths by latency and explains the choice
  (`badge.why`), the central hub path is `central_mips` with 54 devices on the live house.

---

## 1. Findings per product

### 1.1 Mi Home / 米家, 中枢网关, 小爱

**Best at.** Biggest device catalogue, one account for everything, and a hub that runs rules without the
cloud.

* *Central hub is both an automation runner and a local MQTT broker.* Xiaomi's own HA integration says local
  mode works through the central hub gateway (firmware 3.3.0_0023 and later, or devices with a built-in hub from
  software 0.8.9) and that the hub carries a standard MQTT broker with full publish/subscribe
  [S: [ha_xiaomi_home README](https://raw.githubusercontent.com/XiaoMi/ha_xiaomi_home/main/README.md)].
  Hub models as of Nov 2025: `xiaomi.gateway.hub1`, `xiaomi.controller.oh10p`, `xiaomi.router.rn04/rp01/rp02/rp04`,
  `xsmart.gateway.plc04` [S: [wiki](https://github.com/XiaoMi/ha_xiaomi_home/wiki/Central-hub-gateway-device-models)].
* *Push depends on the device, not on the hub.* The same wiki page states that many older devices can report
  property changes only to the cloud broker, and that Wi-Fi devices released before 2021 most likely cannot report
  to the local broker. With the internet down, HA gets no messages from those devices [S: same wiki page].
  Consequence for UniHome: some of the 54 hub devices will never push locally, so polling them is correct, and
  the panel should say which ones those are instead of showing a plain green 本地 badge.
* *Local automations live in the hub.* Users describe writing automations in the Mi Home app, and the harder
  ones in the hub's "米家极客版" editor; both are stored in the hub, some even in the sub-gateway
  [C: [ha_xiaomi_home discussion #180](https://github.com/XiaoMi/ha_xiaomi_home/discussions/180)].
  The hub also has "virtual events" that an outside system or 小爱 can trigger
  [C: [#567](https://github.com/XiaoMi/ha_xiaomi_home/discussions/567),
  [#767](https://github.com/XiaoMi/ha_xiaomi_home/discussions/767)].
* *"Offline works" has a hole.* One Baidu Tieba post reports local scenes stop working if the hub is power
  cycled and then kept offline [C: [贴吧](https://tieba.baidu.com/p/9022283238)]. Nobody should promise
  offline scene execution without a test on the real hub.
* *LAN control is switched off when a hub exists.* If the LAN has a central hub, Xiaomi's integration does not
  enable LAN control and falls back to cloud when the hub does not cover the device
  [S: README FAQ; [discussion #486](https://github.com/XiaoMi/ha_xiaomi_home/discussions/486)].
  UniHome's multi-path router is already ahead here (`VS_XIAOMI_HOME.md` C1 to C4).
* *Zigbee gateway response.* Xiaomi markets 15 ms response for the older Mi multifunction gateway with
  Zigbee sensors working during Wi-Fi outages [V: [mi.com HK](https://www.mi.com/hk/mi-control-hub/)].
  A vendor figure for the radio, not for app-to-device.
* *小爱.* The usable hook is the speaker's "execute text directive" action (already the `intelligent_speaker`
  service) and hub virtual events. Open projects (xiaogpt, mi-gpt, open-xiaoai) cover LLM voice
  [C: [github topic open-xiaoai](https://github.com/topics/open-xiaoai)]; the R12 `xiaoai1` lane owns it.
* *Device plugins (the per-model control page in the Mi Home app).* Not verifiable from public sources in
  this round [U]. What UniHome can say from its own side: a plugin is a model-specific control surface
  (a curtain shows open/stop/close, an AC shows mode and temperature), the spec (`miot-spec-v2`, 15,185 models
  bundled) is what UniHome already uses to build generic controls, and the device dialog is the equivalent.
  The open design question is how many model-specific dialogs to hand-tune versus the spec-generated ones.
* *App open speed.* Xiaomi publishes no cold-start numbers [U]. Not a basis for a target.

**UniHome takeaway.** Keep the router, but expose "push or poll" and "why not local" per device; show scenes
on the Devices page; treat hub-resident automations as something to surface, not replace.

### 1.2 Aqara Home

**Best at.** Local Zigbee automations on the hub, home-screen widgets with brightness and colour, a LAN mode
in the app, Matter bridging.

* Aqara hub rules run on the hub; a community post on the M3 hub says the local automation engine feels near
  instant compared with HA rules, with the setup in the app's Scene config [C: [Aqara forum, M3 tips](https://forum.aqara.com/t/unlocking-the-full-potential-of-aqara-m3-hub-tips-and-tricks-from-a-pro/2017)].
* The app has a LAN control option so it works without internet [C: [Aqara forum, LAN mode](https://forum.aqara.com/t/aqara-app-lan-mode/5822)],
  and it has caused an iOS crash and a startup hang when enabled on one release (6.3.7)
  [S: [official announcement](https://forum.aqara.com/t/official-announcement-aqara-home-app-crashing-issue-on-ios-v6-3-7/315725)].
* **Local silently became cloud.** After an app update, "Automation v2" rules ran through the cloud and even a
  simple button-to-light rule needed internet; staff said it depended on hub firmware 4.3.7+, users found it
  also depended on the app version [S/C: [forum thread, 2025-09-30](https://forum.aqara.com/t/loss-of-local-automations-in-aqara-v2-bug-or-strategy/107440)].
  A later thread reports all local automations on an M3 stopped after a firmware update on 17 Oct 2026
  [C: [thread](https://forum.aqara.com/t/hub-m3-local-automations-stopped-after-firmware-0013-october-17th/350518)].
  Lesson: users need to *see* where each automation runs, and a change must never be silent.
* Widgets: users ask for more because the light widget (brightness and colour on the home screen) is the one they
  like [C: [forum](https://forum.aqara.com/t/more-widgets-for-ios/267887)]. A lock widget on Android unlocked without
  asking for PIN or biometrics [C: [forum](https://forum.aqara.com/t/aqara-u200-android-home-screen-widget-unlocks-without-asking-for-pin-code/349525)]:
  any shortcut surface UniHome adds must keep the unlock confirm.
* Regional cloud outages are frequent enough to have their own threads (Mar 2026, Oct 2025 EU)
  [C/S: [outage](https://forum.aqara.com/t/regional-cloud-outage/277600), [EU notice](https://forum.aqara.com/t/notice-on-the-eu-server-outage-october-21-2025/126586)].

**UniHome takeaway.** Show per-rule execution location and keep a visible local/cloud state that survives
updates; copy the light-widget idea as a deep link.

### 1.3 Tuya / Smart Life

**Best at.** The clearest public model of "which scene can run locally", and the widest device range.

* Tuya defines three kinds: *local linkage* (all devices on the same gateway, runs without the cloud), *LAN linkage*
  (devices on different gateways in one LAN, a gateway runs it) and *cloud linkage*. The cloud decides: if it
  judges the gateway can take over, it pushes the rule to the gateway; otherwise it keeps it. Local requires:
  devices are sub-devices of the same gateway, the condition is tap-to-run, a schedule or a device status
  change, and the action is a device operation, a delay or tap-to-run. Tuya's own note ranks reliability local >
  LAN > cloud and advises "A links to B and C" instead of chains [S: [Tuya developer docs, Local Linkage](https://developer.tuya.com/en/docs/iot-device-dev/tuyaos-gateway-local-linkage?id=Kc5xcmw9dasl6),
  [LAN Linkage](https://developer.tuya.com/en/docs/iot-device-dev/tuyaos-gateway-lan-linkage?id=Kc5xeaasltaoy)].
* The pure cloud path is slow: one reviewer measured 2 to 3 seconds for a lamp toggle through Tuya's cloud
  and got instant response after moving to Matter [C: [XDA](https://www.xda-developers.com/finally-ditched-tuya-for-matter-smart-home-is-finally-fully-local/)].
* Cloud tokens last two hours and need refresh, a known source of "everything went offline" reports
  [C: [Homey community, Tuya app](https://community.homey.app/t/app-tuya-smart-life-smart-living/146735?page=18)].
* Tuya ships "tap-to-run" (a scene with no condition) and "automation" (condition + action) as the two
  user-facing concepts [S: Tuya docs above]. Two concepts is a good limit.

**UniHome takeaway.** Copy the *eligibility rule* as a badge on scenes and HA automations ("all devices on local
paths: runs locally"), and keep two concepts only: one-tap scene, automation.

### 1.4 Huawei HarmonyOS 智慧生活 (AI Life)

**Best at.** Getting to a device without opening the app, and a local compute hub.

* System-level control: a swipe from the upper right edge opens Control Panel with smart-device and scene
  cards that can be switched on or off there, with the device page one tap away; users choose which cards show
  [S: [Huawei support, Control AI Life scenes and devices](https://consumer.huawei.com/en/support/content/en-us15868025/)].
  HarmonyOS service widgets let you see and use key functions without opening the app
  [S: [Huawei HarmonyOS page](https://consumer.huawei.com/ca/harmonyos/)].
* "1+3+N": at the AWE 2026 preview Huawei described a Smart Host X2 Pro as the local hub for device links and local
  computing (less cloud, faster response), three interaction modes (touch, voice, "sensation-free" presence
  sensing) and 3,200+ partner brands in the one app [C/secondary: [BigGo summary](https://finance.biggo.jp/news/202603111523_Huawei_HarmonyOS_Smart_Home_AWE_2026_Launch)].
  Secondary source, no numbers to rely on.
* The 智慧生活 home screen details (device cards, 碰一碰 pairing) are not documented in sources I could fetch [U].

**UniHome takeaway.** The win is zero-open control. UniHome is a panel inside HA, so the matching surfaces are
HA companion-app widgets and Shortcuts, plus deep links into the panel.

### 1.5 Philips Hue

**Best at.** Lights are the whole product, so room, scene and automation sit together, and the bridge pushes
every change.

* Push model: `GET /eventstream/clip/v2` sends every state change, so a correct local model needs no polling.
  A frame can hold several envelopes, deltas are partial, and an idle stream gives no keepalive for about 100 s
  (measured on a BSB002 in Aug 2026) [S: [Hue.Events docs](https://hue.hexdocs.pm/Hue.Events.html)].
  The bridge limits requests to about 20 per second [C: [openHAB thread](https://community.openhab.org/t/philips-hue-clip-2-api-v2-discussion-thread/142111/384?page=20)].
* App direction in 2026 (release notes 5.59 to 5.70) [S: [Hue iOS release notes](https://www.philips-hue.com/en-us/support/release-notes/ios)]:
  automations appear inside the Room or Zone they control (5.61); a Home dashboard group per bridge with hide and
  reorder (5.69); edit a scene while previewing it from the gallery (5.67); an AI assistant inside Rooms and Zones
  that creates scenes and automations from a sentence (5.60, 5.65); "Custom" automation renamed "Lighting
  schedule" because the old name hid the use case (5.70).
* A light dialog in UniHome already mirrors the Hue light card (presets, brightness, colour temperature).

**UniHome takeaway.** Put automations and scenes in the room they act on; allow an "ask AI" entry at room level;
rename things by what they do.

### 1.6 IKEA Dirigera / IKEA Home smart

**Best at.** Fewest concepts: rooms, scenes, remote shortcuts, and a hub that stays local.

* The hub plus app is local; "Control Anywhere" is a separate switch for remote access, and the app needs the same
  Wi-Fi as the hub at home [S: [IKEA support](https://www.ikea.com/nl/en/customer-service/knowledge/articles/b6bgee49-7535-479c-bc39-45246b179796.html)].
* A scene can be bound to a shortcut button from inside the app's Scenes section
  [S: [IKEA support](https://www.ikea.com/nl/en/customer-service/knowledge/articles/4eb211c8-c4fc-49d2-bg09-83df9def1g82.html)].
* Matter controller beta: once the toggle is on, adding a device shows a "Scan QR Code" step, and when set up from iOS
  the hub takes Thread credentials from Apple Keychain and joins the existing Thread network instead of creating a
  second one [S: [matter-smarthome.de](https://matter-smarthome.de/en/products/ikea-update-dirigera-hub-becomes-a-matter-controller/)].
  Same idea as UniHome importing the user's existing xiaomi_home credentials.
* Reviewers say the redesigned app is clearer and daily control more dependable than TRÅDFRI, and also that
  scenes have to be recreated after the move to Dirigera [C: [review](https://www.positioniseverything.net/ikea-dirigera-smart-home-review-easy-to-set-up-and-use-finally/);
  IKEA FAQ]. Migration pain is the cost of too few migration paths.

**UniHome takeaway.** One QR, then reuse everything that already exists; do not make the user recreate scenes.

### 1.7 SmartThings

**Best at.** The most explicit local/cloud model, and a Home tab built from cards that adapt.

* October 2026 update [S: [Samsung newsroom](https://news.samsung.com/global/samsung-introduces-smartthings-now-in-new-platform-update-that-brings-more-intuitive-user-experiences)]:
  "SmartThings Now" cards at the top of Home with an action attached; Favorites suggestions from the last week of
  use (for example drop an air conditioner card when use falls); a Routine Insight card to review and delete unused
  routines; compact cards where a tap on the icon toggles; a floating bottom bar for one-handed use.
* Local control: when phone and hub share Wi-Fi the phone talks to the hub directly, and the app switches between
  local and cloud by whether the phone is home or away. Samsung says about 30% faster than cloud in its own controlled
  tests [V: same page]. An Offline Device Diagnostics page re-sends new network info to all offline devices at once.
* Local execution is a *visible property*: routines that run on the hub show a small house icon, and an API field
  `executionLocation` says "Local"; eligibility is explicit (hub firmware, all devices local)
  [S: [SmartThings community, local notifications](https://community.smartthings.com/t/58-x-hub-firmware-beta-group-local-notifications-is-ready-for-testing/305371)].
  Edge drivers run on the hub for speed and reliability [S: [Samsung codelab](https://developer.samsung.com/codelab/smartthings/edge-driver.html)].

**UniHome takeaway.** Copy the house-icon idea for rules, the weekly Favorites suggestion, and the one-click
offline diagnostics.

### 1.8 Homey

**Best at.** Local-first with flexible dashboards and flows, and widgets that run a flow in one tap.

* Homey Pro runs on-premise with minimal latency and uses the cloud only when needed [S: [homey.app](https://homey.app/en-us/homey-pro-mini/)].
* Widgets give "control your home in less than a second, without any need to open the app" for favourite Flows
  [S: [Homey news, widgets](https://homey.app/en-us/news/homey-app-widgets-one-tap-access-to-your-favorite-flows/)]; newer
  widgets work with the whole Pro family and Homey Cloud [S: [news](https://homey.app/en-us/news/new-widgets-for-ios-and-android/)].
* Mobile app v13 merged Flows and Schedules into one "Automation" tab [S: [changelog](https://homey.app/en-us/wiki/homey-mobile-app-changelog/)].
* A community dashboard app records the feedback rule worth copying: a tap works on the first press and "a failed
  tap rolls back instead of leaving the wrong state on screen" [C: [FlowBits thread](https://community.homey.app/t/app-pro-flowbits-small-bits-of-logic-big-difference-in-your-flows/145855/160)].
* Dashboard editors are heavy: one user reports 2 to 3 seconds to load a one-page dashboard in the editor
  [C: [forum](https://community.homey.app/t/app-pro-dashboard-studio-a-completely-free-form-dashboard-designer/151169?page=68)].
  A reminder that a configurable surface costs load time.

**UniHome takeaway.** One "Automation" concept, favourite one-tap actions, and optimistic taps with rollback.

---

## 2. Cross-brand patterns (what the daily experience is best at)

| Area | Best practice seen | Who |
| --- | --- | --- |
| App open speed | Do not open the app: system cards, widgets, deep links. In-app: compact cards with tap-on-icon toggles. Nobody publishes cold-start numbers. | Huawei, Homey, SmartThings, Aqara |
| One-device control | Toggle on the card, detailed page one tap away, rollback on failure. | SmartThings, Hue, Homey |
| Scenes | One-tap scenes inside their room; gallery with preview and edit. Two concepts only: one-tap, automation. | Hue, IKEA, Tuya, Homey |
| Local vs cloud | Show where each rule runs; switch automatically by phone location; explicit eligibility rules; never change silently. | SmartThings, Tuya, Aqara (as the counter-example) |
| Push vs poll | Hub pushes every change (Hue eventstream, Mi central hub MQTT); old devices that cannot push are known and listed. | Hue, Mi Home |
| Offline diagnosis | One page that says why and fixes in bulk. | SmartThings |
| Personalisation | Favourites suggested from last week's use. | SmartThings |
| Setup | One QR or one scan, reuse existing network credentials. | IKEA (Thread via Keychain), Hue (bridge migration) |
| AI | Inside the room, creates scenes and automations from a sentence. | Hue |

---

## 3. Gap table for UniHome (single panel, one QR)

Effort: S under a day, M a few days, L a week or more. Impact is for the daily experience of this house.
"Today" is from the code and screenshots at 433146e.

| # | UniHome today | Gap | What to build | Effort | Impact |
| --- | --- | --- | --- | --- | --- |
| 1 | Mi Home cloud scenes exist as HA `scene` entities; the Devices page has no scene row. | Scenes only reachable from HA UI or AI. | A "场景" strip at the top of 设备: Mi Home scenes plus HA scenes and scripts, one tap, with room tags. | M | High |
| 2 | Badges show 本地 / 云端 / 无链路 per device. Nothing for scenes or automations. | Users cannot tell if a rule keeps working offline. | Eligibility badge for scenes and HA automations: computed from the router (all target entities on local paths = 本地). Read-only, no new transport. | M | High |
| 3 | The panel waits for websocket data before showing cards (no cached list found in the code). | Cold open shows an empty page. | Cache the last `unihome/devices` result in `localStorage`, paint it at once as stale, then replace on arrival. Skeleton for the first run. | S | High |
| 4 | Toggles wait for the hub answer; no optimistic code in the panel. | A tap shows no change until the hub answers, even on the fast local path. | Optimistic state with a pending ring, rollback and a one-line error on failure, wired to the `hub2` entity feedback. | S to M | High |
| 5 | A fixed filter bar (search, 4 status chips, room chips, type chips). | No favourites, no recents, no suggestions. | A "常用" row: pinned devices and scenes, plus the 6 most used in the last 7 days (local counter, no cloud). Weekly suggestion to pin or unpin. | M | High |
| 6 | Badge tooltip carries the router reason. | Old Wi-Fi devices that only push to the cloud broker look "本地" but go stale. | Per-device "push / poll / cloud-only push" tag and a reason string ("pre-2021 Wi-Fi device reports to cloud only"). | S | Medium |
| 7 | Offline cards greyed with 无链路. | No explanation and no bulk fix. | One-click "诊断离线设备" dialog: list each offline device with a likely cause (no path, token, bindkey missing, hub down) and a re-probe button. | M | Medium |
| 8 | Room section headings only. | No room-level control. | Room header actions: all off, room scenes, and "ask AI" box (reusing R9 AI) that proposes a scene and waits for confirm. | M | Medium |
| 9 | The panel is a sidebar page; no URL parameters for a device. | Cannot be opened from a phone widget or shortcut. | Deep links `/unihome/devices?dev=<did>` and `?scene=<id>` that open the dialog or run a scene; document an HA companion shortcut. Locks keep the confirm. | S | Medium |
| 10 | QR login sits under 高级 -> 云账号; first run shows a banner. | One-QR design is not the front door. | First-run flow: QR on the Devices page, then an automatic import and a summary card ("54 devices: 41 local, 9 cloud, 4 poll-only; fix?"). Reuse existing xiaomi_home storage without asking. | M | High |
| 11 | Hub rules are not visible in UniHome. | Users cannot see which rules live in the 中枢 (Mi Home and Geek Edition). | Phase 1: list HA automations with the local badge from row 2. Phase 2 (research needed): read-only list of hub-resident rules, only if a safe documented path exists. | L | Medium |
| 12 | Five top-level tabs and about nine sub-tabs under 高级. | Two concepts (one-tap, automation) are not named in the UI. | Rename to the user's words (场景, 自动化), fold 切换助理 and 多生态 under 高级 once usage data says they are rare. | S | Low to Medium |
| 13 | Light dialog is tuned; other types fall back to spec-generated controls. | Plugin-like quality only for lights. | Hand-tune the next four types by use in this house (AC, curtain, vacuum, humidifier) using the same dialog shell. | L | Medium |
| 14 | No long-run measurement of panel open or tap time. | Targets unknown; no vendor publishes them. | A tiny in-panel timer (first paint, tap to confirmed state) shown on the paths tab; targets set from this house's own data. | S | Medium |

---

## 4. Top 10 recommendations (in build order)

1. **Instant first paint from a cached device list** (row 3). Smallest change, biggest "feels instant" gain.
   No server change.
2. **Optimistic taps with rollback and a pending ring** (row 4), after `hub2` lands entity-level feedback, so the panel
   reflects the real echo rather than guessing.
3. **Scenes strip on the Devices page** (row 1): Mi Home cloud scenes and HA scenes in one place.
4. **Local/cloud eligibility badge for scenes and HA automations** (row 2), using the router's own path data.
   This is the Tuya rule plus the SmartThings house icon, and answers the Aqara "silent cloud" failure.
5. **Favourites and recents row** (row 5), local counters only, with a weekly pin suggestion in the
   SmartThings style.
6. **Make the QR the front door** (row 10): QR on the Devices page when no account, then auto import and a
   one-card summary of local, cloud and poll-only devices.
7. **Push / poll / cloud-only tags** (row 6), based on the Xiaomi note that devices from before 2021 may only push to
   the cloud broker; feeds the `hub2` polling decision and tells the user why a device lags.
8. **Offline diagnostics dialog** (row 7), SmartThings-style bulk fix, with causes taken from router and key state.
9. **Deep links for widgets and shortcuts** (row 9), with the unlock confirm kept; gives the Huawei/Homey
   "do not open the app" benefit without a native app.
10. **Room-level actions and an "ask AI" box** (row 8), the Hue pattern, using the existing UniHome AI plan and
    confirm flow.

Not recommended now: a native app, hub-rule editing (row 11 phase 2) and bespoke dialogs for every model (row 13)
until the numbers from row 14 show where time is lost.

---

## 5. Open questions and unverified items

* Mi Home plugin architecture and 小爱 offline behaviour: no public source fetched [U]. A device-side test on
  the real hub is out of scope for this lane (never touch the live hub).
* The "offline local scenes break after hub reboot" report (贴吧) is a single anecdote [C].
* Samsung's 30% figure, Xiaomi's 15 ms and Huawei's X2 Pro claims are vendor statements, not independent measures.
* Panel behaviour claims in section 0 come from grep over `unihome-panel.js` and `device-view.js` and the
  screenshots; a lane that edits the panel (R11 `ui5`) may already have changed them.

## 6. Sources

Fetched and read: ha_xiaomi_home README and wiki and discussions #180 / #486 / #567 / #767 / issue #1438;
mi.com HK hub page; Tuya Local Linkage and LAN Linkage docs; Aqara forum threads cited above; Huawei Control Panel
support page and HarmonyOS page; BigGo AWE 2026 summary; Hue iOS release notes and Hue.Events docs; IKEA support
pages and matter-smarthome.de; Samsung newsroom (SmartThings Now, local control) and SmartThings community local
notification post; Homey news, changelog and community threads; XDA Tuya article.
Dates: pages were read on 2026-12-04; release notes list changes up to Hue app 5.70 (2026-06-23).
