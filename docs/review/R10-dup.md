# R10 duplicate-code report (lane `dedup2`)

Made with `scripts/dupscan.py` (stdlib only, no new dependency). Run it again with:

```
.venv/bin/python scripts/dupscan.py                 # this tree, markdown
.venv/bin/python scripts/dupscan.py --rev 35ac997   # a past commit, read from git objects
.venv/bin/python scripts/dupscan.py --json          # machine readable, with owners
```

It scans `unihome/`, `custom_components/`, `bench/`, `scripts/` and `tests/` (not `third_party/`)
with three detectors:

* **Function bodies**: every `def` whose body, after dropping the docstring and replacing local
  names, strings and numbers with placeholders, has the same AST as another one. Bodies under
  4 lines are ignored.
* **Token runs**: at least 80 normalized tokens (names, strings and numbers folded, comments and
  layout dropped) that repeat elsewhere; overlapping hits are merged into one group. Runs made
  only of literals (dict/list tables) are skipped here and reported by the third detector.
* **Copied tables**: module or class level dict/list/set/tuple literals with 5+ items that are
  identical in two places.

Owners follow the `Owns:` lines of docs/lanes/R10.md (`-` = no R10 lane owns the file;
`tests` = test code). Line counts are "duplicated lines": every copy except the largest.

## Before and after this lane

Whole repo (main `35ac997` against `lane/r10-dedup2`):

| detector | groups before | groups after | dup lines before | dup lines after |
| --- | ---: | ---: | ---: | ---: |
| function bodies | 30 | 30 | 346 | 346 |
| token runs | 83 | 78 | 1520 | 1381 |
| copied tables | 7 | 7 | 18 | 18 |

Groups touching dedup2's files: token runs 17 to 12 groups, 284 to 156 duplicated lines in those
files. The one function group left in dedup2's files is `system_health._runtime` (no owner) =
`ws_common._runtime`.

Duplicated lines by owner (token runs): tests 824, dedup2 284 to 156, perf5 151, stab1 127.
Function bodies: tests 278, stab1 35, perf5 18, dedup2 6.

## What dedup2 merged

| shared helper (where) | replaced |
| --- | --- |
| `assert_plan_entries_current`, `classify_matches`, `locate_match`, `build_apply_result` (unihome/cli/migrate_plan.py) | the stale-entry check, the match classification loop and both result dicts that `async_apply_migration` (HA) and `offline_apply_migration` (CLI) each had |
| `restore_order`, `occupied_conflict`, `build_restore_result` (migrate_plan.py) | the restore ordering, the third-party conflict record and the result dict of `async_restore_backup` and `offline_restore_backup` |
| `SnapshotBuckets` (unihome/cli/migrate_model.py) | the source / UniHome sorting of config entries, devices and entities in `_snapshot_hass_state` (HA) and `_load_offline_snapshots` (CLI) |
| one loop for the action and event rules in `_score_entity_pair` (migrate_match.py) | two copied 7-line blocks; checked equal to the old function on a 95 256-case input grid |
| `_rows_by`, `_name_map` (unihome/cli/migrate_offline.py) | five row indexes and three area/label/floor name maps |
| `_answer` (custom_components/unihome/ws_migration.py) | the try / send_error / `_fail` / send_result block of the 8 migration WebSocket commands |

Each helper has direct tests in tests/dedup2/. No behaviour changed: no message, error code,
log line or result key differs.

## Splits (old import paths kept)

| old module | lines before | now | lines after |
| --- | ---: | --- | ---: |
| unihome/cli/migrate_cmd.py | 2290 | migrate_cmd.py (CLI + re-exports) | 241 |
| | | migrate_model.py (constants, snapshots, `SnapshotBuckets`) | 266 |
| | | migrate_match.py (device / entity matching) | 533 |
| | | migrate_refs.py (YAML / dashboard reference scan) | 458 |
| | | migrate_plan.py (plan + apply/restore steps shared with HA) | 530 |
| | | migrate_offline.py (`.storage` scan / backup / apply / restore) | 513 |
| custom_components/unihome/websocket.py | 1545 | websocket.py (`COMMANDS`, register, re-exports) | 80 |
| | | ws_common.py (runtime lookup, `_fail`, secrets) | 113 |
| | | ws_panel.py (devices, status, logs, settings, pins, filters, display, customizes) | 378 |
| | | ws_cloud.py (cloud login) | 97 |
| | | ws_gateway.py (rooted gateway, central hub SSH / host) | 355 |
| | | ws_ecosystems.py (ecosystems, ESPHome, SGCC, Haier) | 403 |
| | | ws_migration.py (migration assistant) | 215 |
| custom_components/unihome/ecosystems.py | 1228 | ecosystems.py (probes, async wrappers, re-exports) | 354 |
| | | eco_config.py (tables, normalise / validate settings) | 360 |
| | | eco_collect.py (HA registry to ecosystem summaries) | 376 |
| | | eco_payload.py (panel payload, ESPHome spec sync) | 209 |
| custom_components/unihome/migration.py | 815 | (not split; uses the shared helpers) | 723 |

