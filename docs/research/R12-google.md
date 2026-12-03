# R12 bench-google: Google Home, Gemini for Home, Nest Hub, HA Google Assistant, Alexa+

Lane `bench-google`, round R12, research only (2026-12-04). Nothing in the repo code, the live HA, the LAN or any
device was touched. Sources are linked inline; "user reports" are forum posts, not Google statements.
UniHome was read from `docs/ui.md`, `docs/ui/*.png`, `docs/PARITY.md` and the code at main 433146e.

## 0. Read this first (scope and caveats)

* **Language and region are the biggest constraint.** Gemini for Home voice, Ask Home and Help me create are
  listed only for the countries in Google's tables; mainland China is not on them, and Simplified Chinese is not
  a listed language. Traditional Chinese (Taiwan) is marked "coming in December" for the voice assistant only
  ([Gemini for Home voice assistant](https://support.google.com/googlehome/answer/16618650?hl=en),
  [Ask Home](https://support.google.com/googlehome/answer/16616424)). So the Google "AI" features below are the
  benchmark for UX ideas, not something the 4 Nest Hubs in this house can be assumed to deliver in Chinese.
  Which language the Hubs and the stored Google Assistant integration use is not known to this lane. Ask the conductor.
* The paid parts (Google Home Premium) are not options for this house anyway; the report treats them as design
  references.
* Google's own pages give no latency numbers. One press article quotes "under 100 ms" for on-device Gemini on the
  new Google Home Speaker ([TechTimes](https://www.techtimes.com/articles/319111/20260626/google-home-speaker-goes-sale-gemini-runs-device-best-features-cost-extra.htm));
  not verified, not used for any conclusion.

## 1. What Google does best for daily use

### 1.1 App structure: three tabs and Favorites

The redesigned Google Home app has three tabs. **Home** shows Favorites first, then all devices, then device types
(cameras, lighting, ...). **Activity** is "the single, all-encompassing history" for all devices in the Google
ecosystem, not only first-party ones, and holds camera event history. **Automations** holds routines
([Google Store guide](https://store.google.com/us/magazine/google-home-app-updates?hl=en-US),
[fall 2025 update](https://home.google.com/intl/en_uk/get-inspired/the-new-google-home-built-around-you/)).

What makes it quick to use:

* Favorites pin devices, actions and automations and can be grouped into custom groups (for example all lights,
  or several TVs); favorites can differ per surface (phone, tablet, watch)
  ([spring 2025 update](https://home.google.com/get-inspired/new-smarter-faster-see-the-latest-features/),
  [Google blog](https://blog.google/products-and-platforms/devices/google-nest/google-home-app-new-features/)).
* Pixel Quick Settings has a Home tile with the Favorites; cameras can be pinned to Favorites.
* Search bar on the Home, Activity and Automations tabs: quick search shows devices and automations as you type, free of charge
  ([Ask Home](https://support.google.com/googlehome/answer/16616424)).
* Video history "loads faster and smoother", double-tap skips 10 s (spring 2025 update, same link).

### 1.2 What makes control feel fast and reliable (mechanism, not marketing)

| Mechanism | What it does | Source |
| --- | --- | --- |
| Home Graph holds structure, rooms, device type and traits | "Turn off the lights" resolves to the room of the speaker you are talking to with no cloud round trip to each vendor. A device has at most one room. | [Home Graph primer](https://developers.home.google.com/cloud-to-cloud/primer/home-graph) |
| Report State | The integration pushes state to Home Graph, so Assistant does not send a QUERY to every vendor cloud before an EXECUTE ("brighten the living room" across several vendors). Required to ship a cloud-to-cloud integration. | [Report State](https://developers.home.google.com/cloud-to-cloud/integration/report-state) |
| Local Home SDK | EXECUTE and QUERY run on the Nest device over the LAN (mDNS/UDP/UPnP discovery, a bridge as proxy), with cloud as fallback. Google states lower latency and higher reliability. Not used for devices that need secondary user verification (locks). Which Nest device handles it is not deterministic. | [Local Home overview](https://developers.home.google.com/local-home/overview) |
| Matter | Matter devices are controlled locally without a vendor cloud. | [HA Matter](https://www.home-assistant.io/connectivity/matter/) |
| Home-level, not device-level choice of assistant | Switching to Gemini for Home applies to the whole home and cannot be reverted. | [Gemini for Home voice](https://support.google.com/googlehome/answer/16618650?hl=en) |

How HA uses the first two: with `report_state: true` HA pushes state to Google and, per the docs, this "speeds up response
time for actions affecting multiple entities" ([HA Google Home integration](https://www.home-assistant.io/integrations/google_assistant/)).
In HA's trait code, service calls are made non-blocking when report state is on (`blocking=not self.config.should_report_state`
in [trait.py](https://github.com/home-assistant/core/blob/dev/homeassistant/components/google_assistant/trait.py)),
so the voice reply does not wait for the device.
HA local fulfillment needs the Nest device and HA on the same LAN with mDNS, HTTP without an SSL certificate on the
HA side, and still uses the cloud for secure devices (locks, alarms) and as fallback (same HA page).

Lesson for UniHome: speed in Google comes from **state already known before the command** (push + Home Graph),
**a local execute path**, and **not waiting for the device to confirm**. That is the same direction as the R12 hub2 lane
(push first, optimistic write, echo confirms).

### 1.3 Natural-language automations (Ask Home, Help me create)

* You type or speak a sentence; the app generates an automation with **starters, conditions, actions**, shows a short
  overview, and you review and edit title, description and each part before saving. You can rate the result
  ([Help me create](https://support.google.com/googlehome/answer/15684131)).
* It suggests prompts ("Help me sleep better", "Save energy while I'm away") based on the devices you own (same page).
* Wording matters: "only once" or "the next time" creates a one-shot automation that deletes itself after it runs
  ([supported behaviours](https://support.google.com/googlehome/answer/15684394?hl=en)).
* Errors do not block saving: an automation with problems can be saved **inactive** and cannot be turned on until the errors are fixed.
  Typical errors: missing home address, missing device or behaviour, missing permission (notifications, presence), value out of the device range
  (Help me create page).
* Third-party devices may work only partly (on/off but not brightness or colour); Google says so in the supported-behaviours page.
* Automation names must be unique; the app adds a number on a clash.
* Availability: creating automations by language needs Google Home Premium and an adult admin; quick search, simple queries
  and simple real-time control are free ([Ask Home](https://support.google.com/googlehome/answer/16616424)).
* Ask Home also stores household facts ("I work from the office on Tuesdays and Thursdays") and uses them in later
  questions; the user can ask what it remembers and delete it (Ask Home page).

### 1.4 Camera and history

Gemini for Home camera features ([camera features](https://support.google.com/googlehome/answer/15542305)):

* **AI descriptions**: short and long text per recorded event, for example "dog barking and digging in garden" instead of
  "animal detected"; can include sounds (doorbell, glass breaking, siren, footsteps, ...) when the camera microphone is on.
  Pet Memory names pets after the user describes them.
* **AI notifications**: the short description sits inside the push notification; the first "Person seen" is later updated to the richer text.
* **Home Brief**: an evening summary in the Activity tab; the user says what to include ("mention birds"); follow-up questions allowed. On displays it plays with clips.
* **Video history search**: natural-language search ("were any packages delivered yesterday?") from the search box or by voice on speakers and displays.
* Thumbs up/down on every description feeds back into quality.
* Limits: Nest cameras set up in Google Home only, adult admins only, paid Advanced plan. Third-party (HA) cameras are not covered by
  Help me create or AI descriptions; HA can only expose a camera stream (`camera` domain, streaming) to Google.

What to copy: **a text description for every event, one summary a day, one search box, and feedback buttons.** The
description text can come from any local source; it does not need Google's cameras.

### 1.5 Nest Hub and the Gemini for Home voice assistant

* Complete Gemini for Home voice is listed for Google Home Speaker (2026), Nest Hub (1st and 2nd gen), Nest Hub Max, Nest Audio,
  Nest Mini (2nd gen) and Home Mini (1st gen); older speakers get most features without Gemini Live. Minimum firmware: Cast 3.76 for
  speakers, Fuchsia 28 for displays ([voice page](https://support.google.com/googlehome/answer/16618650?hl=en)).
* Free tier: smart home control, media search, alarms and timers, lists and reminders, questions. Continued Conversation
  (no wake word for follow-ups). Gemini Live and camera search are paid.
* Household settings: voice, response filter for guests and kids, Voice Match, history in Home History.
* Matter hubs: Nest Hub (2nd gen), Hub Max, Google TV Streamer and Nest Wifi Pro are Thread border routers; the
  others are Matter hubs without Thread ([Matter supported devices](https://developers.home.google.com/matter/supported-devices)).
* HA can put a dashboard view on a Cast display with `cast.show_lovelace_view`; this needs an HTTPS URL for HA, and Cast
  devices resolve hosts through Google's public DNS, so media URLs must use an IP or a public name
  ([HA Cast](https://www.home-assistant.io/integrations/cast/)). Relevant for the voice2 lane's Nest TTS.
* **Reliability warning from users:** HA community and Google forum posts report that after the move from Assistant to Gemini,
  exact commands ("kitchen light number two", phrase-triggered routines, HA scripts) got less reliable, and one HA user
  concludes Assistant matched fixed intents while Gemini interprets text
  ([HA forum](https://community.home-assistant.io/t/trying-to-migrate-voice-activated-scripts-from-google-assistant-to-gemini/976363),
  [Google forum](https://support.google.com/googlehome/thread/441247688/gemini-does-not-understand-automations?hl=en)).
  Google's own community guide suggests a single-tap Quick Action when a complex command fails
  ([guide](https://support.google.com/assistant/community-guide/441911995/guide-google-assistant-to-gemini-transition-timelines-smart-home-control-and-what-to-expect?hl=en)).
  These are anecdotes, but they support one design rule: **simple commands need a deterministic path; the LLM is for the rest.**

### 1.6 Setup

Account linking asks for rooms and nicknames right after the device list arrives, and `request_sync` re-sends changes
([HA Google Home](https://www.home-assistant.io/integrations/google_assistant/)). A smart plug can be given a device type
(for example "Light") in the Google Home app so that "turn off the lights" includes it
([plug device type](https://support.google.com/googlehome/answer/9921419?hl=en-AU)).

## 2. The HA Google Assistant integration (what UniHome entities become)

Facts from the [HA page](https://www.home-assistant.io/integrations/google_assistant/) and
[const.py](https://github.com/home-assistant/core/blob/dev/homeassistant/components/google_assistant/const.py):

* Two ways to link: Home Assistant Link (a paid Nabu Casa subscription, no ports or certificates) or the manual
  route (Google Home Developer Console project, public HTTPS URL, service account, HomeGraph API). Manual projects are in test
  mode; the docs say sync can start failing after about 30 days while control keeps working.
* Exposure is explicit: the Voice assistants page has an "Expose" tab per assistant; "Expose new entities" is off by
  default for Alexa and Google; an entity needs a unique ID to have voice settings
  ([expose entities](https://www.home-assistant.io/voice_control/voice_remote_expose_devices/)).
* Names: Google uses the first alias as the main name and the rest as alternatives; Alexa uses only the first; Assist uses all
  ([aliases](https://www.home-assistant.io/voice_control/aliases/)). HA's naming advice: the entity name need not contain the area; if it does,
  add an alias without it (same page).
* Rooms: entities in an HA area get a room hint; scripts and scenes must be in an area or other household members cannot see them;
  automatic room assignment fails if the Google account has several homes.
* Locks, alarms and door/garage/gate covers cannot be opened by voice unless `secure_devices_pin` is set; closing and locking need no PIN.
* `media_player` is exposed but may not render well in the Google Home app although voice works.

HA entity to Google device type (the ones UniHome produces):

| UniHome platform | HA domain / device_class | Google type | Notes |
| --- | --- | --- | --- |
| light | `light` | LIGHT | brightness, colour, colour temperature |
| switch (plain) | `switch`, no class | SWITCH | "turn off the lights" does **not** include it |
| switch (outlet service) | `switch` + class `outlet` | OUTLET | UniHome does not set the class today |
| cover | `cover` + `curtain`, `shutter`, `window`... | CURTAIN, SHUTTER, WINDOW, else BLINDS | UniHome sets `curtain`, `window`, `shade` |
| climate | `climate` | THERMOSTAT | modes: off, heat, cool, heatcool, fan-only, dry, eco |
| fan | `fan` | FAN | air purifiers and fresh-air units also map to FAN |
| humidifier | `humidifier` (+ class) | HUMIDIFIER, DEHUMIDIFIER | not in Google's Matter device list |
| vacuum | `vacuum` | VACUUM | dock, start, stop, pause |
| lock | `lock` | LOCK | PIN needed to unlock |
| media_player | `media_player` (+ class speaker or tv) | SETTOP, SPEAKER, TV | give speakers `device_class: speaker` |
| scene, button | `scene`, `button` | SCENE | needs an area for shared households |
| sensor | only classes temperature, humidity, aqi, co2, pm2.5, pm10, voc, co | SENSOR | other sensors are not exposed |
| binary_sensor | only classes door, window, garage_door, opening, lock, smoke, moisture, co | SENSOR, DOOR, WINDOW ... | motion and presence are not in the HA list |
| camera | `camera` | CAMERA | stream only; UniHome has no camera platform |

Matter route (home-assistant-matter-hub is already installed in this house): bridged devices look normal in Google Home and the bridge shows as
an inert "Control Bridge". Google supports a limited Matter type list ([supported devices](https://developers.home.google.com/matter/supported-devices)):
vacuum, air purifier, dishwasher and similar types work in the app only, not by voice, and a humidifier is not in the list.
An on/off light switch cannot be bound. Remote unlock and voice unlock are off for locks without a PIN requirement.
Thread sleepy devices must wake within 3 s or Home Graph may show them offline.
Matter is local and has no cloud project, so it fits this house better than the manual cloud route.

## 3. How UniHome and HA devices should be named and typed

Rules that make Google (and Assist, Alexa, Siri) pick the right device on the first try. Each rule is tied to a mechanism above.

1. **One voice name per physical device, taken from the primary entity.** UniHome already gives the primary entity the device
   name (`_attr_name = None`) and later entities the spec text (`entity.py`). Expose only primary entities of controllable
   types. Do not expose secondary entities ("指示灯", "童锁", "夜灯模式"): each one is one more name Google can match, and
   a second entry for the same lamp shows up as a duplicate device in the app (an HA user reports the same lamp twice when two sources
   expose it: [HA forum](https://community.home-assistant.io/t/duplicate-devices-in-google-home/364734/2)).
2. **Name = what you say, without the room.** Google resolves the room from Home Graph (the speaker's room or the room you
   name), so "客厅吸顶灯" in room 客厅 should be reachable as "吸顶灯" too. Keep the full name as alias 2 and the short name as alias 1
   (HA: Google uses the first alias as the main name; Alexa uses only the first).
3. **Unique inside a room.** Two "台灯" in one room is ambiguous. One user reports that "kitchen light number two" switched on all
   kitchen lights under Gemini ([MSN article](https://www.msn.com/en-in/news/other/gemini-made-my-google-home-worse-at-the-basics-so-i-moved-my-voice-control-to-home-assistant/ar-AA2hsdCr)).
   Flag duplicates per area and suggest a distinguishing word (left/right, 主/次).
4. **Short and speakable:** one to three syllables or words plus the type word. Avoid model numbers, "开关 1", and cloud defaults such as
   "BLE 2038"; UniHome already treats those as placeholders (`is_placeholder_name`).
5. **Every device in exactly one area.** Google allows one room per device; HA area is the room hint. UniHome sets `suggested_area`
   from the Mi Home room and creates the area when missing. Rooms 未分配 mean no room commands. Scenes and scripts also need an
   area for shared Google households.
6. **Type matters more than name for group commands.** "Turn off the lights" targets Google type LIGHT. A wall switch that switches a
   ceiling light is a `switch` entity in UniHome with no device class, so it is type SWITCH and is skipped. Provide a per-device "this is a
   light" choice (Google offers the same for plugs) and set `device_class: outlet` for outlet services.
7. **Set device classes on everything that has one:** covers (`curtain`, `shutter`, `window`, `garage`, `gate`, `door`), media players
   (`speaker`, `tv`), humidifier vs dehumidifier, binary sensors (`door`, `window`, `smoke`, `moisture`, `co`) and sensors
   (`temperature`, `humidity`, `aqi`, `pm25`...). Without the class, HA does not expose the sensor to Google at all.
8. **Locks and door-type covers:** expose only with a PIN decision made by the user; never auto-expose.
9. **Scenes as voice macros.** Alexa and Google run scenes by name; HA users expose scripts as scenes for that
   ([HA forum tip](https://community.home-assistant.io/t/tip-build-alexa-routines-for-ha-scenes-from-a-plain-english-alexa-prompt/1027390)).
   UniHome already creates scene entities from Mi Home manual scenes; they need areas and short names.
10. **Language of the names.** Names must be in the language the speaker is set to. If the Hubs stay on a language Gemini for Home does
    not list, the Chinese name is matched by HA Assist or Siri, not by Google. Keep Chinese as alias 1 for Assist and add an English alias
    only when a Hub runs in English.
11. **Bridges:** for Matter, Google hides unsupported types (vacuum and purifier have no voice control, humidifier is missing). Do not
    promise Google voice for those; keep them on Assist.

## 4. Amazon Alexa+ (brief)

* **Routines by sentence.** Alexa+ builds a routine from a spoken or typed description such as "play music and turn on the lights in my bedroom every
  weekday at 7" ([Amazon help](https://us.amazon.com/gp/help/customer/display.html?nodeId=TR10VgRL0uV9H384FM)). An HA user documents building routines for exposed
  HA scenes from one prompt and notes that Alexa has no public routine API, so they cannot live in config files
  ([HA forum](https://community.home-assistant.io/t/tip-build-alexa-routines-for-ha-scenes-from-a-plain-english-alexa-prompt/1027390)).
* **Cameras.** Alexa+ summarises and searches events of Ring cameras with a Ring AI subscription
  ([Amazon help](https://us.amazon.com/gp/help/customer/display.html?nodeId=T7GC3celk8D8qJU6Ny)). HA cameras can be shown on Echo Show only through a public HTTPS stream with
  preload so the 6 s limit is met ([HA Alexa](https://www.home-assistant.io/integrations/alexa.smart_home/)).
* **Naming and typing in HA:** `entity_config` takes `name`, `description` and `display_categories` (for example `LIGHT` for a switch); sensors and routines
  triggers need proactive events; Alexa uses only the first alias (HA pages above).
* **Local control** comes from Matter: Amazon says Matter devices connect without a hub or skill and are controlled locally
  ([Amazon Matter](https://developer.amazon.com/ja-JP/docs/alexa/smarthome/matter-support.html)).
* **Availability:** the countries named so far do not include China ([Amazon](https://aboutamazon.com/news/devices/alexa-plus-international-launch)).
  Alexa+ is a reference only. The one idea worth taking over is "describe it in a sentence, review the draft, finish", which UniHome AI rules already follow.

## 5. UniHome today (from `docs/ui.md`, screenshots and code)

Note: `docs/ui.md` still lists Devices, Advanced and AI as the top-level pages; the current screenshots show five tabs (设备, 多生态, 能源, 切换助理, 高级).
`docs/ui.md` is a little behind.

Strengths already on par or ahead of Google:

* Device page grouped by room with search, room chips, type chips and status chips (全部 / 本地 / 云端 / 离线); one card shows name, state, controls and a path badge. The mobile layout is a single column.
* **Path transparency** (本地 / 云端 / 无链路 badge with the reason) has no Google equivalent.
* AI page follows the same safe pattern as Help me create: text, preview steps, confirm, audit, undo, rules shown in words with approve and pause.
* Offline devices are visibly greyed with a reason.

Gaps seen:

* Panel is admin-only (`require_admin=True`), so household members have no UniHome view; Google gives every household member Home and Activity.
* No Favorites, no pinned devices, no scene strip. The default view is the whole house sorted by room.
* No activity or history view for devices (the Logs tab is for UniHome internals; the AI audit covers only AI actions). Google's Activity tab is the main "what happened" place.
* No camera platform (`docs/PARITY.md` section 3 and backlog item 1).
* Controls call HA services and wait for the HA state to change; the panel does not show a pending state (hub2 owns write feedback in `entity.py`).
* Entities carry no aliases and no voice-readiness check; `switch` entities have no device class and there is no "treat as light" option.
* The AI steward writes a result on an interval, but there is no daily brief, and nothing is spoken (voice2 lane works on speaking).

## 6. Gap table

Effort: S = under a day, M = a few days, L = more than a week. Impact: H, M, L for daily use in this house.

| # | UniHome today | Gap vs Google/Alexa | What to build | Effort | Impact |
| --- | --- | --- | --- | --- | --- |
| 1 | Whole-house room list; no pinned devices | Favorites on the first screen, per user and per surface | "Favorites" strip at the top of 设备: star on a card, order kept in panel options or `localStorage`; also scenes and AI rules; include a custom group (all lights in a room) with one tap | S | H |
| 2 | No device history view | Activity tab with every event of every device | "Activity" page built from HA logbook/history websocket, AI audit and UniHome path events; one line per event with device, room, time; filter by room and type | M | H |
| 3 | Service call then wait for state | State known before the command, no wait for confirmation | Panel shows the new value at once and a small pending dot until the state echo arrives; on error roll back and show the reason (works together with hub2 entity-side optimism) | S | H |
| 4 | Names from Mi Home cloud, no aliases | Home Graph names, rooms, unique per room | "Voice names" check on the AI or Settings page: find duplicates per area, names containing the room, placeholders, unassigned areas; one click writes short aliases to the HA entity registry | M | H |
| 5 | `switch` without class; wall switches stay SWITCH | Device type decides group commands ("all lights") | Set `device_class: outlet` for outlet services; add per-device display option "treat as light" (like `display_set`), applied in the HA exposure layer and the panel icon | M | H |
| 6 | Everything can be exposed by HA's own rules | Explicit, small exposure per assistant | "Expose to voice" preset in the panel: expose primary entities of safe types to Assist (and the Matter hub list), keep locks and covers of type door off, reuse the AI allow-list | S | M |
| 7 | Steward result on an interval, no summary | Home Brief each evening, follow-up questions | Daily brief from the steward and Activity data (offline devices, doors left open, energy, AI actions), shown on the AI page and spoken by voice2 on the chosen speaker | M | M |
| 8 | AI rules compile to words, approve to enable | Help me create: suggestions, edit parts, save inactive on errors | Keep the rule flow; add suggested sentences from the device list, show rules as starters / conditions / actions, and save a rule with errors as disabled with the reason | S | M |
| 9 | Exact-command path being added by voice2 | Gemini users report worse exact commands | Keep the non-LLM fast path for on/off/brightness/temperature and make it the default for Assist; use scenes and Favorites as the one-tap alternative to long phrases | S | H |
| 10 | No camera platform | Event text, daily brief, video search (Nest only) | Camera platform (planned P2) with event clip entities; later a local text description per clip. Depends on which cameras the house has; ask before starting | L | M (unknown) |
| 11 | Admin-only panel | Every household member sees Home and Activity | Read-and-control "Home" page without admin rights (device list, Favorites, scenes only, no settings), or point family to an HA dashboard generated from Favorites | M | M |
| 12 | Device search only | Quick search over devices and automations as you type | Include scenes, AI rules, rooms and pages in the existing search box | S | L |
| 13 | Path badge only on cards | Google shows Offline plainly | Keep; add a single "house health" line at the top (n offline, n on cloud) that opens the filtered list | S | L |
| 14 | No Google/Nest guidance in the docs yet | Local fulfillment, report_state, Matter hub | Do not build cloud linking (needs a public URL or a paid link). Use the existing Matter hub for Google and Assist for voice; pass this to voice2 for `docs/voice.md` | S | M |

## 7. Top 10 recommendations (in order of value for the effort)

1. **Favorites strip plus one-tap scenes and groups** on the 设备 page (gap 1). The most visible daily-use gain; Google builds its Home tab around it.
2. **Pending dot and instant value on every control** in the panel, with rollback and a clear error (gap 3). Pair it with hub2's entity-side change.
3. **Keep a deterministic fast path for simple commands** and prefer it in the Assist pipeline (gap 9). Gemini user reports show why.
4. **Voice-name check and alias writer** (gap 4): duplicates per room, placeholders, room words in names, short alias first.
5. **Device typing fixes** (gap 5): outlet class on outlet services and a "treat as light" option for wall switches, so "关所有灯" includes them.
6. **Activity page** (gap 2): one place for "what happened", from logbook, AI audit and path events, filterable by room.
7. **Expose-to-voice preset** (gap 6): primary entities only, locks and door covers off by default, based on the AI allow-list.
8. **Daily brief** (gap 7), spoken through the voice2 speaker chain, with offline devices and open doors first.
9. **Help-me-create style polish for AI rules** (gap 8): suggestions from the device list, starter/condition/action view, save as disabled on errors.
10. **Non-admin Home page for the household** (gap 11), after the Favorites strip exists, so family can use the same screen.

Defer: cloud linking to Google (public URL or paid link), Gemini Live style chat, pet recognition, camera AI descriptions until the
camera platform and the camera models in this house are known.

## 8. Not verified or open

* The language of the 4 Nest Hubs and the state of the stored Google Assistant integration are unknown here. Ask the conductor before choosing alias languages.
* Whether the HA entity registry in the live house already holds aliases, and which entities the Matter hub exposes. Read-only check by the conductor, not done here.
* No latency numbers from Google. Latency work should rely on UniHome's own bench numbers.
* Google's table check marks for Premium plans were not machine-readable on two pages; plan membership is taken from their text lists.
* Forum posts about Gemini regressions are user reports from 2026; Google may have changed behaviour since.

## 9. Sources

Google: [Ask Home](https://support.google.com/googlehome/answer/16616424),
[Help me create](https://support.google.com/googlehome/answer/15684131),
[supported starters, conditions, actions](https://support.google.com/googlehome/answer/15684394?hl=en),
[camera features](https://support.google.com/googlehome/answer/15542305),
[Gemini for Home voice](https://support.google.com/googlehome/answer/16618650?hl=en),
[Gemini for Home features and countries](https://support.google.com/googlehome/answer/16613534?hl=en),
[plug device type](https://support.google.com/googlehome/answer/9921419?hl=en-AU),
[Google Home app guide](https://store.google.com/us/magazine/google-home-app-updates?hl=en-US),
[spring 2025 update](https://home.google.com/get-inspired/new-smarter-faster-see-the-latest-features/),
[fall 2025 update](https://home.google.com/intl/en_uk/get-inspired/the-new-google-home-built-around-you/),
[Home Graph](https://developers.home.google.com/cloud-to-cloud/primer/home-graph),
[Report State](https://developers.home.google.com/cloud-to-cloud/integration/report-state),
[Local Home SDK](https://developers.home.google.com/local-home/overview),
[Matter supported devices](https://developers.home.google.com/matter/supported-devices).
Home Assistant: [Google Home integration](https://www.home-assistant.io/integrations/google_assistant/),
[expose entities](https://www.home-assistant.io/voice_control/voice_remote_expose_devices/),
[aliases](https://www.home-assistant.io/voice_control/aliases/),
[Alexa Smart Home](https://www.home-assistant.io/integrations/alexa.smart_home/),
[Cast](https://www.home-assistant.io/integrations/cast/),
[google_assistant const.py](https://github.com/home-assistant/core/blob/dev/homeassistant/components/google_assistant/const.py),
[trait.py](https://github.com/home-assistant/core/blob/dev/homeassistant/components/google_assistant/trait.py).
Amazon: [routines by voice](https://us.amazon.com/gp/help/customer/display.html?nodeId=TR10VgRL0uV9H384FM),
[camera features](https://us.amazon.com/gp/help/customer/display.html?nodeId=T7GC3celk8D8qJU6Ny),
[Matter](https://developer.amazon.com/ja-JP/docs/alexa/smarthome/matter-support.html),
[countries](https://aboutamazon.com/news/devices/alexa-plus-international-launch).
Community (user reports): the HA forum threads linked inline and the Google forum thread on Gemini and automations.

Content from the web sources was rephrased for licensing compliance.
