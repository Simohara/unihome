# R12 bench-apple: Apple Home, HomeKit, Matter, Siri and HomePod

Date: 2026-12-04. Lane `bench-apple`, research only, no code changed. UniHome at `main` 433146e (v0.1.14).
Live facts used (from the conductor, not re-checked): HA 2026.10.4 on macOS, HomeKit Bridge
"HASS Bridge:21064", home-assistant-matter-hub, 3 HomePod mini as `apple_tv` and Music Assistant players
(`media_player.ci_wo`, `.ke_ting`, `.shu_fang`), pipelines "Home Assistant" (en), "OPENAI" (zh), "本地 Qwen" (zh,
switched off on purpose), STT `stt.macos_hear`, TTS `tts.macos_say` / edge_tts / google_translate, no wake word,
no satellites, UniHome AI agent and `unihome.ai_command` (R9), central hub `central_mips` with 54 devices.

Evidence labels: **[official]** Apple or Home Assistant (HA) documentation, **[project]** the project's own
docs or release notes, **[community]** forum or issue reports (real, but not a guarantee), **[inference]** my
reading, not tested. Nothing here was tested against a real HomePod, the live HA or the home LAN.

## 0. Summary

1. Apple Home controls what it can see through three doors: native HomeKit accessories, Matter accessories, and
   bridges. HA reaches it through two bridges: **HomeKit Bridge** (HAP, one bridge up to 150 accessories) and
   **home-assistant-matter-hub** (HAMH, Matter). Both export HA *entities*, so what Siri and the Home app show is
   decided by the entity's domain, device class, name and the room the user sets inside Apple Home.
2. Apple Home keeps its **own copy of names and rooms**. HA areas never reach it (HAMH sends a room label, but
   no controller reads it). A name is read once when the accessory is added. So UniHome cannot "fix names later";
   it has to get names right before the first pairing and give the user a checklist for the Home app.
3. The Siri side that works well for control is plain HomeKit (local, runs on the HomePod home hub, no LLM).
   The Siri side that talks to an LLM is a Shortcut that calls HA Assist. It is a separate path with real limits
   (phrase = shortcut name, HomePod reports below).
4. Siri AI (the new LLM Siri of iOS 27) is **not available in mainland China** and is not yet on HomePod. Plan for
   the old Siri + HomeKit + Shortcuts, not for Siri AI.
5. HomePod as a TTS speaker through the `apple_tv` integration has a known ~10 s limit in pyatv. Long or slow TTS
   fails. Music Assistant's AirPlay provider is a different code path with native announcements.
   UniHome AI answers take ~6 s to generate, so this limit matters for UniHome AI spoken answers.

## 1. How Apple Home presents devices today (iOS 27, Dec 2026)

### 1.1 Model and what the Home tab shows