Largest module now: 533 lines (was 2290).

Totals for these files: 5878 physical lines before, 6204 after. The growth is module
headers (docstring + imports for 14 new modules) and 129 lines of re-export blocks and
`__all__` in the three old modules. Code lines (no blank, comment, docstring, import or
`__all__` lines): 4952 before, 4912 after; migration.py alone 639 to 540.

How old paths are kept:

* Every old top-level name, including private ones and the names the old module imported
  (`save_backup_file`, `get_esphome_versions`, ...), is still an attribute of the old module;
  tests/dedup2/test_split_import_paths.py lists them from the pre-split files and checks the
  re-exports are the same objects.
* `ecosystems.py` keeps the functions that read `get_esphome_versions`, `_tcp_probe` and
  `_aqara_udp_whois`, because tests and callers monkeypatch those names on `ecosystems`.
* The WebSocket logger keeps its name (`custom_components.unihome.websocket`), so log filters
  and the HA log look the same.
* One test changed its patch target: tests/rev4/test_rev4_ssh_known_hosts.py patched
  `websocket._need_rt`; it now patches the module the handler lives in (`ws_gateway`).

## What is left (other lanes or unowned)

| owner | where | what |
| --- | --- | --- |
| stab1 | unihome/transports/gateway_root/root.py:361-400 | `_plan_multimode_gw1` / `_plan_multimode_gw2` identical after renaming (21 lines) |
| -, stab1 | unihome/account_providers.py:184-241 and unihome/transports/central_mips/certs.py:148-215 | `_pem_blocks` = `_pem_cert_blocks` plus a second 12-line run |
| -, stab1 | unihome/daemon/mqtt.py:45-57 and unihome/transports/cloud/mqtt_client.py:41-53 | MQTT constants / header helpers |
| stab1 | unihome/transports/cloud/legacy.py:81 and oauth.py:120 | `_load` |
| stab1 | miio_lan/transport.py:984-1062, gateway_root/mqtt_bridge.py:444-534, platforms/sgcc/statistics.py:114-152, platforms/sgcc/smcrypto.py:93-118, platforms/aqara/catalog.py:34-57 | repeated 10-15 line runs inside one file |
| stab1 | unihome/ble/objects.py:66 and gateway_root/converters/semantics.py:35 | `LOCK_ACTIONS` table copied |
| perf5, stab1 | unihome/router/router.py:89 and miio_lan/transport.py:1094 | `_AMBIGUOUS_ACTION_CODES` = `_ACTION_AMBIGUOUS_CODES` |
| perf5, stab1 | unihome/ble/mibeacon.py:95 and unihome/core/values.py:83 | `is_mac` = `_numeric_str` body |
| perf5 | climate.py:69-87 and humidifier.py:26-44; climate.py `hvac_for` = vacuum.py `activity_word` | platform entity code |
| perf5 | unihome/core/customizes/converters.py:152-169 vs 523-538 | `hvac_mode_from_text` = `vacuum_state_from_text` |
| perf5 | bench/transports.py (6 runs), bench/ha_load.py:81 = bench/scale.py:68 | bench setup code |
| -, stab1 | custom_components/unihome/const.py:99 `CLOUD_REGIONS` and unihome/transports/cloud/regions.py:10 `REGIONS` | same tuple twice |
| - | unihome/ai/catalog.py:68 and unihome/ai/plan.py:30 | lock word table copied |
| - | custom_components/unihome/system_health.py:16 | `_runtime` copy of `ws_common._runtime` |
| tests | about 73 groups, 1100 lines | wait helpers (`until` / `_until` in 5 files), `_check` in 3 conftests, self-signed cert makers, two identical cloud MQTT tests in tests/cloud/test_mqtt_transport_lean.py:310 and :380 |

