"""Coverage for unihome.cli.migrate_backup: validation errors, listing, export, import."""
from __future__ import annotations

import json
from pathlib import Path
from types import SimpleNamespace

import pytest

from unihome.cli.migrate_backup import (
    MigrationIntegrityError,
    build_backup_payload,
    compute_backup_sha256,
    delete_backup_file,
    export_backup_file,
    import_backup_file,
    list_backup_files,
    load_backup_file,
    save_backup_file,
)


class _Snap:
    def __init__(self, **kw: object) -> None:
        self._d = kw

    def to_dict(self) -> dict:
        return dict(self._d)


def _payload(tag: str | None = None) -> dict:
    return build_backup_payload(
        sources=["xiaomi_home"],
        entity_snapshots=[_Snap(entity_id="light.a")],
        device_snapshots=[_Snap(id="d1")],
        entry_snapshots=[_Snap(entry_id="e1")],
        plan={"matches": [{"source_entity_id": "light.a", "target_entity_id": "light.b"}]},
        tag=tag,
    )


def _resigned(payload: dict, **changes: object) -> dict:
    doc = {**payload, **changes}
    doc.pop("sha256", None)
    doc["sha256"] = compute_backup_sha256(doc)
    return doc


def test_verify_rejects_each_structural_problem() -> None:
    from unihome.cli.migrate_backup import verify_backup_payload

    good = _payload(tag=" nightly ")
    assert good["tag"] == "nightly"
    assert good["summary"]["matched_pairs"] == [
        {"source_entity_id": "light.a", "target_entity_id": "light.b"}
    ]
    with pytest.raises(MigrationIntegrityError, match="JSON object"):
        verify_backup_payload([1, 2])
    with pytest.raises(MigrationIntegrityError, match="schema_version"):
        verify_backup_payload({**good, "schema_version": 99})
    no_sum = dict(good)
    no_sum.pop("sha256")
    with pytest.raises(MigrationIntegrityError, match="valid sha256"):
        verify_backup_payload(no_sum)
    with pytest.raises(MigrationIntegrityError, match="missing snapshot"):
        verify_backup_payload(_resigned(good, snapshot=[]))


def test_load_missing_and_by_explicit_path(tmp_path: Path) -> None:
    with pytest.raises(FileNotFoundError):
        load_backup_file(tmp_path, "mig_absent")
    payload = _payload()
    path = save_backup_file(tmp_path, payload)
    assert load_backup_file(tmp_path, path)["backup_id"] == payload["backup_id"]
    assert load_backup_file(tmp_path, payload["backup_id"])["sha256"] == payload["sha256"]


def test_list_marks_corrupt_and_non_object_files(tmp_path: Path) -> None:
    assert list_backup_files(tmp_path) == []
    good = _payload()
    save_backup_file(tmp_path, good)
    bdir = tmp_path / ".storage" / "unihome_migration"
    tampered = dict(_payload())
    tampered["tag"] = "changed"
    (bdir / "tampered.json").write_text(json.dumps(tampered), encoding="utf-8")
    (bdir / "list.json").write_text("[1, 2]", encoding="utf-8")
    (bdir / "broken.json").write_text("{not json", encoding="utf-8")
    rows = {r["path"].rsplit("/", 1)[-1]: r for r in list_backup_files(tmp_path)}
    assert rows[f"{good['backup_id']}.json"]["valid"] is True
    assert rows["tampered.json"]["valid"] is False
    assert "checksum mismatch" in rows["tampered.json"]["error"]
    assert rows["broken.json"]["valid"] is False
    assert rows["broken.json"]["backup_id"] == "broken"
    assert rows["list.json"]["valid"] is False
    assert "JSON object" in rows["list.json"]["error"]


def test_delete_export_and_import_roundtrip(tmp_path: Path) -> None:
    payload = _payload()
    save_backup_file(tmp_path, payload)
    bid = payload["backup_id"]

    dest = tmp_path / "out" / "exported.json"
    assert export_backup_file(tmp_path, bid, dest)["backup_id"] == bid
    assert dest.is_file()
    assert export_backup_file(tmp_path, bid)["backup_id"] == bid

    assert delete_backup_file(tmp_path, bid) is True
    assert delete_backup_file(tmp_path, bid) is False

    other = tmp_path / "other"
    assert import_backup_file(other, dest)["backup_id"] == bid          # Path
    assert import_backup_file(other, str(dest))["backup_id"] == bid     # str path
    assert import_backup_file(other, dict(payload))["backup_id"] == bid  # mapping
    assert import_backup_file(other, json.dumps(payload))["backup_id"] == bid  # JSON text


def test_import_error_paths(tmp_path: Path) -> None:
    with pytest.raises(FileNotFoundError, match="not found"):
        import_backup_file(tmp_path, tmp_path / "nope.json")
    with pytest.raises(MigrationIntegrityError, match="Invalid backup JSON string"):
        import_backup_file(tmp_path, "{broken")
    with pytest.raises(MigrationIntegrityError):
        import_backup_file(tmp_path, {"schema_version": 1, "backup_id": "../x"})


def test_build_payload_without_plan_or_tag() -> None:
    p = build_backup_payload(
        sources=[],
        entity_snapshots=[SimpleNamespace(to_dict=lambda: {})],
        device_snapshots=[],
        entry_snapshots=[],
    )
    assert p["tag"] is None
    assert p["summary"]["matched_pairs"] == []
    assert "across none" in p["summary"]["description"]
