"""The modules split out of large files keep every old import path."""

from __future__ import annotations

import importlib

import pytest

# Every top-level name of unihome/cli/migrate_cmd.py before the R10 split.
MIGRATE_CMD_NAMES = """
BACKUP_SCHEMA_VERSION BACKUP_SUBDIR MigrationError MigrationIntegrityError
MigrationStalePlanError backup_dir_for build_backup_payload compute_backup_sha256
delete_backup_file export_backup_file import_backup_file list_backup_files
load_backup_file save_backup_file validate_backup_id verify_backup_payload
SUPPORTED_SOURCES TARGET_DOMAIN _MAC_STRIP_RE _NON_ALNUM_RE _XH_PROP_RE _XH_ACT_RE
_XH_EVT_RE _XH_SVC_RE _MIOT_SIID_PROP_PIID_RE _MIOT_SIID_PIID_RE _MIOT_SIID_SVC_RE
_MIOT_ATTR_RE _BLE_MAC_PREFIX_RE _GENERIC_PREFIX_ATTR_RE _UH_KEY_PROP_RE _UH_KEY_SVC_RE
_ENTITY_ID_RE _HEX32_RE _YAML_INCLUDE_RE _MAX_SCAN_FILE_BYTES _ATTR_CANON DeviceSnapshot
EntitySnapshot ConfigEntrySnapshot normalize_mac _normalize_text _canon_attr
_add_did_token _extract_dids_from_token extract_device_keys match_devices
parse_source_unique_id parse_unihome_unique_id _score_entity_pair
_match_entities_for_devices _read_text_checked _infer_scan_kind _collect_scan_files
evaluate_references_for_options _record_regex_counts scan_references_report
scan_references _read_storage_doc _read_storage_optional _load_offline_snapshots
assemble_migration_plan _collect_affected_snapshots next_parked_entity_id
_plan_from_snapshots _write_offline_registries offline_scan offline_create_backup
_find_offline_entity_row _get_offline_occupant validate_plan_sources
validate_match_record classify_match_action build_dry_run_result
build_snapshot_identities assert_plan_entries_current classify_matches locate_match
build_apply_result restore_order occupied_conflict build_restore_result
offline_apply_migration offline_restore_backup register_parser _fmt_scan _fmt_backups
run_migrate
atomic_write_json format_table read_json_file
""".split()


@pytest.mark.parametrize("name", MIGRATE_CMD_NAMES)
def test_migrate_cmd_keeps_old_names(name):
    mod = importlib.import_module("unihome.cli.migrate_cmd")
    assert hasattr(mod, name), name


def test_migrate_cmd_reexports_are_the_same_objects():
    from unihome.cli import (
        migrate_cmd,
        migrate_match,
        migrate_model,
        migrate_offline,
        migrate_plan,
        migrate_refs,
    )

    for sub in (migrate_model, migrate_match, migrate_refs, migrate_plan, migrate_offline):
        for name, value in vars(sub).items():
            if name.startswith("__") or getattr(value, "__module__", sub.__name__) != sub.__name__:
                continue
            if callable(value) or isinstance(value, type):
                assert getattr(migrate_cmd, name) is value, (sub.__name__, name)