Left in dedup2's own files on purpose:

* The WebSocket decorator + `_need_rt` preamble repeats in every handler (websocket_ai.py,
  ws_*.py). It is the HA idiom, and tests call the inner handlers through `__wrapped__`; a
  wrapping decorator would change that.
* The live and offline restore loops (migration.py:621 / migrate_offline.py:447) and the live
  and offline row-to-snapshot builders still look alike; they differ in every registry call
  (HA registry API against JSON rows), so a shared version would need an adapter per call.
* `async_scan_migration` passes the snapshot fields to `assemble_migration_plan` the same way
  `_plan_from_snapshots` does (13 lines); tests patch `migration.assemble_migration_plan`, so
  it stays.
* ws_panel `ws_spec_refresh` / `ws_customizes_set` and the ws_gateway / ws_ecosystems probe
  handlers: similar shape, different checks.

## Full groups after this lane (top 40 per detector)

Function groups: 30 (about 346 duplicated lines). Token-window groups: 78 (about 1381 duplicated lines). Copied literal tables: 7 (about 18 duplicated lines).

| owner | groups touching it |
| --- | ---: |
| tests | 75 |
| stab1 | 18 |
| dedup2 | 13 |
| perf5 | 12 |
| - | 8 |

### Identical function bodies (after renaming)

