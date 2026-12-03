"""R9 rev4 F-C1: restoring a migration backup must hand HA real enums, not snapshot strings.

Home Assistant's entity registry raises ``ValueError`` when ``disabled_by`` / ``hidden_by`` is not a
``RegistryEntryDisabler`` / ``RegistryEntryHider`` and ``config_entries.async_set_disabled_by``
raises ``TypeError`` for a plain string. Backups store these fields as JSON strings, so a restore
of any entity that was disabled or hidden before the migration broke half way on real HA.
"""
from __future__ import annotations

import pytest
from homeassistant.config_entries import ConfigEntryDisabler
from homeassistant.helpers import entity_registry as er

from custom_components.unihome.migration import (
    async_apply_migration,
    async_restore_backup,
    async_scan_migration,
)
from tests.ha.test_migration import _populate_full_ha_scenario


def _make_strict(monkeypatch, hass) -> None:
    """Make the stub registry and config-entry manager validate types the way real HA does."""
    orig_update = er.EntityRegistry.async_update_entity

    def strict_update(self, entity_id, **kw):
        dis = kw.get("disabled_by")
        if dis and not isinstance(dis, er.RegistryEntryDisabler):
            raise ValueError(f"disabled_by must be a RegistryEntryDisabler value, got {dis}")
        hid = kw.get("hidden_by")
        if hid and not isinstance(hid, er.RegistryEntryHider):
            raise ValueError(f"hidden_by must be a RegistryEntryHider value, got {hid}")
        return orig_update(self, entity_id, **kw)

    monkeypatch.setattr(er.EntityRegistry, "async_update_entity", strict_update)

    mgr = hass.config_entries
    orig_set = mgr.async_set_disabled_by

    async def strict_set(entry_id, disabled_by):
        if disabled_by is not None and not isinstance(disabled_by, ConfigEntryDisabler):
            raise TypeError(f"disabled_by must be a ConfigEntryDisabler value, got {disabled_by}")
        return await orig_set(entry_id, disabled_by)

    monkeypatch.setattr(mgr, "async_set_disabled_by", strict_set)


@pytest.mark.asyncio
async def test_restore_converts_disabled_and_hidden_back_to_ha_enums(hass, monkeypatch):
    ctx = await _populate_full_ha_scenario(hass)
    ent_reg = er.async_get(hass)
    # State before the migration: one source entity disabled by its integration, one hidden by
    # the user, and one source config entry disabled by the user.
    ent_reg.async_update_entity("sensor.lamp_power", disabled_by=er.RegistryEntryDisabler.INTEGRATION)
    ent_reg.async_update_entity("button.lamp_toggle", hidden_by=er.RegistryEntryHider.USER)
    ctx["miot_entry"].disabled_by = ConfigEntryDisabler.USER

    _make_strict(monkeypatch, hass)
    plan = await async_scan_migration(hass)
    res = await async_apply_migration(hass, plan, backup=True, disable_source_entries=True)
    assert res["applied"] is True

    rb = await async_restore_backup(hass, res["backup_id"])
    assert rb["restored"] is True

    power = ent_reg.async_get("sensor.lamp_power")
    assert power.platform == "xiaomi_home"
    assert power.disabled_by is er.RegistryEntryDisabler.INTEGRATION
    btn = ent_reg.async_get("button.lamp_toggle")
    assert btn.platform == "xiaomi_home"
    assert btn.hidden_by is er.RegistryEntryHider.USER
    assert btn.disabled_by is None
    assert ctx["miot_entry"].disabled_by is ConfigEntryDisabler.USER
    assert ctx["xh_entry"].disabled_by is None
