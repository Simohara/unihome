"""Panel WebSocket commands for the migration assistant (scan, backup, apply, restore)."""

from __future__ import annotations

from typing import Any

import voluptuous as vol
from homeassistant.components import websocket_api
from homeassistant.core import HomeAssistant

from ._util import run_blocking as _run_blocking
from .ws_common import (
    _fail, _need_rt,
)

@websocket_api.websocket_command({
    vol.Required("type"): "unihome/migration_scan",
    vol.Optional("sources"): vol.Any(None, [str]),
})
@websocket_api.require_admin
@websocket_api.async_response
async def ws_migration_scan(hass: HomeAssistant, connection: Any, msg: dict) -> None:
    """Scan existing Xiaomi/Aqara integrations and build a UniHome migration plan."""
    if _need_rt(hass, connection, msg) is None:
        return
    from .migration import MigrationError, async_scan_migration

    try:
        res = await async_scan_migration(hass, sources=msg.get("sources"))
    except MigrationError as err:
        connection.send_error(msg["id"], "invalid_args", str(err))
        return
    except Exception as err:
        _fail(connection, msg, err)
        return
    connection.send_result(msg["id"], res)


@websocket_api.websocket_command({vol.Required("type"): "unihome/migration_backups"})
@websocket_api.require_admin
@websocket_api.async_response
async def ws_migration_backups(hass: HomeAssistant, connection: Any, msg: dict) -> None:
    """List SHA-256 verified migration backups."""
    if _need_rt(hass, connection, msg) is None:
        return
    from .migration import list_backups

    res = await _run_blocking(hass, list_backups, hass)
    connection.send_result(msg["id"], res)


@websocket_api.websocket_command({
    vol.Required("type"): "unihome/migration_backup",
    vol.Optional("plan"): vol.Any(None, dict),
    vol.Optional("tag"): vol.Any(None, str),
    vol.Optional("sources"): vol.Any(None, [str]),
})
@websocket_api.require_admin
@websocket_api.async_response
async def ws_migration_backup(hass: HomeAssistant, connection: Any, msg: dict) -> None:
    """Create and persist a SHA-256 verified migration snapshot."""
    if _need_rt(hass, connection, msg) is None:
        return
    from .migration import MigrationError, async_create_backup, async_scan_migration

    try:
        plan = msg.get("plan")
        if not isinstance(plan, dict) or not plan:
            plan = await async_scan_migration(hass, sources=msg.get("sources"))
        res = await async_create_backup(hass, plan, tag=msg.get("tag"))
    except MigrationError as err:
        connection.send_error(msg["id"], "invalid_args", str(err))
        return
    except Exception as err:
        _fail(connection, msg, err)
        return
    connection.send_result(msg["id"], res)


@websocket_api.websocket_command({
    vol.Required("type"): "unihome/migration_apply",
    vol.Optional("plan"): vol.Any(None, dict),
    vol.Optional("sources"): vol.Any(None, [str]),
    vol.Optional("backup", default=True): bool,
    vol.Optional("rename_entity_ids", default=True): bool,
    vol.Optional("copy_metadata", default=True): bool,
    vol.Optional("disable_source_entities", default=True): bool,
    vol.Optional("disable_source_entries", default=False): bool,
    vol.Optional("dry_run", default=False): bool,
    vol.Optional("tag"): vol.Any(None, str),
})
@websocket_api.require_admin
@websocket_api.async_response
async def ws_migration_apply(hass: HomeAssistant, connection: Any, msg: dict) -> None:
    """Preview (dry_run) or apply lossless UniHome migration takeover."""
    if _need_rt(hass, connection, msg) is None:
        return
    from .migration import MigrationError, MigrationStalePlanError, async_apply_migration, async_scan_migration

    try:
        plan = msg.get("plan")
        if not isinstance(plan, dict) or not plan:
            plan = await async_scan_migration(hass, sources=msg.get("sources"))
        res = await async_apply_migration(
            hass,
            plan,
            backup=bool(msg.get("backup", True)),
            disable_source_entries=bool(msg.get("disable_source_entries", False)),
            disable_source_entities=bool(msg.get("disable_source_entities", True)),
            rename_entity_ids=bool(msg.get("rename_entity_ids", True)),
            copy_metadata=bool(msg.get("copy_metadata", True)),
            dry_run=bool(msg.get("dry_run", False)),
            tag=msg.get("tag"),
            sources=msg.get("sources"),
        )
    except MigrationStalePlanError as err:
        connection.send_error(msg["id"], err.code, str(err))
        return
    except MigrationError as err:
        connection.send_error(msg["id"], "migration_failed", str(err))
        return
    except Exception as err:
        _fail(connection, msg, err)
        return
    connection.send_result(msg["id"], res)