| # | copies | lines each | owners | sites |
| ---: | ---: | ---: | --- | --- |
| F1 | 2 | 59 | tests | tests/ha/test_migration.py:666-724 `test_migration_view_js_renders_and_handles_actions`<br>tests/ha/test_migration.py:1114-1203 `test_migration_view_js_stale_plan_hygiene_and_dynamic_categories` |
| F2 | 2 | 22 | tests | tests/ha/test_local_mode_isolation.py:33-54 `_make_self_signed_cert`<br>tests/xh_import/test_import_xh.py:34-52 `_make_self_signed_cert` |
| F3 | 2 | 21 | stab1 | unihome/transports/gateway_root/root.py:361-381 `_plan_multimode_gw1`<br>unihome/transports/gateway_root/root.py:383-400 `_plan_multimode_gw2` |
| F4 | 2 | 20 | tests | tests/cloud/test_mqtt_transport_lean.py:310-329 `test_cloud_mqtt_set_excluded_resilient_when_unsubscribe_fails`<br>tests/cloud/test_mqtt_transport_lean.py:380-399 `test_cloud_mqtt_set_excluded_resilient_when_unsubscribe_fails` |
| F5 | 5 | 5 | tests | tests/daemon/conftest.py:12-16 `until`<br>tests/daemon/test_mqtt.py:18-22 `until`<br>tests/gwroot/test_sec_reconnect.py:44-48 `_until`<br>tests/miio/test_parallel_chunks.py:16-21 `_until`<br>tests/xa/test_reread.py:14-19 `_until` |
| F6 | 3 | 9 | tests | tests/link/conftest.py:11-19 `_check`<br>tests/te2e/conftest.py:16-24 `_check`<br>tests/xhub/conftest.py:11-19 `_check` |
| F7 | 3 | 8 | tests | tests/ha/test_local_mode_isolation.py:144-151 `fake_sync`<br>tests/ha/test_local_mode_isolation.py:195-202 `fake_sync`<br>tests/ha/test_local_mode_isolation.py:239-246 `fake_sync` |
| F8 | 2 | 12 | tests | tests/central/test_ssh_bridge.py:170-181 `fake_probe`<br>tests/ha/test_central_ssh_and_opt.py:79-90 `fake_probe` |
| F9 | 3 | 6 | tests | tests/dedup/golden_cases.py:77-82 `reader`<br>tests/gwroot/test_sec_mqtt_caps.py:12-17 `_reader`<br>tests/tfuzz/test_mqtt_fuzz.py:101-106 `_reader` |
| F10 | 2 | 11 | tests | tests/cloud/test_mqtt_transport_lean.py:283-293 `handle`<br>tests/cloud/test_mqtt_transport_lean.py:340-350 `handle` |
| F11 | 2 | 11 | tests | tests/link/conftest.py:23-33 `_loopback_only`<br>tests/xhub/conftest.py:23-33 `_loopback_only` |
| F12 | 2 | 11 | -, stab1 | unihome/account_providers.py:228-238 `_pem_blocks`<br>unihome/transports/central_mips/certs.py:151-161 `_pem_cert_blocks` |
| F13 | 2 | 9 | tests | tests/ha/test_central_ssh_and_opt.py:18-26 `loaded`<br>tests/ha/test_entities.py:16-22 `loaded` |
| F14 | 2 | 7 | tests | tests/ai2/test_ai_page.py:21-27 `_leaves`<br>tests/tha3/test_i18n_parity.py:43-49 `_leaves` |
| F15 | 2 | 7 | tests | tests/dedup/test_net_mqtt.py:14-20 `until`<br>tests/dedup/test_net_mqtt_edges.py:16-22 `until` |
| F16 | 2 | 7 | tests | tests/link/conftest.py:37-43 `sockdir`<br>tests/te2e/conftest.py:47-53 `sockdir` |
| F17 | 2 | 7 | tests | tests/link/test_transport.py:26-32 `until`<br>tests/xhub/test_transport.py:33-39 `until` |
| F18 | 2 | 7 | tests | tests/link/test_transport.py:36-42 `__init__`<br>tests/xhub/test_transport.py:24-30 `__init__` |
| F19 | 2 | 7 | perf5 | unihome/core/customizes/converters.py:163-169 `hvac_mode_from_text`<br>unihome/core/customizes/converters.py:533-538 `vacuum_state_from_text` |
| F20 | 2 | 6 | perf5 | custom_components/unihome/climate.py:21-26 `hvac_for`<br>custom_components/unihome/vacuum.py:24-29 `activity_word` |
| F21 | 2 | 6 | -, dedup2 | custom_components/unihome/system_health.py:16-21 `_runtime`<br>custom_components/unihome/ws_common.py:21-26 `_runtime` |
| F22 | 2 | 6 | tests | tests/ai1/test_client.py:46-51 `test_extract_caps_size_and_tries`<br>tests/miio/test_protocol.py:65-69 `test_token_validation` |
| F23 | 2 | 6 | tests | tests/central/test_backoff_and_logs.py:108-113 `fake_connect_once`<br>tests/central/test_backoff_and_logs.py:133-138 `fake_connect_once` |
| F24 | 2 | 6 | tests | tests/xc/test_cert_renewal.py:36-41 `until`<br>tests/xc/test_lan_push.py:26-31 `until` |
| F25 | 2 | 6 | perf5, stab1 | unihome/ble/mibeacon.py:95-100 `is_mac`<br>unihome/core/values.py:83-88 `_numeric_str` |
| F26 | 2 | 6 | stab1 | unihome/transports/cloud/legacy.py:81-86 `_load`<br>unihome/transports/cloud/oauth.py:120-125 `_load` |
| F27 | 2 | 5 | tests | tests/daemon/conftest.py:20-24 `broker`<br>tests/daemon/test_mqtt.py:11-15 `broker` |
| F28 | 2 | 5 | tests | tests/gwroot/conftest.py:21-25 `__init__`<br>tests/platforms/conftest.py:110-114 `__init__` |
| F29 | 2 | 5 | tests | tests/ha/test_config_flow.py:15-19 `make_flow`<br>tests/ha/test_local_mode_isolation.py:100-104 `_make_flow` |
| F30 | 2 | 5 | tests | tests/links/test_measure.py:186-190 `flaky`<br>tests/links/test_mqtt_retry.py:63-67 `flaky` |

### Repeated token runs

