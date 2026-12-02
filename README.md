# UniHome

[中文](#中文) | [English](#english)

![UniHome 设备页 / devices page](docs/ui/devices.png)

---

## 中文

本地优先、低延迟的小米 / MIoT 智能家居集成,适用于 Home Assistant。一个集成、一个侧边栏页面、一次扫码完成设置。

### 安装(HACS)

1. HACS -> 右上角菜单 -> 自定义存储库,填 `https://github.com/elvin-li/unihome`,类型选 **集成 (Integration)**。
2. 在 HACS 里搜索 UniHome,下载,重启 Home Assistant。
3. 设置 -> 设备与服务 -> 添加集成 -> UniHome。

需要 Home Assistant 2024.7.0 或更新版本。手动安装:把发布页的 `unihome.zip` 解压到 `config/custom_components/unihome/`。

### 一次扫码

1. 在配置流里选择模式(云端 + 本地,或仅本地),完成添加。
2. 打开侧边栏的 UniHome,进入「云账号」页,选好服务器区域(默认 `cn`),页面会显示二维码。
3. 用米家 App 扫码。设备列表、房间(同步为 HA 区域)、miio token、蓝牙密钥、中枢证书都会自动取得,不需要手动输入任何 token。

![扫码登录 / QR login](docs/ui/cloud-qr.png)

扫码无法使用时,同一页有「在新窗口打开登录页」的备用入口。

### 哪些在本地运行

登录只在设置时需要联网。设备控制按下面的顺序选最快且健康的路径,失败时自动切换到下一条:

| 顺序 | 路径 | 是否本地 |
| --- | --- | --- |
| 1 | xiaomihub 直连(局域网 MQTT) | 本地 |
| 2 | 已 root 的网关 / 路由器中枢 | 本地 |
| 3 | 米家中枢网关本地 TLS 链路 | 本地 |
| 4 | miio 局域网(UDP,批量读取) | 本地 |
| 5 | 云端推送,然后云端请求 | 云端,作为最后的退路 |

每张设备卡片采用单行紧凑布局，直接展示亮度滑条、快捷图标按钮、当前链路和 p50 延迟，可以在详情里固定某一条路径。

![总览 / overview](docs/ui/overview.png)

### 无感切换助理与一键回滚

已通过 `xiaomi_home`、`xiaomi_miot`、`xiaomi_miio`、`xiaomi_ble`、`aqara_gateway` 或 `xiaomi_gateway3` 部署了大量实体的用户，可使用内置 **切换助理（Migrate 标签页）** 或离线 CLI `unihome migrate` 一键无感接管：

* **全量扫描匹配**：按 DID / BLE ID / MAC / MIoT 规格自动匹配设备与实体，区分同域精确移交、跨域提醒及 `automations.yaml` / `scripts.yaml` / `scenes.yaml` / Lovelace 看板引用影响，支持 Dry-Run 预演。
* **零破坏保留**：原样接管原有 `entity_id`，并完整迁移区域、标签、别名、自定义名称、图标及选项，自动化和看板无需逐条重写。
* **SHA-256 校验快照与一键无损回滚**：切换前自动保存注册表与配置条目快照；支持导出/导入/验证并一键回滚恢复原状。
* **双模式运行**：侧边栏面板一键操作、HA 服务（`unihome.migrate_takeover` / `unihome.migrate_restore`），或停用 HA 时直接离线运行 `unihome migrate scan|backup|apply|restore`。

![切换助理 / Migration assistant](docs/ui/migrate.png)

### 多路并行选优、硬件快速直连与多生态聚合

* **硬件中枢快速直连（<5ms）**：具备路由器 SSH 权限时，面板支持切换「局域网直连（内存转发，不写闪存）」与「SSH 隧道」绕过外部 mTLS（见「网关与中枢」页）。
* **并行选优与防重稳态**：针对只读/不可达等 MIoT 错误码（`-4003`、`-4004`、`-32601`、`-4001`、`-10006` 等）与动作错误响应自动故障切换；并发相同 `set_props` 写入自动去重合并；本地推送延迟优异时智能跳过冗余探测，显著降低 CPU 与 socket 开销。
* **多生态零开销中心 & 完整 HA 集成**：统一聚合 Thread/OTBR、Zigbee（ZHA / Z2M / deCONZ）、Aqara、Matter、HomeKit、BLE、ESPHome、大家电与国家电网 95598 用电统计；内置 15,185 款 MIoT 机型词典、安全脱敏诊断（`diagnostics`）与设备事件触发器（`device_trigger`）。

![硬件中枢快速直连 / Hub fast-link](docs/ui/hubs.png)

![多生态中心 / Ecosystems hub](docs/ui/ecosystems.png)

### 安全

* 对设备 root 不会自动进行。面板先展示完整计划,输入确认词后才执行。
* UniHome 不会在局域网里自称中枢,不会发起 mDNS 宣告。
* 日志里的 token 和密钥会被遮盖,蓝牙密钥在面板里不显示。

### 更多文档

* [架构](docs/ARCHITECTURE.md)、[面板](docs/ui.md)、[性能](docs/perf.md)
* [与 XiaoMi/ha_xiaomi_home 的对比](docs/VS_XIAOMI_HOME.md)、[功能对照](docs/PARITY.md)
* [更新日志](CHANGELOG.md)
* 问题反馈: <https://github.com/elvin-li/unihome/issues>

### 来源与许可

UniHome 融合三个项目的思路和我们自己的本地中枢工作:

| 来源 | UniHome 使用的部分 | 许可处理 |
| --- | --- | --- |
| [AlexxIT/XiaomiGateway3](https://github.com/AlexxIT/XiaomiGateway3) | root 网关接入,Zigbee/BLE/Mesh 解码 | MIT,部分代码在 `third_party/xg3/` |
| [al-one/hass-xiaomi-miot](https://github.com/al-one/hass-xiaomi-miot) | MIoT spec 到实体的映射,miio 局域网,云端 | Apache-2.0,部分代码在 `third_party/miot/` |
| [XiaoMi/ha_xiaomi_home](https://github.com/XiaoMi/ha_xiaomi_home) | 云端 OAuth、云端 MQTT、中枢本地链路的协议事实 | 净室实现,没有复制代码 |
| [elvin-li/xiaomihub](https://github.com/elvin-li/xiaomihub) | 本地备用中枢,BLE / Mesh 2.0 网关 | 自有 |

代码许可: 保留所有权利，仅限个人非商业使用，未经授权禁止复制、修改、再分发或商用（详见 [LICENSE](LICENSE)）；`third_party/` 下的第三方组件沿用其原开源协议。

### 上游同步

`scripts/upstream_sync.py` 对比每个上游与上次同步的提交(`third_party/UPSTREAMS.json`)。每日的 GitHub Action 在被关注的文件变化时开 issue。

---

## English

Local-first, low-latency Xiaomi / MIoT control for Home Assistant. One integration, one sidebar panel, one QR scan to set up.

### Install (HACS)

1. HACS -> top-right menu -> Custom repositories. Add `https://github.com/elvin-li/unihome` with type **Integration**.
2. Search for UniHome in HACS, download it, restart Home Assistant.
3. Settings -> Devices & services -> Add integration -> UniHome.

Requires Home Assistant 2024.7.0 or newer. Manual install: unzip `unihome.zip` from the release page into `config/custom_components/unihome/`.

### One QR scan

1. Pick the mode in the config flow (cloud plus local, or local only) and finish adding the integration.
2. Open UniHome in the sidebar and go to the Cloud account page. Choose the server region (default `cn`); the page shows a QR code.
3. Scan it with the Mi Home app. The device list, rooms (synced as HA areas), miio tokens, BLE keys and central hub certificates are fetched for you. You never type a token.

![QR login](docs/ui/cloud-qr.png)

If scanning does not work, the same page has an "open the login page in a new window" fallback.

### What runs locally

Only the login needs the internet, and only during setup. Device control picks the fastest healthy path and moves to the next one when a path fails:

| Order | Path | Local? |
| --- | --- | --- |
| 1 | xiaomihub direct link (LAN MQTT) | local |
| 2 | rooted gateway or router hub | local |
| 3 | central hub local TLS link | local |
| 4 | miio LAN (UDP, batched reads) | local |
| 5 | cloud push, then cloud request | cloud, last resort |

Each device card uses a compact single-row layout with inline brightness sliders, quick icon buttons, the active path and p50 latency. The details view can pin a device to one path.

![Overview](docs/ui/overview.png)

### Seamless Migration & Rollback Assistant

Already invested in `xiaomi_home`, `xiaomi_miot`, `xiaomi_miio`, `xiaomi_ble`, `aqara_gateway`, or `xiaomi_gateway3`? Use the built-in **Migrate tab** or offline CLI `unihome migrate` for seamless zero-hassle cutover:

* **Full Registry & Automation Scan**: Automatically matches devices and entities by DID / BLE ID / MAC / MIoT spec, flags cross-domain changes, and audits `automations.yaml`, `scripts.yaml`, `scenes.yaml`, and Lovelace dashboard references with Dry-Run previews.
* **Entity & Metadata Preservation**: Hands over original `entity_id`s alongside areas, labels, aliases, custom names, icons, and entity options so existing automations keep working untouched.
* **SHA-256 Verified Backups & One-Click Rollback**: Snapshots registries and config entries before every apply, with export/import verification and lossless restore.
* **Panel, HA Services & Offline CLI**: Run from the sidebar panel, HA services (`unihome.migrate_takeover` / `unihome.migrate_restore`), or standalone `unihome migrate scan|backup|apply|restore`.

![Migration assistant](docs/ui/migrate.png)

### Multi-Path Routing Optimization & Multi-Ecosystem Hub

* **Hardware Central Hub Fast-Link (<5ms)**: Toggle between RAM-only LAN Direct and SSH Tunneling to bypass external mTLS overhead without writing to router flash.
* **Parallel Path Selection & Stability**: Automatic transport failover on read-only/unreachable MIoT status codes (`-4003`, `-4004`, `-32601`, `-4001`, `-10006`, etc.) and action error responses, in-flight `set_props` write coalescing, push-path smart explore skipping, and per-device state cleanup on removal.
* **Zero-Overhead Multi-Ecosystem Hub & HA Parity**: Aggregates Thread/OTBR, Zigbee (ZHA / Z2M / deCONZ), Aqara, Matter, HomeKit, BLE, ESPHome, appliances, and SGCC 95598 energy stats alongside 15,185 bundled MIoT models, redacted HA diagnostics, and device automation triggers.

![Hub fast-link](docs/ui/hubs.png)

![Ecosystems hub](docs/ui/ecosystems.png)

Dark theme and phones are supported:

![Dark theme, English](docs/ui/devices-dark-en.png)

### Safety

* Rooting a device never runs automatically. The panel shows the full plan first and runs it only after you type the confirm word.
* UniHome never announces itself as a hub on your network and sends no mDNS advertisements.
* Tokens and keys are masked in logs, and BLE keys are never shown in the panel.

### More documentation

* [Architecture](docs/ARCHITECTURE.md), [panel](docs/ui.md), [performance](docs/perf.md)
* [Comparison with XiaoMi/ha_xiaomi_home](docs/VS_XIAOMI_HOME.md), [feature parity](docs/PARITY.md)
* [Changelog](CHANGELOG.md)
* Issues: <https://github.com/elvin-li/unihome/issues>

### Sources and licenses

UniHome merges the ideas of three projects with our own local hub work:

| Source | What UniHome uses | License handling |
| --- | --- | --- |
| [AlexxIT/XiaomiGateway3](https://github.com/AlexxIT/XiaomiGateway3) | rooted gateway access, Zigbee/BLE/Mesh decoding | MIT, vendored parts in `third_party/xg3/` |
| [al-one/hass-xiaomi-miot](https://github.com/al-one/hass-xiaomi-miot) | MIoT spec to entity mapping, miio LAN, cloud | Apache-2.0, vendored parts in `third_party/miot/` |
| [XiaoMi/ha_xiaomi_home](https://github.com/XiaoMi/ha_xiaomi_home) | protocol facts for OAuth cloud, cloud MQTT, central hub local link | clean-room: no code copied |
| [elvin-li/xiaomihub](https://github.com/elvin-li/xiaomihub) | local standby hub, BLE / Mesh 2.0 gateway | ours |

Code license: All Rights Reserved — Personal Non-Commercial Use Only. Unauthorized copying, modification, redistribution, or commercial use is prohibited (see [LICENSE](LICENSE)). Third-party files under `third_party/` remain under their respective licenses.

### Upstream sync

`scripts/upstream_sync.py` compares each upstream against the commit we last synced (`third_party/UPSTREAMS.json`). A daily GitHub Action opens an issue when watched files change.
