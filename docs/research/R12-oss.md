# R12 bench-oss: Home Assistant, openHAB, ioBroker, Node-RED, Matter bridges, 小爱 bridges

Lane `bench-oss`, round R12. Research only; branch `lane/r12-bench-oss` at `main` 433146e. No
code changes, no binaries, no firmware downloaded here, `the home LAN subnet` never touched.

## 1. Home Assistant 2026 (dashboards, tile cards, Assist, voice satellites)

Source: the official release notes for 2026.7 through 2026.12 ([2026.12](https://www.home-assistant.io/blog/2026/12/02/release-202612/), [2026.11](https://www.home-assistant.io/blog/2026/11/04/release-202611/), [2026.10](https://www.home-assistant.io/blog/2026/10/07/release-202610/), [2026.9](https://www.home-assistant.io/blog/2026/09/02/release-20269/), [2026.8](https://www.home-assistant.io/blog/2026/08/05/release-20268/), [2026.7](https://www.home-assistant.io/blog/2026/07/01/release-20267/)).

### Dashboards and tile cards
* **2026.7**: purpose-built triggers/conditions ("when the front door opens", "battery low") graduate
  from Labs and become the default automation editor; automations can target an area instead of one
  entity. Activity logbook and an "update all" button for integrations land too.
* **2026.8**: general approachability pass (fewer "advanced" labels, entity-ID choice exposed, a
  cleaner device-handling flow, more triggers/conditions).
* **2026.9**: Security dashboard gets an "active alerts" section (only shows when something needs
  attention) and pinned favourites; a shared Sources pane for History/Activity; new tile-card
  features (light effect picker, vacuum fan speed, humidity target reused from humidifiers onto
  climate entities); Modbus devices get their own panel; golden/blue-hour and polar-sun automation
  triggers; chart accessibility.
* **2026.10**: "Cloud" renamed to "Link" (same service); a redrawn map (crisp at every zoom,
  redesigned markers, per-dashboard zones); "the automation feature you never used" — the
  `Triggered by` condition now shows the actual triggers instead of hand-written IDs.
* **2026.11**: the HACS community-store experience is folded into core as the **Marketplace**
  (works on every install type, including plain Container, no manual unzip); dashboard sections can
  be copied/cut/pasted across views; **automatic sections** that populate themselves from a device
  or a set of entity types and stay in sync as devices are added/removed; new Date card and Alert
  badge; colour (hue/saturation) control directly on light tiles; the four-year **entity naming**
  overhaul ships — an entity's displayed name is now built from its device name plus the entity's
  own name everywhere (dashboards, logbook, voice, apps), old `friendly_name`-based automations/
  dashboards keep working but many cards show a longer default name until re-tuned; Matter 1.5
  **cameras** (live WebRTC video) and a Labs two-way-audio talk button (Matter cameras, Reolink);
  backups/media can now live on a local or USB drive.
* **2026.12**: a from-scratch **cover dialog** (drag a drawn shutter/garage-door/blind to its
  position, labelled Open/Stop/Close, favourite positions); **button triggers that work the same
  across brands** — `Button pressed` now fires for physical remotes/wall switches too, with a
  double/triple/quadruple-press count, plus new `Button held` / `Button hold ended` triggers and a
  "button is being held" condition (ZHA and Universal Devices ISY/IoX report the full set today;
  Lutron Caséta and OpenDisplay report presses only); a camera player with the same zoom/
  picture-in-picture controls on every platform; a redesigned Energy dashboard (derive energy
  sensors from a bare power sensor in one click, more battery/meter detail); new "what is HA doing"
  tooling — live startup progress, a per-integration Health panel, and a Database-size breakdown
  under Settings > System > Storage.

### Assist and voice satellites
* **Assist** is HA's own voice/text assistant: STT → an agent (built-in intents, a cloud or local
  LLM, or a custom conversation agent) → TTS, reachable from the web UI, the Companion app, or a
  voice satellite. Multiple assistants can run side by side with their own language and agent.
* **Voice satellites** (ESPHome-based, e.g. the Home Assistant Voice Preview Edition, or the
  **linux-voice-assistant** reference app) listen for a wake word on-device, then stream audio to
  HA for STT → intent/agent → TTS. 2026.12's headline voice feature is a **second-opinion wake-word
  check**: when a satellite's on-device (deliberately trigger-happy) wake-word model fires, the
  audio is re-checked by a bigger model running in a new **Voice Support** HAOS app on the user's
  own hardware; a false alarm goes nowhere, and a real one lets you skip the "beep" and say the
  command in the same breath, with better handling of quiet voices and children's speech
  (currently verifies "Okay Nabu", "Hey Jarvis", "Hey Mycroft"; Labs preview). Timers started by
  voice are now their own HA entity (one per satellite, with a live-countdown card), so an
  automation or dashboard can read/pause/cancel them, not just the satellite itself.
* **[OHF-Voice/linux-voice-assistant](https://github.com/OHF-Voice/linux-voice-assistant)** (the
  open voice-satellite runtime that speaks the ESPHome API to HA, so a Linux box can act as a
  satellite without ESPHome firmware) shipped **v2.0.0** (2026-12-01): per-device "duck the music"
  for announcements instead of pausing it (also for Sendspin players), ESPHome API encryption,
  32-bit ARM support, exposing the wake-word detection score/slot in events, pausing wake-word
  detection during an active pipeline, and a breaking change to how wake-word files are laid out
  (internal/downloaded/custom directories).
* HA's **AI assistant tools** (2026.11 → 2026.12) grew from read-only troubleshooting (last round)
  to a tool-calling agent that can — with an administrator's consent and only through an MCP server
  or the in-app conversation agent — add integrations for already-discovered devices, rename and
  re-room them, read/edit automations, scripts, scenes and the Energy dashboard, and read long-term
  statistics. Tool sets are split so "Device control" (everyday use) and the "Home Assistant" admin
  set (setup/config) can be handed to different assistants.

Net read for UniHome: HA itself is leaning hard into (a) brand-agnostic physical-control semantics
(press/hold triggers, tile features) that any integration's entities inherit "for free" the moment
they expose the right device class/trigger, (b) an AI/MCP tool surface that is a second, structured
way into the house besides the panel, and (c) a push-model voice satellite story UniHome does not
need to duplicate — it only needs entities and intents that behave well under Assist.

## 2. openHAB

Source: [openhab-distro releases](https://github.com/openhab/openhab-distro/releases) (current
milestone **5.3.0.M5**, Dec 2026) and the [miio binding](https://www.openhab.org/addons/bindings/miio/)
and legacy [mihome binding](https://v50.openhab.org/addons/bindings/mihome/) docs.

openHAB is a Java-based, protocol-agnostic home automation platform built around **Things** (a
physical/logical device) → **Channels** → **Items** (the automatable abstraction), a rule engine
(DSL, JRuby, Blockly, JS), and a large, independently-versioned binding ecosystem. Recent milestones
(5.x line) focus on: a refactored voice dialog architecture and dedicated Audio Source/Sink
registries, an added **microWakeWord** keyword-spotter add-on, letting the LLM prompt use only the
semantic-model Items the user picked (scoping an AI's view of the house), and routine security
hardening (an MCP add-on auth-bypass fix, an unauthenticated LAN XXE in the Sonos binding, and
others — all patched in the same milestone train).

**Xiaomi support is comparatively thin and poll-based.** The maintained **miio** binding talks the
same miIO LAN/cloud protocol UniHome's `miio_lan` and cloud transports use, with explicit Thing
types: `miio:cloud` (token broker), `miio:vacuum`, `miio:basic` (database-driven channels for most
MiJia devices), and `miio:gateway` / `miio:lumi` for a **first-generation** Xiaomi gateway acting as
a Zigbee bridge for its own sub-devices — the binding does not speak the Multimode Gateway 2 / Mesh
/ central-hub protocol family at all; the older, largely unmaintained **mihome** binding (last
targeted the ZigBee-WiFi gateway generation) is the other option. Both are request/response LAN
polling with no equivalent of UniHome's or ha_xiaomi_home's local TLS-MQTT push subscription; a
community `xiaomigatewayv3` binding exists for Gateway 3 (ZNDMWG03LM, the same rooted/openmiio
path XiaomiGateway3 uses) but is a side project, not core openHAB.

## 3. ioBroker

Source: [ioBroker.js-controller](https://github.com/ioBroker/ioBroker.js-controller) and
[ioBroker.admin](https://github.com/ioBroker/ioBroker.admin) READMEs, the
[mihome-vacuum](https://github.com/iobroker-community-adapters/ioBroker.mihome-vacuum) and
[mihome-cloud](https://github.com/TA2k/ioBroker.mihome-cloud) adapter READMEs, and the ioBroker
forum's Admin 8 / js-controller "Milla" (7.1.2) announcement threads.

ioBroker is a Node.js adapter host: `js-controller` owns the shared state database and process
supervision for every **adapter** (one Node process per integration, loosely like a HACS
integration but each gets its own process and its own release cadence); `admin` is the web UI.
The controller is mid-way through an **8.0.0-beta** cycle (daily betas as of Dec 2026); the stable
line just picked up **Admin 8** (needs Node.js 22+) and **js-controller "Milla" 7.1.2**.

Xiaomi coverage is split across many small, community-maintained adapters rather than one deep
integration: **mihome-vacuum** (local IP+token control plus optional cloud discovery/maps for
Xiaomi/Roborock vacuums), **mihome-cloud** (polls the Xiaomi cloud API on a user-set interval,
minutes not seconds), and an older **mihome** adapter for the Zigbee-Wifi gateway generation that
still needs the "developer mode" LAN-password extraction dance from the Mi Home app. None of them
documents a push/subscribe path to the central-hub generation UniHome targets; ioBroker's Xiaomi
story is "one adapter per device family, mostly polling, cloud fallback", the same shape as
hass-xiaomi-miot before its local-push work.

## 4. Node-RED

Source: [Node-RED 5.0 release notes](https://nodered.org/blog/2026/06/09/version-5-0-released)
and the [FlowFuse write-up](https://flowfuse.com/blog/2026/06/node-red-5-on-flowfuse/).

Node-RED is a flow-based visual programming tool (drag nodes, wire them, deploy) that is commonly
used as *glue* between HA (via `node-red-contrib-home-assistant-websocket`), MQTT brokers, and
anything with an HTTP/MQTT/Modbus node — not a home app in its own right. **5.0** (June 2026) is
described by its own team as the biggest editor change in the project's history: redesigned
sidebars and a new Explorer panel, a built-in dark theme, and security/TLS/auth and debugging
improvements; it recommends Node.js 24. For UniHome, Node-RED matters only as an *optional escape
hatch* for power users who want a flow instead of an automation YAML/UI — it is not a device-
control layer to benchmark against, and UniHome's own panel already covers that audience through
HA's own automation editor.

## 5. Matterbridge and home-assistant-matter-hub

* **[Matterbridge](https://github.com/Luligu/matterbridge)** is a standalone Matter *plugin
  manager*: it runs as its own process (Docker/systemctl/launchctl/Task Scheduler), creates one
  Matter bridge device, and loads plugins that each expose a non-Matter ecosystem (including
  ported Homebridge plugins) as Matter endpoints behind that bridge — pairable once into Apple
  Home, Google Home, Alexa, SmartThings, or HA. It needs IPv6 on the LAN and no VLANs/firewalls
  blocking controller↔bridge traffic, and is lightweight (runs in 512 MB RAM). It is a *generic*
  bridge, not Xiaomi-specific; a user could in principle write a Matterbridge plugin against
  UniHome's websocket/MQTT surface instead of using `home-assistant-matter-hub`, but there is no
  reason to when the latter already exists for exactly this job.
* **[home-assistant-matter-hub](https://github.com/RiDDiX/home-assistant-matter-hub)** (the
  actively maintained fork of the archived `t0bst4r` project; this is the exact add-on the house
  already runs) simulates Matter bridge devices for HA entities, so Alexa/Apple Home/Google Home/
  SmartThings/Aqara Home can pair with HA — and therefore with UniHome's own HA entities — without
  port forwarding. Recent (v2.x) changes worth tracking: humidity/pressure split into their own
  Matter devices instead of riding on a temperature sensor's endpoint (re-triggers room assignment
  once); the web UI/API now enforce an HTTP allow-list and optional login by default (relevant if
  UniHome's own panel or docs ever point at HAMH's UI); Host/Origin header checks against DNS
  rebinding. None of this needs UniHome-side code — it is entity-naming and exposure hygiene on the
  HA side (the R11/R12 entity-naming and area work already toward this).

## 6. xiaogpt / mi-gpt (小爱 → LLM bridges)

Source: [xiaogpt v3.24 release notes](https://github.com/yihong0618/xiaogpt/releases) and the
[mi-gpt](https://github.com/idootop/mi-gpt) project (last tagged release v4.2.0, Aug 2024, i.e. the
project is effectively dormant upstream — 2026 activity has moved to xiaogpt and its forks).

Both projects let a 小爱 (XiaoAI) speaker talk to an LLM instead of Xiaomi's own cloud assistant,
by polling the **Xiaomi cloud conversation record** API for the speaker's account (there is no
local/push hook into XiaoAI's own wake-word pipeline) and detecting a trigger phrase in what the
speaker heard, then calling an LLM and speaking the answer back onto the same speaker — usually by
briefly taking over the speaker's TTS or playing an MP3 to it. **xiaogpt 3.24** (Nov 2026) moved to
the official `MiService` library (3.0.1) with persisted tokens, replaced its own per-provider LLM
client code with a shared "Republic" LLM client, and added a volcengine-Ark/"doubao" provider;
`mi-gpt`'s README documents the same cloud-polling trigger-word approach, aimed more at a
turnkey Docker deployment. This is exactly the shape R12's `xiaoai1` lane is already asked to build
for UniHome AI (bounded-rate polling, per-speaker opt-in, default trigger "管家", fake cloud in
tests) — xiaogpt/mi-gpt confirm there is no better (lower-latency, push) hook available than cloud
polling for stock XiaoAI firmware; it is a "learn the method, write our own code" case, consistent
with the COMMON.md clean-room rule.

## 7. XiaomiGateway3 and hass-xiaomi-miot: latest releases and hub-polling vs push

* **[XiaomiGateway3](https://github.com/AlexxIT/XiaomiGateway3) v4.3.0** (2026-10-15, release notes
  on its [GitHub releases page](https://github.com/AlexxIT/XiaomiGateway3/releases)) added support
  for the Multimode Gateway 2 without a key and a stream of new Zigbee/BLE/Mesh device converters;
  its [README](https://github.com/AlexxIT/XiaomiGateway3) still lists only three rootable models —
  Xiaomi Multimode Gateway (`ZNDMWG03LM`/`ZNDMWG02LM`), Multimode Gateway 2 (`DMWG03LM`/
  `ZNDMWG04LM`), and Aqara Hub E1 (`ZHWG16LM`) — each with a firmware matrix of which versions work
  with "Token only" vs need the gateway's secret Key, and a documented Telnet-then-root path (the
  integration auto-opens Telnet, downloads `openmiio_agent`, and relaunches it after every gateway
  reboot). **This hub family is not the "central hub" (中枢网关) this house uses** — UniHome's
  PARITY.md and `docs/central-protocol.md` compare against `ha_xiaomi_home`'s central-hub protocol,
  not against XiaomiGateway3's rooted-ZNDMWG line; the two hub families use unrelated local
  protocols (rooted internal MQTT vs the central hub's TLS MIPS-over-MQTT, see
  `docs/central-protocol.md`).
* **[openmiio_agent](https://github.com/AlexxIT/openmiio_agent)** is the binary XiaomiGateway3
  pushes onto a rooted gateway: once running, it republishes the gateway's own MQTT topics (`miio/
  command`, `miio/report`, `gw/IEEE/*` for Zigbee) on the LAN, lets Lua scripts intercept/rewrite
  miIO requests and responses, and exposes a TCP pass-through so ZHA/zigbee2mqtt can take over the
  Zigbee radio. This is the architecture UniHome's own `gateway_root/` transport already
  parallels for the gateways it *can* root — it is unrelated to the central hub/VRF gateway
  question below.
* **[hass-xiaomi-miot](https://github.com/al-one/hass-xiaomi-miot) v1.1.6** (2026-11-13) is almost
  entirely cloud/account hardening and long-tail device fixes this cycle (CAPTCHA/verification-code
  session handling, cloud-vs-filtered-empty disambiguation, numeric range validation before writing,
  HA 2026.9/2026.11 compatibility cleanup) — no protocol-shape change. Architecturally it still
  matches UniHome's PARITY.md row: **miIO LAN UDP polling** for most devices, with local push only
  where a 823-model allowlist/local subscribe applies, and cloud HTTP as the fallback — i.e. it is
  the polling-first, cloud-second end of the spectrum UniHome's router (local-first, push-ranked)
  is built to beat.
* **ha_xiaomi_home v0.5.0** (2026-09-28, see PARITY.md and `docs/central-protocol.md`) is the only
  one of the three with a genuine local **push** path to the actual central hub this house runs
  (TLS MQTT v5, QoS 2, MIPS frames) — UniHome's `central_mips` transport already reverse-engineers
  and improves on that protocol (multi-region, dual-port, per-hub cert pinning, parallel per-device
  reads) per PARITY.md section 2.

**Polling vs push, side by side:**

| Project | Default to a Xiaomi hub | Push available? | Where it still polls |
| --- | --- | --- | --- |
| openHAB `miio` | LAN request/response | No (no central-hub or Mesh support) | Every property, every Thing |
| ioBroker mihome-cloud/-vacuum | Cloud HTTP | No | Cloud, on a user-set interval |
| hass-xiaomi-miot | LAN UDP (`miio_lan`) + cloud | Only an 823-model allowlist/local subscribe | Everything outside that allowlist |
| XiaomiGateway3 (rooted ZNDMWG) | Rooted gateway internal MQTT | Yes, once rooted | Nothing, once rooted |
| ha_xiaomi_home | Central hub TLS MQTT (CN region primarily) | Yes | Nothing reachable through the hub |
| UniHome `central_mips`/`gateway_root`/`miio_lan` | Router picks the fastest healthy path | Yes, layered across 6 transports | Only devices with no push path, adaptively (hub2, this round) |

## 8. Extra: below the TCP layer of the ZhongHong (中弘/中宏) VRF gateway — future path

**Retargeted by conductor correction, 2026-12-04.** The user's "中宏网管... 反编译固件... 未来 usb 直接
接到 macos 服务器上控制" was about **中宏/中弘 (ZhongHong), the VRF gateway that controls the central
air conditioning**, at `<gateway-lan-ip>` (web admin `admin`, no password) — **not** the Xiaomi
central hub (`central_mips`/`xiaomi.router.rd08`), which is a separate device `hub2` keeps
optimising this round. Everything below is retargeted accordingly, per `docs/lanes/R12.md`'s
correction note. **Research only in this report too: no binaries, no firmware download, the device
is never opened, and `the home LAN subnet` is never touched** — that includes not connecting to the
gateway's own TCP port 9999 from this lane. A separate lane, **`zhong1`
(`unihome-lanes/r12-zhong1`)**, is already building the normal, supported path: a clean-room TCP
driver against port 9999 as a UniHome `climate` platform, push-based (the gateway already pushes
status changes on that socket; `zhong1`'s job is to stop polling it and listen instead). This
section is only about what sits *underneath* that TCP layer, for later, not a replacement for it.

### What the gateway is, and what is and isn't publicly known
A ZhongHong VRF gateway is a small protocol-converter box: on one side it exposes a proprietary
**TCP service (port 9999, factory gateway address `1`)** that HA's `zhong_hong` integration and the
[`crhan/ZhongHongHVAC`](https://github.com/crhan/ZhongHongHVAC) / `zhong-hong-hvac` PyPI driver
speak — one client at a time, with the gateway pushing status and the driver doing a periodic
health-probe query; a bridge like
[`ZhonghongHassBridge`](https://github.com/sakamoto-poteko/ZhonghongHassBridge) instead drives the
gateway's own **web admin** (HTTP, default `admin`/no password) to pull/push state. On the other
side, per the [HA integration docs](https://www.home-assistant.io/integrations/zhong_hong), "the
gateway sits on the bus of a central or VRF air conditioning system" — i.e. an **RS-485 multi-drop
bus** running from the gateway to the indoor units (and typically the outdoor unit(s) and any wall
panels), the same bus topology every VRF vendor uses (compare the Modbus-RTU-over-RS-485 shape of
Hisense/TCL VRF gateways in the [hisense_vrf](https://github.com/buchuman/hisense_vrf/blob/main/SDD.md)
and [ha-tcl-vrf](https://github.com/LiGhTen1/ha-tcl-vrf) projects, which are architecturally the
same class of device). **No public teardown, SoC identification, or firmware dump of a ZhongHong
gateway specifically was found** in this round's research — unlike the Xiaomi hub family (which
has years of community rooting history), ZhongHong has none that surfaced. Everything from here on
is the generic shape of this device class, explicitly flagged as "not confirmed for this unit",
not a verified fact about the gateway this house has.

### How a shell / firmware read would generically be approached (not done here)
Devices in this class (an RS-485-to-Ethernet/VRF protocol converter with a small embedded web
server) are usually one of: (a) a small Linux SoC (budget ARM, e.g. the families used in generic
"RS485 Ethernet gateway" reference designs — see the
[OpenWrt RS485 gateway](https://smartbuy.alibaba.com/buyingguides/gateway-openwrt-rs485) and
[ArmSoM industrial gateway](https://www.armsom.org/post/industrial-linux-gateway-rs485-can)
write-ups for the shape of this hardware class) running a cut-down userland with the web admin as
a small HTTP daemon, or (b) a bare-metal MCU with no real OS, just a TCP/HTTP stack and the RS-485
framing in firmware. The generic, non-destructive-first methodology documented across comparable
Xiaomi/Aqara gateway hacking projects (the closest publicly documented analogue, e.g.
[zvldz/mgl03_fw](https://github.com/zvldz/mgl03_fw) and the
[serrj-sv UART recovery guide](https://github.com/serrj-sv/lumi.gateway.mgl03/blob/main/uart_recovery/README.md))
is: look for a UART header on the board (often unpopulated pads near the main SoC), probe for a
boot-log at common embedded baud rates (38400 or 115200, 8N1) while power-cycling to catch a
bootloader banner (identifies the SoC family and often the flash layout) **without transmitting
anything** until the device and its voltage levels (commonly 3.3 V; many of these boards are
5 V-intolerant) are confirmed; only after that would reading out the flash (either over a shell
once gained, or by pulling the flash chip for a programmer, which is destructive and the highest
brick risk) and running `binwalk` on the dump to carve the filesystem/kernel and identify the
toolchain be in scope. None of this was performed, attempted, or simulated against the real
gateway in this round.

### A USB-RS485 (or UART) path to the macOS server, vs today's TCP
* **Today**: UniHome (via `zhong1`) ↔ TCP ↔ `<gateway-lan-ip>:9999` ↔ (gateway's own master logic) ↔
  RS-485 ↔ indoor units. The gateway is the bus's one master; everything else is a client of its
  TCP layer, and only one TCP client at a time.
* **A USB-RS485 adapter on the Mac** (an FTDI FT232R / Silicon Labs CP210x / CH340-class USB
  adapter, ~$10, each needs its own macOS VCP driver — FTDI and CP210x ship signed macOS drivers,
  CH340 needs a third-party kext/dext) would expose a `/dev/tty.usbserial-*` device that `pyserial`
  can read/write, wired onto the **same physical bus** the gateway already drives. RS-485 is
  half-duplex and multi-drop: a second device can listen to every frame on the bus for free, but
  a second *transmitter* risks colliding with the gateway's own polling unless the two are
  carefully time-sliced — which nothing on the Mac side can guarantee without first fully
  reverse-engineering the gateway's own bus-arbitration behaviour. The only "could" version of this
  that doesn't require physically altering or removing the ZhongHong gateway is a **receive-only
  tap**: wire only the adapter's RS-485 receiver to the bus (A/B lines, no transmit), so it is a
  passive listener, never a second master. A sketch of what that would look like as a UniHome
  module (not yet written, and not part of `zhong1`'s TCP work):

  ```
  # sketch only — not implemented, not run against the real bus
  # would live under unihome/platforms/zhonghong/transports/ alongside zhong1's TCP driver
  class RS485PassiveTap:
      """Read-only tap on a USB-RS485 adapter on the Mac, listening to the same
      multi-drop bus the gateway's own master already drives. Never transmits.
      Purpose: capture raw bus frames to validate/extend zhong1's clean-room
      protocol decoder, independent of the gateway's one-TCP-client limit —
      not a control path."""
      def __init__(self, device: str, baud: int) -> None: ...
      async def frames(self) -> AsyncIterator[bytes]:
          """Yield raw bytes off the wire; caller applies zhong1's frame parser."""
  ```

  **Could**: passively confirm/extend `zhong1`'s TCP-derived protocol understanding against the raw
  bus, independent of the TCP layer's one-client limit and probe interval, if a physical tap point
  is ever added with the user present. **Could not**: safely become a *write* path or a second bus
  master without first disabling or very carefully arbitrating against the gateway's own mastership
  (risk of command collisions hitting real compressors/valves); replace the TCP driver as the
  supported integration; be attempted at all without opening the gateway enclosure or splicing the
  bus wiring, both explicitly out of scope this round.

### Legal / safety note
This is the user's own hardware and their own VRF system. Unlike a sealed consumer IoT gateway, a
VRF bus and its indoor/outdoor units carry real HVAC compressor and valve control — a bus-level
mistake (a stray master, a miswired tap) has a materially higher failure cost than a smart-plug
firmware mistake, on top of the usual warranty-void and brick risk of opening the enclosure or
probing the board. Nothing here was executed; it is a plan to read and evaluate, with the user, not
a procedure to run unattended.

### Staged plan
1. **This round**: research only (this section). No hardware touched.
2. **`zhong1` (already scheduled)**: clean-room TCP driver and push-based `climate` platform
   against port 9999 — this alone should remove most of the "feels slow" complaint for the AC
   gateway, with zero hardware risk.
3. **After `zhong1` ships and is measured** (hub2-style before/after numbers): if the TCP push
   path is still visibly slower than it should be, propose — as a separate, explicit, user-approved
   round — a one-time, user-present, receive-only UART/RS-485 tap purely to capture real bus frames
   and validate a clean-room decoder. Never scheduled as background work.
4. Only with the user's own go-ahead would a `RS485PassiveTap`-shaped module graduate into code, and
   only as a secondary diagnostic source next to the TCP driver, never as its replacement.
5. **Non-goal at any stage**: making the Mac the bus's master in place of the ZhongHong gateway.
   That drops the vendor app's and any wall panel's control of the system and depends on an
   unconfirmed bus protocol — not recommended regardless of future USB-RS485 availability.

## 9. UniHome today / gap / what to build / effort / impact

| Area | UniHome today | Gap vs the OSS field | What to build | Effort | Impact |
| --- | --- | --- | --- | --- | --- |
| Button/remote semantics | `device_trigger.py` fires MIoT/Zigbee/BLE/Mesh actions | HA 2026.12 standardises press-count and hold-duration triggers across brands; UniHome's triggers aren't yet mapped to that shape | Emit HA's new standard button-trigger event shape (press count, hold start/interval/end) from existing action events | S | M — any UniHome remote gets double/triple-press and "hold to dim" automations for free |
| Dashboard auto-sections | Hand-built device cards in the UniHome panel | HA 2026.11 "automatic sections" build a per-device dashboard section that stays in sync | Nothing required in UniHome itself — entities just need good device/area metadata; verify automatic sections render well for UniHome devices | S | M — less upkeep for users with many devices |
| AI/MCP tool surface | `unihome.ai_command` service, AI page, local perplexity2api | HA's own AI tool sets (2026.11/12) can add integrations, re-room devices, read automations/energy through MCP | Decide whether UniHome AI should register extra MCP tools (its own panel actions) alongside HA's, or just rely on HA's; document the boundary | M | M — avoids two AI agents stepping on each other |
| Local push coverage | Router ranks 6 transports, local-first invariant (ahead of all 3 Xiaomi competitors) | None of openHAB/ioBroker/hass-xiaomi-miot push past a small allowlist; XiaomiGateway3/ha_xiaomi_home push only their own hub family | Already ahead — this round's `hub2` work (adaptive polling, write feedback, parallel reads) should keep the lead quantified in `docs/perf.md` | — (hub2, in progress) | H |
| Entity naming | Device + entity names set per-platform file | HA 2026.11 entity-naming overhaul changes what a *good* default name looks like everywhere (dashboards, voice, logbook) | Audit UniHome's default entity names against the new "device name + entity name" composition rule, so UniHome devices read well under 2026.11+ HA | S | M — directly affects how clean Siri/XiaoAI/voice sound |
| VRF/AC gateway integration | None (R12 adds it via `zhong1`) | ZhongHong, Hisense, TCL VRF gateways all expose similar RS-485-behind-TCP shapes; `zhong_hong` (HA) is poll-ish, push-capable but single-client | `zhong1`'s push-based clean-room driver (in progress); document the single-TCP-client constraint so it isn't fought later | M (in progress) | M — the user's actual "central AC feels slow" complaint |
| Voice satellite / wake-word | None — UniHome rides HA's own Assist pipeline | 2026.12's second-opinion wake word and voice timer entities are HA/ESPHome features, not integration features | Nothing specific to build; make sure UniHome's own alert/TTS playback (R12 `voice2`) doesn't fight the new timer entities or Voice Support app | S | S |
| Xiaomi hub firmware/USB path | None; TLS-MQTT central_mips transport only | XiaomiGateway3 has a years-deep rooting/telnet/UART community; UniHome deliberately stays non-invasive | No action this round (not requested after the correction) — keep as a documented non-goal unless the user asks again | — | — |

## 10. Top 10 recommendations

1. Map UniHome's existing `device_trigger.py` action events onto HA 2026.12's standard
   press-count/hold triggers so ZHA-class automations (double-press, hold-to-dim) work on UniHome
   remotes without new user setup.
2. Audit default entity names (and the `main entity of device` flag) against HA 2026.11's naming
   rule, since it is now what shows up in dashboards, voice, and the logbook everywhere.
3. Verify HA's new automatic dashboard sections render sensibly for UniHome's device/area
   metadata; fix only what's missing (room/device-class gaps), not a new panel feature.
4. Finish `hub2`'s adaptive-polling/push-first work and publish the before/after numbers in
   `docs/perf.md` — this is UniHome's clearest, already-ahead differentiator versus every OSS
   project surveyed here.
5. Ship `zhong1`'s clean-room, push-based ZhongHong driver before considering any bus-level
   (UART/RS-485) work on the AC gateway; it is lower-risk and likely sufficient.
6. Document the ZhongHong gateway's single-TCP-client limit prominently in `zhong1`'s settings UI
   so a user doesn't also open the vendor app/web admin and fight UniHome for the socket.
7. Decide and document the boundary between UniHome AI's own tools and HA's growing native
   MCP/AI tool set, so the two don't offer duplicate or conflicting "add this device" actions.
8. Keep the Xiaomi-hub firmware/USB-UART idea as a documented non-goal (not the AC gateway) unless
   the user revives it — XiaomiGateway3's own rooting path already covers that hub family if ever
   needed.
9. If `voice2`'s spoken-alert work lands, test it against HA 2026.12's new per-satellite timer
   entities and the Voice Support app so alerts don't talk over or get cut off by wake-word
   re-verification.
10. Re-check `home-assistant-matter-hub`'s humidity/pressure device-split and HTTP allow-list
    changes (v2.x) against anything in UniHome's docs or scripts that still assumes the old HAMH
    behaviour or an open HAMH UI.