| # | copies | lines | owners | sites |
| ---: | ---: | ---: | --- | --- |
| W1 | 2 | 94 | tests | tests/ha/test_migration.py:665-727<br>tests/ha/test_migration.py:1113-1206 |
| W2 | 4 | 29 | tests | tests/cloud/test_central_identity.py:41-45<br>tests/ha/test_audit_v016_security.py:49-60<br>tests/ha/test_local_mode_isolation.py:24-52<br>tests/xh_import/test_import_xh.py:25-51 |
| W3 | 4 | 33 | dedup2 | custom_components/unihome/websocket_ai.py:179-192<br>custom_components/unihome/ws_gateway.py:16-30<br>custom_components/unihome/ws_gateway.py:31-47<br>custom_components/unihome/ws_gateway.py:55-87 |
| W4 | 2 | 107 | tests | tests/ha/test_migration.py:120-226<br>tests/ha/test_migration.py:231-293 |
| W5 | 4 | 26 | perf5, tests | bench/ha_load.py:81-99<br>bench/scale.py:68-86<br>tests/perf3/test_runtime_option.py:73-87<br>tests/perf4/test_entity_sharing.py:12-37 |
| W6 | 6 | 26 | perf5 | bench/transports.py:86-111<br>bench/transports.py:153-166<br>bench/transports.py:167-180<br>bench/transports.py:218-229<br>bench/transports.py:287-293<br>bench/transports.py:370-377 |
| W7 | 3 | 33 | tests | tests/link/conftest.py:1-33<br>tests/te2e/conftest.py:16-35<br>tests/xhub/conftest.py:1-33 |
| W8 | 3 | 23 | tests | tests/core/make_fixtures.py:16-32<br>tests/entities/specs.py:15-37<br>tests/xa/specs.py:15-27 |
| W9 | 2 | 26 | tests | tests/cloud/test_mqtt_transport_lean.py:304-329<br>tests/cloud/test_mqtt_transport_lean.py:374-399 |
| W10 | 2 | 26 | tests | tests/ha/stubs/homeassistant/components/climate.py:19-44<br>tests/ha/stubs/homeassistant/components/water_heater.py:7-32 |
| W11 | 2 | 24 | tests | tests/router/conftest.py:1-24<br>tests/wire3/conftest.py:1-24 |
| W12 | 2 | 21 | tests | tests/central/test_backoff_and_logs.py:81-97<br>tests/gwroot/test_reconnect_log_quiet.py:50-70 |
| W13 | 2 | 21 | tests | tests/central/test_backoff_and_logs.py:103-123<br>tests/central/test_backoff_and_logs.py:128-148 |
| W14 | 2 | 22 | tests | tests/ha/test_local_mode_isolation.py:186-207<br>tests/ha/test_local_mode_isolation.py:232-252 |
| W15 | 2 | 19 | perf5 | custom_components/unihome/climate.py:69-87<br>custom_components/unihome/humidifier.py:26-44 |
| W16 | 2 | 19 | tests | tests/dedup/test_net_mqtt.py:2-20<br>tests/dedup/test_net_mqtt_edges.py:4-22 |
| W17 | 2 | 19 | tests | tests/ha/test_local_mode_isolation.py:63-81<br>tests/xh_import/test_import_xh.py:56-74 |
| W18 | 2 | 22 | stab1 | unihome/transports/gateway_root/root.py:358-379<br>unihome/transports/gateway_root/root.py:381-399 |
| W19 | 2 | 18 | tests | tests/ha/test_smart_poll_guard.py:55-72<br>tests/ha/test_smart_poll_guard.py:87-104 |
| W20 | 2 | 18 | dedup2 | custom_components/unihome/migration.py:621-638<br>unihome/cli/migrate_offline.py:449-465 |
| W21 | 3 | 9 | tests | tests/dedup/golden_cases.py:125-133<br>tests/dedup/golden_cases.py:167-174<br>tests/dedup/golden_cases.py:215-223 |
| W22 | 2 | 17 | -, stab1 | unihome/account_providers.py:225-241<br>unihome/transports/central_mips/certs.py:148-164 |
| W23 | 2 | 16 | dedup2 | custom_components/unihome/ws_panel.py:197-212<br>custom_components/unihome/ws_panel.py:350-365 |
| W24 | 3 | 12 | tests | tests/ble/test_mesh.py:73-80<br>tests/ble/test_mesh.py:134-145<br>tests/ble/test_mesh.py:148-151 |
| W25 | 2 | 16 | tests | tests/ha/test_strings.py:14-29<br>tests/tha3/test_i18n_parity.py:25-40 |
| W26 | 2 | 15 | tests | tests/cloud/test_mqtt_transport_lean.py:283-297<br>tests/cloud/test_mqtt_transport_lean.py:340-354 |
| W27 | 3 | 11 | tests | tests/platforms/test_audit_v016_cameras.py:47-53<br>tests/platforms/test_multi_ecosystems.py:51-54<br>tests/platforms/test_multi_ecosystems.py:56-66 |
| W28 | 2 | 15 | tests | tests/platforms/test_audit_v016_cameras.py:72-78<br>tests/platforms/test_multi_ecosystems.py:68-82 |
| W29 | 2 | 15 | stab1 | unihome/net/mqtt.py:759-764<br>unihome/transports/cloud/mqtt_client.py:71-85 |
| W30 | 2 | 15 | stab1 | unihome/transports/miio_lan/transport.py:984-997<br>unihome/transports/miio_lan/transport.py:1048-1062 |
| W31 | 2 | 14 | dedup2 | custom_components/unihome/ws_ecosystems.py:311-324<br>custom_components/unihome/ws_gateway.py:165-178 |
| W32 | 2 | 14 | tests | tests/links/test_measure.py:181-194<br>tests/links/test_mqtt_retry.py:58-71 |
| W33 | 2 | 14 | tests | tests/miio/test_transport.py:429-442<br>tests/miio/test_transport.py:496-509 |
| W34 | 3 | 7 | tests | tests/platforms/test_sgcc.py:78-82<br>tests/platforms/test_sgcc.py:117-123<br>tests/platforms/test_sgcc.py:131-137 |
| W35 | 2 | 14 | stab1 | unihome/platforms/sgcc/statistics.py:114-126<br>unihome/platforms/sgcc/statistics.py:139-152 |
| W36 | 2 | 13 | tests | tests/gwroot/conftest.py:21-33<br>tests/platforms/conftest.py:110-122 |
| W37 | 2 | 13 | tests | tests/gwroot/test_reconnect_log_quiet.py:83-95<br>tests/gwroot/test_reconnect_log_quiet.py:100-112 |
| W38 | 2 | 13 | tests | tests/platforms/test_esphome_ecosystems.py:300-312<br>tests/platforms/test_multi_ecosystems.py:231-243 |
| W39 | 2 | 13 | -, stab1 | unihome/daemon/mqtt.py:45-57<br>unihome/transports/cloud/mqtt_client.py:41-53 |
| W40 | 2 | 12 | tests | tests/cloud/test_legacy.py:81-92<br>tests/cloud/test_oauth_http.py:230-241 |
| | | | | ... 38 smaller groups |

