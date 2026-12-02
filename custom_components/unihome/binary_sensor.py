"""Binary sensor platform."""
from __future__ import annotations

from homeassistant.components.binary_sensor import BinarySensorDeviceClass, BinarySensorEntity
from homeassistant.const import STATE_ON
from homeassistant.helpers.restore_state import RestoreEntity

from .entity import UniHomeEntity, async_setup_platform_entities, coerce_device_class


class UniHomeBinarySensor(UniHomeEntity, RestoreEntity, BinarySensorEntity):
    def __init__(self, rt, info, desc, use_device_name=False) -> None:
        super().__init__(rt, info, desc, use_device_name)
        dc = desc.device_class
        self._attr_device_class = coerce_device_class(BinarySensorDeviceClass, dc)
        # MIoT contact-state is true while the contact is closed; HA "door" is on = open.
        self._invert = bool(self.desc_opts.get("invert", dc == "door"))
        self._restored: bool | None = None

    async def async_added_to_hass(self) -> None:
        await super().async_added_to_hass()
        val = await self.async_restore_last_value()
        if val is not None:
            self._restored = val == STATE_ON

    @property
    def is_on(self) -> bool | None:
        v = self.pv()
        if v is None:
            return getattr(self, "_restored", None)
        self._restored = None
        return (not bool(v)) if self._invert else bool(v)


async def async_setup_entry(hass, entry, async_add_entities) -> None:
    await async_setup_platform_entities(hass, entry, async_add_entities, "binary_sensor", UniHomeBinarySensor, esphome=True)
