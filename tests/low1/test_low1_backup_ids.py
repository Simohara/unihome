"""R9 L5: remote callers can only name a backup by id, never by file path."""
from __future__ import annotations

from pathlib import Path
from types import SimpleNamespace

import pytest

from custom_components.unihome import migration
from unihome.cli.migrate_backup import (
    MigrationIntegrityError,
    build_backup_payload,
    export_backup_file,
    load_backup_file,
    save_backup_file,
)


class _Snap:
    def to_dict(self) -> dict:
        return {"id": "x"}


def _saved(config_dir: Path, tmp_path: Path) -> tuple[dict, Path]:
    payload = build_backup_payload(
        sources=["xiaomi_home"], entity_snapshots=[_Snap()], device_snapshots=[], entry_snapshots=[], plan={}
    )
    save_backup_file(config_dir, payload)
    # a second, valid backup file outside the backup directory
    outside = tmp_path / "elsewhere" / "crafted.json"
    outside.parent.mkdir()
    outside.write_text(Path(config_dir / ".storage" / "unihome_migration" / f"{payload['backup_id']}.json").read_text())
    return payload, outside


def test_load_backup_file_refuses_paths_when_allow_path_is_false(tmp_path: Path) -> None:
    cfg = tmp_path / "cfg"
    payload, outside = _saved(cfg, tmp_path)
    assert load_backup_file(cfg, payload["backup_id"], False)["backup_id"] == payload["backup_id"]
    with pytest.raises(MigrationIntegrityError, match="Invalid backup_id"):
        load_backup_file(cfg, str(outside), False)
    # the CLI keeps accepting a path
    assert load_backup_file(cfg, outside)["backup_id"] == payload["backup_id"]


def test_export_backup_file_takes_ids_only(tmp_path: Path) -> None:
    cfg = tmp_path / "cfg"
    payload, outside = _saved(cfg, tmp_path)
    assert export_backup_file(cfg, payload["backup_id"])["backup_id"] == payload["backup_id"]
    with pytest.raises(MigrationIntegrityError):
        export_backup_file(cfg, str(outside))


async def test_ha_restore_does_not_read_a_backup_from_an_arbitrary_path(tmp_path: Path) -> None:
    cfg = tmp_path / "cfg"
    _, outside = _saved(cfg, tmp_path)
    hass = SimpleNamespace(config=SimpleNamespace(config_dir=str(cfg)))
    with pytest.raises(MigrationIntegrityError, match="Invalid backup_id"):
        await migration.async_restore_backup(hass, str(outside))
    # the same error for a path that does not exist: no file-existence oracle
    with pytest.raises(MigrationIntegrityError, match="Invalid backup_id"):
        await migration.async_restore_backup(hass, str(tmp_path / "nope.json"))