* Structure: Home > Zones > Rooms > Accessories, plus Groups, Scenes and Automations.
  A room is an optional label; a zone groups rooms ([Apple: organise accessories](https://support.apple.com/en-in/126180)). **[official]**
* The Home tab groups **Categories** (Lights, Climate, Security, ...) at the top, then Rooms and Favourite
  Accessories ([apple.com/home-app](https://www.apple.com/home-app/)). **[official]**
* Siri "identifies your accessories by their names, location, and other details that you've added to them in the
  Home app", and a home hub (HomePod, HomePod mini, Apple TV, now HomeView) lets Siri control the home from
  anywhere ([Apple: control your home with Siri](https://support.apple.com/en-me/HT208280)). **[official]**
* A HomePod controls all accessories **in the room it sits in** with "turn off the lights". Rooms/zones give
  commands like "turn off the lights downstairs". Locks cannot be unlocked by voice while the iPhone is locked
  (same Apple page). **[official]**
* The old HomeKit architecture ended on 2026-02-10; the new architecture moves state tracking to the home hub
  (HomePod/Apple TV), which keeps a live connection to all accessories. Status, automations and sharing become
  faster and more consistent ([MacRumors](https://www.macrumors.com/2026/02/10/update-apple-home-app-by-tomorrow/),
  [matter-smarthome.de](https://matter-smarthome.de/en/products/apple-finally-switches-home-architecture-for-matter/)). **[official]/[community]**
  Consequence for UniHome: an Apple Home "slow" feel is mostly bridge state latency; the hub does the polling of
  the bridge, not the phone.
* iOS 27 (shipped Sept 2026): Apple Intelligence in the Home app is camera-centred (AI clip summaries,
  grouped notifications, 4K HomeKit Secure Video). Siri AI is a beta, English first, **not in China**, and not yet
  on HomePod; the new HomeView ($299, Siri AI) is not on sale in the EU or China
  ([Apple newsroom, WWDC26](https://www.apple.com/newsroom/2026/06/apple-unveils-next-generation-of-apple-intelligence-siri-ai-and-more/),
  [Apple HomeView](https://www.apple.com/newsroom/2026/10/meet-apple-homeview-a-new-way-to-enjoy-entertainment-and-manage-the-home/),
  [technology.org](https://www.technology.org/2026/09/09/ios-27-homekit-home-app-changes/)). **[official]**
* Robot vacuums are a Matter device type since iOS 18.4. In Apple Home they must be a standalone Matter device
  and every home hub must run 18.4 or later, otherwise the vacuum does not show up
  ([HAMH FAQ](https://github.com/RiDDiX/home-assistant-matter-hub/blob/main/docs-site/docs/faq.md)). **[project]**

### 1.2 What makes Siri and the Home app work well (rules the data supports)

| Rule | Why | Source |
| --- | --- | --- |
| Put every accessory in exactly one room; keep room, zone and scene names unique | Siri resolves a command through room, zone, group, scene and attribute context before it uses the device name | Apple page above; [HomeKit Helper](https://sites.google.com/view/homekit-helper/tips/device-names-siri-interactions) **[community]** |
| Short device names, no room in the name when the room is clear ("Lamp" in room "Study") | The Home app strips the room part of a name it repeats and Siri uses the room as context | HomeKit Helper **[community]**; HA says the same for Assist: name the thing, not where it is ([HA naming](https://www.home-assistant.io/docs/configuration/customizing-entities/)) **[official]** |
| Same-room duplicates get a natural distinguisher ("Left spot", "Ceiling light"), not "Switch 2" | Siri cannot disambiguate numbered names and the user will not say "switch two" | HomeKit Helper **[community]** |
| Right device type (light vs outlet vs fan) | Siri picks verbs and attributes by type: brightness, colour, temperature, "open", "lock" | Apple Siri page **[official]** |
| Scenes: unique names, not equal to a room or device; Siri can run a scene but the "turn off" of a scene does not exist | Say "set <scene>" | HomeKit Helper **[community]** |
| A home hub for remote use, automations and Matter/Thread | Apple requires a hub for these | [Apple: home hub](https://support.apple.com/en-us/HT207057) **[official]** |

Chinese note: Apple Home takes any Unicode name (no alias, no pinyin). Names that are short and spoken the way the
family says them ("书房台灯") are best. **[inference]** HomeKit and Matter have **no alias concept**: Matter's
`nodeLabel` is one string of at most 32 characters, so HA Assist aliases do not help Siri ([HAMH FAQ](https://github.com/RiDDiX/home-assistant-matter-hub/blob/main/docs-site/docs/faq.md)). **[project]**

## 2. How HA entities, and so UniHome entities, surface in Apple Home

### 2.1 HomeKit Bridge (HA core integration)

Facts from the [HomeKit Bridge docs](https://www.home-assistant.io/integrations/homekit/) **[official]**:

* **150 accessories per bridge** (HAP limit); use several bridges beyond that. Each home hub must track every
  bridged accessory, so many accessories slow older hubs; the docs advise disabling HomeKit on old hubs.
* Default filter: every entity except hidden entities and categorised ones (config, diagnostic, system).
  This is why UniHome's `link_*` statistics and `spec_missing` sensors (diagnostic category) stay out of Apple Home.
* The accessory id (`aid`) is built from the `entity_id`. If an entity has no `unique_id` and its `entity_id`
  changes, all Home-app settings (room, name, scenes) are lost. UniHome entities have `unique_id = <did>_<key>`
  (`custom_components/unihome/entity.py`), so renaming the entity_id keeps the registry link, but changing the
  `entity_id` still changes the `aid` (the docs tie `aid` to `entity_id`). Treat entity_id as frozen once paired. **[inference]**
* **The name is cached by HomeKit on first run.** A change needs `homekit.reset_accessory`
  ([doc](https://www.home-assistant.io/actions/homekit.reset_accessory/)).
* Domain to accessory type (full table in the docs): `light` Light (on/off, brightness, rgb), `switch` Switch
  (can be Outlet, Faucet, Sprinkler, Valve), `cover` WindowCovering (position) or GarageDoorOpener/Door by
  device class, `climate` Thermostat or HeaterCooler (two or more fan speeds or swing), `fan` Fan or AirPurifier,
  `humidifier`, `water_heater`, `alarm_control_panel` SecuritySystem,
  `vacuum`/`scene`/`script`/`button`/`automation`/`remote` all become a plain **Switch**,
  `select` a power strip with one button per option, `device_automation` triggers a stateless button,
  `media_player` a set of switches (or Television/Receiver with `device_class` tv/receiver),
  `camera` Camera, `lock` DoorLock.
* **Accessory mode** (one bridge per entity) is required for cameras, locks, TV media players and activity
  remotes.
* `sensor` becomes a Temperature/Humidity/AirQuality/CO/CO2/Light sensor **only** when the unit and
  `device_class` match (for example `°C` with `temperature`). `binary_sensor` supports `co2, door, garage_door,
  gas, moisture, motion, occupancy, opening, smoke, window`; **anything else defaults to `occupancy`.**

What this means for UniHome today:

| UniHome fact (code) | Result in Apple Home |
| --- | --- |
| `svc_label` appends the MIoT `siid` when a service name repeats (`unihome/core/entities.py:402-405`) | Dual-key switch shows as "开关 2" / "开关 3": hard to say, ambiguous for Siri |
| `UniHomeEntity` uses `has_entity_name` and `name=None` for the main entity (use_device_name) | Good: the main entity takes the device name ("书房台灯"); secondary entities read "<device> <function>" |
| `coerce_device_class()` returns `None` for an unknown class (`entity.py`) | `binary_sensor` without a class turns into an *occupancy* sensor in Apple Home |
| `suggested_area` is set from the Mi Home room only when the device has no area (`runtime.py:1648-1650`) | HA area is right, but Apple Home room is **not** set by either bridge |
| `vacuum` platform exists | HomeKit Bridge shows only an on/off switch; room cleaning needs Matter (HAMH Server Mode) |
| `lock` platform exists | Must be paired in accessory mode, with its own pairing code |
| Mi Home cloud scenes become `scene` entities named from Mi Home | Switch in Apple Home; Siri runs them with "set <name>" if the name is unique |
| `event` / `device_trigger` entities for wireless buttons | Can become Apple Home button triggers (HomeKit Bridge DeviceTriggerAccessory) so Apple automations can use Xiaomi buttons; one button shows by number, not by name |
| Child-lock style `physical-controls-locked` switches are plain `switch` entities (`_PRIMARY_SERVICES`) | They clutter Apple Home; they are config-like and should be `entity_category: config` **[inference]** |

### 2.2 home-assistant-matter-hub (HAMH)

* HA does not export to Matter by itself; a bridge app is needed
  ([The Home Smart Home](https://thehomesmarthome.com/matter-and-home-assistant-seamless-setup/)). **[community]**
* **Project status matters.** The original `t0bst4r/home-assistant-matter-hub` was **ended in January 2026**
  (no fixes, no support; [repo notice](https://github.com/t0bst4r/home-assistant-matter-hub)). The maintained
  successor is the fork [`RiDDiX/home-assistant-matter-hub`](https://github.com/riddix/home-assistant-matter-hub)
  (stable v2.1.0 line, 2.2.0 alpha as of the search). Check which one the live HA runs; if it is the original,
  plan a move to the fork. Action only through the user. **[project]**
* Names: Matter `nodeLabel` comes from HA `friendly_name`. HA 2026.4 changed `friendly_name` so entity names always
  include the device name; names in Apple Home changed after that update for some users.
  Fix in HAMH: `customName` per entity, which beats `friendly_name`. Renames in HA reach the bridge within about
  60 s, but **Apple Home reads the name once** and never takes a rename for an accessory already added.
* Rooms: HAMH sends the HA area in a Matter `FixedLabel` ("room"); **no major controller (Apple, Google, Alexa)
  reads it**. Rooms must be set by hand in Apple Home.
* Limits seen in the FAQ: Apple Home shows an old battery percentage (Matter `BatPercentRemaining` is not
  subscribed by the Apple stack); scripts/scenes/buttons are momentary switches (some controllers choke on the
  on/off flip, option `disableMomentaryFlip`); selects and alarm panels become Matter ModeSelect devices; a
  humidity/temperature sensor needs `autoComposedDevices` for Apple Home to show humidity; HAMH runs in one
  process (400-600 MB even idle), and more bridges do not reduce memory.
* HomeKit Bridge vs HAMH for this house **[inference]**: HomeKit Bridge is already paired, lighter, and has the
  better coverage of locks, cameras and TV; HAMH is needed for robot vacuum and for Matter-only controllers
  (Alexa, Google, SmartThings, Aqara). Do not export the same entity through both to Apple Home: Apple shows two
  tiles and the user will control the wrong one.
* HomePod minis are Thread border routers and home hubs. Reports of HA losing a Matter/Thread connection through
  a HomePod mini exist ([community thread](https://community.home-assistant.io/t/ha-loses-mater-thread-connection-apple-homepod-mini-from-time-to-time-ipv6-network-is-unreachable-from-time-to-time/1005946)).
  UniHome uses neither Thread nor Matter, so this is not on our path. **[community]**

### 2.3 Which entities should go to Apple Home

HA's own advice for Assist applies equally here: export the minimum, because every exported entity costs matching
time and hub tracking ([HA best practices](https://www.home-assistant.io/voice_control/best_practices/)). **[official]**
A good default for UniHome devices **[inference]**: lights, switches/outlets, covers, climate, fans, humidifiers,
locks (accessory mode), key sensors (temperature, humidity, door, motion, smoke, water leak, air quality),
wireless-button triggers, a short list of scenes. Not exported: config/diagnostic entities, `number`, `text`,
`time`, `update`, `notify`, battery sensors (Apple shows battery on the parent), vendor-specific selects.

## 3. Siri to Home Assistant Assist

Four distinct paths. Pick by job.

| Path | What happens | Good for | Limits |
| --- | --- | --- | --- |
| A. Siri to HomeKit (bridge) | Siri parses the sentence itself; hub sends commands to HomeKit Bridge/HAMH; HA runs the service | On/off, brightness, colour, temperature, scenes, locks, "is it on?" | No LLM, no custom sentence, no Chinese free text outside Siri's grammar; entities must be exported and named well |
| B. Siri to Shortcut to Companion "Assist prompt" | "Hey Siri, <shortcut name>" runs a Shortcut; the Companion action **Assist prompt** sends text to a chosen pipeline and returns the answer | Free-form, LLM, UniHome AI | The shortcut name is the whole trigger phrase; HomePod audio caveat below |
| C. iPhone entry points to "Assist in app" | Action button, Control Center, Lock Screen widget, Back Tap, or Voice Control custom phrase start Assist with a chosen pipeline | Hands-on, no wake word | Phone only; Voice Control is system-wide and may fire by mistake ([HA: Assist on Apple](https://www.home-assistant.io/voice_control/apple/)) |
| D. HomePod "personal requests" | The HomePod recognises the speaker's voice and uses the iPhone for personal data ([Apple](https://support.apple.com/en-au/guide/homepod/apd1841a8f81/homepod)) | Messages, reminders | Not a path to HA. It is what lets a HomePod hand a shortcut to a nearby iPhone |

Details for B and C:

* Companion actions come from Apple's App Intents. "Assist prompt" (send text, get the reply for later
  actions) and "Assist in app" (open Assist with a pipeline, optionally start voice) are documented
  ([Companion: App Intents](https://companion.home-assistant.io/docs/integrations/siri-shortcuts/)). "Assist in
  app" needs iOS 18; "Perform action" needs iOS 17. The older SiriKit "Call Service" actions are deprecated. **[official]**
* The pipeline is chosen **inside the shortcut**, so one shortcut can point to the "UniHome AI" pipeline and
  another to the plain pipeline; on iOS the shortcut language follows Siri's language
  ([HA: Assist on Apple](https://www.home-assistant.io/voice_control/apple/)). **[official]**
* Siri's phrase is the shortcut's name: "Hey Siri, 管家" then it asks for input or dictates. There is no "Hey
  Siri, 管家 开灯" one-shot with free text; Siri sends text to a shortcut only through "Ask for Input" or
  dictation. **[inference]**
* **HomePod caveat [community]**: Apple says Siri runs shortcuts on iPhone, iPad, Watch and HomePod
  ([Apple: run shortcuts](https://support.apple.com/en-gb/HT209055)), but users report that on a HomePod the
  shortcut runs on the paired phone and the audio still plays on the phone
  ([HA thread](https://community.home-assistant.io/t/talk-to-your-ha-voice-assistant-via-siri/905997)), and an
  Apple developer forum thread from April 2026 reports HomePod mini no longer running custom shortcuts at all
  ([thread](https://developer.apple.com/forums/thread/822549)). Treat "HomePod runs the Assist shortcut" as
  **unproven**; the user must test it once on their own three minis before docs promise it.
  One workaround reported: the shortcut calls an HA webhook, and the HA automation plays the answer on the
  chosen HomePod; this needs one shortcut per HomePod.
* Free-form text from Siri to HA also works with the conversation REST endpoint and a long-lived token (the
  community shortcut does this), but the Companion action avoids storing a token in the shortcut. **[community]**
* A conversation answer that ends with a question mark (Greek and Chinese ones count) makes HA set
  `continue_conversation`, so a satellite keeps listening ([HA contributors: conversation entity](https://contributors.home-assistant.io/core/entities/conversation/)).
  UniHome AI's "please confirm in the panel" answers can use that. **[official]**
* "Prefer handling commands locally" is a pipeline switch: HA's own intents run first and the LLM agent only gets
  what is left (community description; the contributors page says an agent with `ConversationEntityFeature.CONTROL`
  gets "some sentences" instead of the local handler). `UniHomeConversationAgent` does not declare `CONTROL`
  and overrides `async_process` while the current contributors page documents `_async_handle_message` with a chat
  log. voice2 should check both against the live HA 2026.10.4 behaviour before building the pipeline button. **[official]/[inference]**
* HA exposes entities to Assist only if exposed; new lights, switches, fans, covers, climate and sensors are
  exposed by default, locks, alarm panels and scripts never
  ([HA: expose entities](https://www.home-assistant.io/voice_control/voice_remote_expose_devices/)). For Siri
  path B this means the Assist exposure list is a **second list** next to the Apple export list; the panel
  should show both in one table. **[official]**

## 4. HomePod as a speaker for UniHome AI answers and alerts

### 4.1 apple_tv integration

* HA's [Apple TV integration](https://www.home-assistant.io/integrations/apple_tv/) creates a media player (and
  remote) for each Apple TV or HomePod it finds (local push, AirPlay RAOP plus companion/MRP protocols). Pairing needs
  AirPlay access set to "Everyone" or "Anyone on the same network"; "Only people in this home" blocks it. **[official]**
* The Apple TV is "picky" about media formats; MP4 is the safe one. **[official]**
* **Known failure**: `play_media`/`tts.speak` to a HomePod through pyatv fails when the audio is not ready in about
  10 s. Reports: [core #110952](https://github.com/home-assistant/core/issues/110952) (TTS over 10 s times out),
  [the HomePod Gen 1 write-up](https://community.home-assistant.io/t/working-solution-homepod-gen-1-tts-via-pyatv-fix-for-the-10-second-timeout-ha-green-piper-june-2026/1015165)
  (pyatv has a 10 s download timeout in `audio_source.py`; a stereo pair makes it worse; keep each `tts.speak`
  to about 12 words), and
  [an August 2026 workaround](https://community.home-assistant.io/t/workaround-reliable-tts-long-tts-playback-to-apple-homepods-using-pre-generation-local-media/1021832)
  on HA 2026.8.2: a long Google AI TTS fails the first time, the same text works about 10 s later (cache hit).
  Another report, [core #169164](https://github.com/home-assistant/core/issues/169164), is a `miniaudio.DecodeError`
  after 2026.4.4; a reply says a fix was merged for the next release (closed 2026-06-20). The August report
  shows long TTS still failing on 2026.8, so **do not assume the live HA 2026.10.4 is fixed**. **[community]**
* Workarounds that appear in these reports **[community]**: (1) generate the audio completely first, then play
  it, so the HomePod never waits on the TTS engine; (2) play a finished local file (`media-source://media_source/local/...`)
  instead of the temporary `tts_proxy` URL (a direct `tts_proxy` URL gave "Streaming the requested media is
  not supported"); (3) short sentences with 4-5 s `delay`s; (4) when an Apple TV drives the HomePod, target the
  Apple TV entity. The user has no Apple TV listed, so (4) does not apply.
* Firewall note from the community: with the Mac and HomePods on one VLAN nothing is needed; across VLANs
  AirPlay needs TCP 7000, UDP 6002 and the UDP high range
  ([thread](https://community.home-assistant.io/t/homepod-mini-as-tts-devices/358465?page=3)). **[community]**

### 4.2 Music Assistant (MA) AirPlay provider

* MA implements AirPlay 1 (RAOP) and AirPlay 2 itself, discovers HomePods automatically, and keeps them in sync.
  HomePods and Apple TVs must be paired in MA (Setup button, PIN). 24-bit is off for HomePods because it can
  crackle over Wi-Fi ([MA: AirPlay](https://www.music-assistant.io/player-support/airplay/)). **[official]**
* Announcements: `tts.speak` to the MA player or `music_assistant.play_announcement`. AirPlay players have
  **native announcements**: the announcement is mixed over the music with ducking, music keeps playing. If the
  player has no native support MA stops the music, plays, then restores
  ([MA: announcements](https://www.music-assistant.io/integration/announcements/)). MA's page also says
  announcements work well only when the player reports state and elapsed time correctly. **[official]**
* MA's known HomePod pitfall: in the Home app, the speaker's access must not be "Only people in this home"; use
  "Everyone on the same network". The first AirPlay 2 connection takes longer. **[official]**
* The 10 s pyatv limit comes from the `apple_tv` path (pyatv). MA uses its own AirPlay code, so the same limit
  should not apply; one forum post says MA "adds its own buffering layer on top of pyatv's timeout" but MA's docs
  describe its own protocol stack, so that claim looks wrong. Verify before relying on it. **[inference]**

### 4.3 Recommended order for UniHome spoken answers

For a HomePod target (voice2 lane, with these as the design inputs) **[inference]**:

1. **Music Assistant announcement** if the HomePod exists as an MA player (native ducking, no pyatv).
2. **`apple_tv` with a warm TTS cache**: generate the speech first (`tts` stream creation, wait for completion),
   then call `play_media` with the `media-source://tts/...` of the cached item, so the HomePod fetch is instant.
   Split text into sentences of about 12 words (about 25 Chinese characters), with a short gap.
3. **Another speaker** in the user's list (Nest/cast through `cast`, XiaoAI `intelligent_speaker` play-text).
4. **Panel toast / notification** if everything failed, with the reason.

The test button must report which step was used, how long TTS generation took, and the HomePod's state before and
after (`playing`/`idle`/`off`). Note: `apple_tv` HomePods stay in "off" until awakened; a community fix reads the
`0x100000` flag for "playing" ([thread](https://community.home-assistant.io/t/appletv-integration-homepods-stay-in-off-state/749517/4)),
so do not use "state == playing" as the only success check.

UniHome AI answers take about 6 s (local perplexity2api), so "AI answer then TTS then HomePod" can exceed 10 s in
the apple_tv path. Generate speech while the answer streams in, or speak a short "好的" at once and the long
answer after. **[inference]**

## 5. What the UniHome panel shows today (screenshots)

From `docs/ui.md`, `docs/ui/mobile-dark.png` and `docs/ui/overview.png`:

* Mobile Devices page: header, search, three rows of chips (status: 全部/本地/云端/离线; room; type), then room
  sections with large cards (icon, name, type + path badge, switch or slider). On a 390x844 screen the first
  device card starts at about 55 % of the height; the filters use the first half of the first screen.
* Each device shows its path badge (本地/云端) first in the second line; type name comes before it.
* No "favourites" row, no scenes row, no "needs attention" row on the first screen.
* Advanced > paths shows rooms, models and DIDs per device; nothing there says what the device looks like to
  Siri or Apple Home.
* AI page: command box, plan preview, audit, rules, per-device "允许 AI 控制" switches grouped by room. A device
  is allowed for AI separately from "exposed to Assist" and "exposed to Apple Home".

Apple Home's approach to compare: one screen with categories, favourites, scenes and rooms, tap to toggle, long
press for detail, and the state phrase in plain words ("On, 40 %", "Locked", "Open"). UniHome already has the
plain-word state and long-press dialog; the gap is the first-screen density and the three separate exposure
lists.

## 6. Gap table

Effort S = a day or less, M = a few days, L = a week or more. Impact is for this house (Chinese, Mi Home devices,
3 HomePod mini, HA 2026.10.4).

| # | UniHome today | Gap | What to build | Effort | Impact |
| --- | --- | --- | --- | --- | --- |
| 1 | Names come from the MIoT spec label and the Mi Home device name; repeated services get the siid appended ("开关 3"). | Names are not Siri-friendly and nothing tells the user. HomeKit caches names at first pairing. | **Voice name check** in the panel: per entity, show the name as Siri/Apple would see it; flag model-code names, trailing digits, duplicates in one room, names longer than 12 characters; one-click apply writes the entity-registry name and Assist aliases. Defaults for dual-key switches: use the Mi Home sub-name or "左键/右键". | M | High |
| 2 | Mi Home room becomes HA `suggested_area` only when the device has no area. | Apple Home room is never set by any bridge; the user redoes rooms by hand and may mismatch HA areas. | **Apple Home setup sheet**: table of device, room, short name, accessory type, Siri sample sentence, "pair as accessory" flag. Print or copy. Detect HA area vs Mi Home room drift. | S | Med |
| 3 | No notion of "which entities go to Apple Home". HomeKit Bridge exports by domain filter; the 150 limit is a hidden risk with 54 central-hub devices (several entities each). | Easy to hit 150, to export noise, and to get two tiles for one thing (HomeKit Bridge and HAMH). | **Exposure view**: one table per device with columns Assist, Apple (HomeKit), Matter (HAMH), AI-allowed; shows the count against 150 and warns on duplicates across bridges. Read-only first; "write to the HomeKit entry" only after a confirm step. | M-L | High |
| 4 | `binary_sensor` with unknown class is allowed through; `switch` for child-lock; vacuum, lock as separate platforms. | Occupancy sensors that are not occupancy; config switches in Apple Home; locks and vacuums need special pairing. | **Apple type audit**: compute how each entity maps (HomeKit table in section 2.1) and list surprises (occupancy default, vacuum as switch, lock needs accessory mode, speaker as switch series). Mark child-lock style switches as config category. | S | Med |
| 5 | Mi Home cloud scenes are `scene` entities with Mi Home names; wireless buttons are `event` and `device_trigger`. | Scene names may collide with room/device names; buttons may not be exported. | Scene name lint (unique, not equal to a room or device); show which buttons are exported as triggers so Apple automations (which run on the HomePod, even when HA is down) can use them. | S | Med |
| 6 | UniHome AI agent exists; `unihome.ai_command`. Agent overrides `async_process`, no `CONTROL` feature. | No one-click pipeline; no tested Siri setup; unclear fall-through with "prefer local"; no follow-up question flag. | voice2: pipeline button (prefer local on, UniHome AI agent, zh); answers that need a decision end with a question mark; docs for shortcut "管家" using "Assist prompt" with that pipeline; verify HA 2026.10 agent API. | M | High |
| 7 | AI/steward alerts have no speaker output. | HomePod TTS fails over ~10 s; no fallback; no test. | The fallback order in section 4.3 with a test button that shows each step's outcome and timing. | M | High |
| 8 | Panel first screen: three chip rows before the first card on mobile; path badge before type. | Apple Home puts favourites, scenes and rooms first, status in plain words. | One compact filter row (status as a sheet), a favourites strip and a scenes strip on top; room cards after. Path badge only on hover or when not local. (Coordinate with ui5/R11; not mine.) | M | Med |
| 9 | Write and state latency from the central hub is high. | Apple Home waits for HA state to show a change; slow state looks like a failed tap. | hub2's optimistic write and push-first work directly improves Apple Home feel. Add a "Siri/Home app responds" check to hub2's measurements: time from bridge command to HA state. **[inference]** | (hub2) | High |
| 10 | No check of the matter-hub fork or version. | Original project ended Jan 2026; HA 2026.4 name change broke some names. | Settings health row: "Matter bridge: add-on found / fork / version", with a link to the migration note. Read-only, no change. | S | Low |

## 7. Top 10 recommendations

Ranked by impact over effort for this house.

1. **Build the Voice name check (gap 1).** Names decide Siri success and cannot be fixed after pairing. Do it first,
   and before the user pairs more accessories. Fix the dual-key "开关 N" labels.
2. **Build the Apple Home setup sheet (gap 2).** Rooms and names must be set by hand in Apple Home; give a
   ready list so it takes minutes, not an evening.
3. **Add the exposure view (gap 3).** One table for Assist, HomeKit, Matter and AI-allowed, with the 150
   counter and duplicate warning. Start read-only.
4. **HomePod speech fallback chain with a test button (gap 7).** Order: Music Assistant announcement, warmed
   `apple_tv`, other speakers, panel notice. Chunk sentences and measure TTS time.
5. **One-click UniHome AI pipeline and a Siri shortcut recipe (gap 6).** The pipeline prefers local intents so
   "开灯" never touches the LLM. Docs say plainly: the shortcut name is the trigger, and a HomePod may run it on
   the phone or not at all (test on the 3 minis).
6. **Apple type audit (gap 4).** Catch occupancy defaults, vacuum-as-switch, lock accessory mode and config
   switches before they show up in the Home app.
7. **Make hub2's speed work count for Apple Home (gap 9).** Add the "bridge command to HA state" time to the
   perf numbers; Apple Home feels as slow as the slowest state write.
8. **Scenes and buttons: lint names, export buttons (gap 5).** Scenes by Siri ("set 回家") and wireless buttons as
   triggers for HomePod-hub automations are a cheap win; those automations keep working when HA is restarting.
9. **Tidy the mobile first screen like the Home tab (gap 8).** Fewer chips, favourites and scenes strips first.
   (Belongs to the UI lane.)
10. **Check the matter-hub fork and the export split (gap 10).** Prefer HomeKit Bridge for what it covers and use
    HAMH only for what it cannot (vacuum, non-Apple controllers). Never export one entity through both.

Not recommended: any plan that depends on Siri AI in China (not available), on HomePod running Assist shortcuts
as a promise (unproven), or on pyatv fixes without a test on the user's own HomePods.

## 8. Open questions for the user or the conductor

* Is the live matter-hub the archived original or the RiDDiX fork, and which version?
* Which HomePod minis are set to "Everyone on the same network" (needed for `apple_tv` and Music Assistant)?
* Is any HomePod a stereo pair? (Pairs fail more often with `apple_tv`; the user listed three single minis.)
* Does the user want the Apple export list written by UniHome into the HomeKit entry, or only shown? This
  edits another integration's options, so it needs the user's choice. Left open.
* HA 2026.10.4: is the pyatv audio-source fix from the June issue in this build? Only the user can test it on the
  real HomePods (not done here, no live access).

## 9. Sources

Apple
* [Control your home with Siri](https://support.apple.com/en-me/HT208280), [Organise accessories](https://support.apple.com/en-in/126180), [Add an accessory](https://support.apple.com/en-bn/104998), [Home hub](https://support.apple.com/en-us/HT207057), [Run shortcuts](https://support.apple.com/en-gb/HT209055), [HomePod personal requests](https://support.apple.com/en-au/guide/homepod/apd1841a8f81/homepod), [Home app](https://www.apple.com/home-app/)
* [WWDC26 newsroom](https://www.apple.com/newsroom/2026/06/apple-unveils-next-generation-of-apple-intelligence-siri-ai-and-more/), [HomeView](https://www.apple.com/newsroom/2026/10/meet-apple-homeview-a-new-way-to-enjoy-entertainment-and-manage-the-home/)
* [MacRumors: new Home architecture deadline](https://www.macrumors.com/2026/02/10/update-apple-home-app-by-tomorrow/), [technology.org: iOS 27 Home](https://www.technology.org/2026/09/09/ios-27-homekit-home-app-changes/), [matter-smarthome.de](https://matter-smarthome.de/en/products/apple-finally-switches-home-architecture-for-matter/)

Home Assistant
* [HomeKit Bridge](https://www.home-assistant.io/integrations/homekit/), [reset_accessory](https://www.home-assistant.io/actions/homekit.reset_accessory/), [Apple TV](https://www.home-assistant.io/integrations/apple_tv/), [Assist on Apple](https://www.home-assistant.io/voice_control/apple/), [Expose entities](https://www.home-assistant.io/voice_control/voice_remote_expose_devices/), [Best practices](https://www.home-assistant.io/voice_control/best_practices/), [Entity naming](https://www.home-assistant.io/docs/configuration/customizing-entities/), [Conversation entity](https://contributors.home-assistant.io/core/entities/conversation/), [Companion: App Intents](https://companion.home-assistant.io/docs/integrations/siri-shortcuts/)

Projects
* [HAMH original (ended)](https://github.com/t0bst4r/home-assistant-matter-hub), [HAMH fork](https://github.com/riddix/home-assistant-matter-hub), [HAMH FAQ](https://github.com/RiDDiX/home-assistant-matter-hub/blob/main/docs-site/docs/faq.md)
* [Music Assistant AirPlay](https://www.music-assistant.io/player-support/airplay/), [Music Assistant announcements](https://www.music-assistant.io/integration/announcements/)

Community (labelled as such above)
* [core #110952](https://github.com/home-assistant/core/issues/110952), [core #169164](https://github.com/home-assistant/core/issues/169164), [HomePod TTS 10 s write-up](https://community.home-assistant.io/t/working-solution-homepod-gen-1-tts-via-pyatv-fix-for-the-10-second-timeout-ha-green-piper-june-2026/1015165), [pre-generate workaround](https://community.home-assistant.io/t/workaround-reliable-tts-long-tts-playback-to-apple-homepods-using-pre-generation-local-media/1021832), [Siri to HA voice shortcut](https://community.home-assistant.io/t/talk-to-your-ha-voice-assistant-via-siri/905997), [HomePod shortcuts thread](https://developer.apple.com/forums/thread/822549), [HomeKit Helper naming tips](https://sites.google.com/view/homekit-helper/tips/device-names-siri-interactions)