@websocket_api.websocket_command({
    vol.Required("type"): "unihome/migration_restore",
    vol.Required("backup_id"): str,
})
@websocket_api.require_admin
@websocket_api.async_response
async def ws_migration_restore(hass: HomeAssistant, connection: Any, msg: dict) -> None:
    """Losslessly restore registries and config entries from a verified backup."""
    if _need_rt(hass, connection, msg) is None:
        return
    from .migration import MigrationError, async_restore_backup

    try:
        res = await async_restore_backup(hass, str(msg["backup_id"]))
    except FileNotFoundError as err:
        connection.send_error(msg["id"], "not_found", str(err))
        return
    except MigrationError as err:
        connection.send_error(msg["id"], "restore_failed", str(err))
        return
    except Exception as err:
        _fail(connection, msg, err)
        return
    connection.send_result(msg["id"], res)


@websocket_api.websocket_command({
    vol.Required("type"): "unihome/migration_export",
    vol.Required("backup_id"): str,
})
@websocket_api.require_admin
@websocket_api.async_response
async def ws_migration_export(hass: HomeAssistant, connection: Any, msg: dict) -> None:
    """Verify and return the JSON payload of a stored migration backup."""
    if _need_rt(hass, connection, msg) is None:
        return
    from .migration import MigrationError, export_backup

    try:
        res = await _run_blocking(hass, export_backup, hass, str(msg["backup_id"]))
    except FileNotFoundError as err:
        connection.send_error(msg["id"], "not_found", str(err))
        return
    except MigrationError as err:
        connection.send_error(msg["id"], "invalid_backup", str(err))
        return
    except Exception as err:
        _fail(connection, msg, err)
        return
    connection.send_result(msg["id"], res)


@websocket_api.websocket_command({
    vol.Required("type"): "unihome/migration_delete",
    vol.Required("backup_id"): str,
})
@websocket_api.require_admin
@websocket_api.async_response
async def ws_migration_delete(hass: HomeAssistant, connection: Any, msg: dict) -> None:
    """Delete a migration backup file."""
    if _need_rt(hass, connection, msg) is None:
        return
    from .migration import MigrationError, delete_backup

    try:
        deleted = await _run_blocking(hass, delete_backup, hass, str(msg["backup_id"]))
    except MigrationError as err:
        connection.send_error(msg["id"], "invalid_args", str(err))
        return
    connection.send_result(msg["id"], {"deleted": deleted, "backup_id": str(msg["backup_id"])})


@websocket_api.websocket_command({
    vol.Required("type"): "unihome/migration_import",
    vol.Required("data"): vol.Any(str, dict),
})
@websocket_api.require_admin
@websocket_api.async_response
async def ws_migration_import(hass: HomeAssistant, connection: Any, msg: dict) -> None:
    """Verify SHA-256 and store an uploaded migration backup JSON payload."""
    if _need_rt(hass, connection, msg) is None:
        return
    from .migration import MigrationError, import_backup

    raw = msg["data"]
    if isinstance(raw, str) and not raw.lstrip().startswith("{"):
        connection.send_error(msg["id"], "invalid_backup", "data must be a JSON object")
        return
    try:
        res = await _run_blocking(hass, import_backup, hass, raw)
    except MigrationError as err:
        connection.send_error(msg["id"], "invalid_backup", str(err))
        return
    except Exception as err:
        _fail(connection, msg, err)
        return
    connection.send_result(msg["id"], res)