### Copied literal tables

| # | copies | lines each | owners | sites |
| ---: | ---: | ---: | --- | --- |
| T1 | 2 | 8 | tests | tests/central/test_ssh_bridge.py:30-37 `FAST`<br>tests/central/test_transport.py:21-22 `FAST` |
| T2 | 2 | 5 | stab1 | unihome/ble/objects.py:66-70 `LOCK_ACTIONS`<br>unihome/transports/gateway_root/converters/semantics.py:35-37 `LOCK_ACTIONS` |
| T3 | 2 | 1 | -, stab1 | custom_components/unihome/const.py:99-99 `CLOUD_REGIONS`<br>unihome/transports/cloud/regions.py:10-10 `REGIONS` |
| T4 | 2 | 1 | tests | tests/tha2/test_fan.py:14-14 `(ON, SPEED, LEVEL, MODE, SWING)`<br>tests/tha2/test_light.py:20-20 `(ON, BRI, CT, COLOR, MODE)` |
| T5 | 2 | 1 | - | unihome/ai/catalog.py:68-68 `_LOCK_OPEN_WORDS`<br>unihome/ai/plan.py:30-30 `_UNLOCKING` |
| T6 | 2 | 1 | perf5, stab1 | unihome/router/router.py:89-89 `_AMBIGUOUS_ACTION_CODES`<br>unihome/transports/miio_lan/transport.py:1094-1094 `_ACTION_AMBIGUOUS_CODES` |
| T7 | 2 | 1 | stab1 | unihome/transports/cloud/mqtt_client.py:34-34 `(CONNECT, CONNACK, PUBLISH, PUBACK, PUBREC, PUBREL, PUBCOMP)`<br>unihome/transports/xiaomihub/link/codec.py:41-41 `(E_PROTOCOL, E_AUTH, E_VERSION, E_UNKNOWN_TYPE, E_BAD_REQUEST, E_BUSY, E_INTERNAL)` |

