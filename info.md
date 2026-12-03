# UniHome

本地优先、低延迟的小米 / MIoT 智能家居集成。一个集成、一个侧边栏页面、一次扫码完成设置。

Local-first, low-latency Xiaomi / MIoT control for Home Assistant. One integration, one sidebar panel, one QR scan to set up.

## 特点 / Highlights

* **本地优先 / Local first**: 命令走最快且健康的路径,失败时自动切换。 Each command takes the fastest healthy path and falls back by itself.
* **一次扫码 / One QR scan**: 用米家 App 扫码登录,设备和房间自动导入。 Scan with the Mi Home app; devices and rooms are imported.
* **一个面板 / One panel**: 房间 -> 设备卡片，点击打开米家风格四合一详情与功能设置弹窗，每张卡片实时显示所走本地/云端链路及单次线速延迟。 Rooms, compact device cards, and a 4-tab Mi Home–style device detail & settings modal showing local/cloud path badges and per-RPC latency.
* **无感切换 / Zero-hassle migration**: 兼容六大米家/Aqara 集成原样接管 `entity_id`，并支持 SHA-256 校验一键回滚。 Take over existing integrations while preserving `entity_id`s with SHA-256 verified rollback.
* **不会自动改设备 / Never touches devices on its own**: 刷机类操作先展示计划,输入确认词后才执行。 Root plans are shown first and run only after you type the confirm word.

安装后在「设置 -> 设备与服务 -> 添加集成」里搜索 UniHome。
After install, add it under Settings -> Devices & services -> Add integration -> UniHome.
