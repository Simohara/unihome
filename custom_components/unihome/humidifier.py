"""Humidifier platform: humidifiers and dehumidifiers."""
from __future__ import annotations

from typing import Any

from homeassistant.components.humidifier import (
    HumidifierDeviceClass,
    HumidifierEntity,
    HumidifierEntityFeature,
)

from .entity import UniHomeEntity, async_setup_platform_entities


class UniHomeHumidifier(UniHomeEntity, HumidifierEntity):
    def __init__(self, rt, info, desc, use_device_name=False) -> None:
        super().__init__(rt, info, desc, use_device_name)
        self._attr_device_class = (HumidifierDeviceClass.DEHUMIDIFIER if desc.device_class == "dehumidifier"
                                   else HumidifierDeviceClass.HUMIDIFIER)
        hr = self.desc_opts.get("humidity_range")
        if hr:
            self._attr_min_humidity, self._attr_max_humidity = float(hr[0]), float(hr[1])
        if self.vlist("mode"):
            self._attr_supported_features = HumidifierEntityFeature.MODES

    @property
    def is_on(self) -> bool | None:
        return self.pv_bool("on")

    @property
    def target_humidity(self) -> float | None:
        return self.pv_float("target_humidity")

    @property
    def current_humidity(self) -> float | None:
        return self.pv_float("current_humidity")

    @property
    def available_modes(self) -> list[str] | None:
        return self.vlist_descriptions("mode") or None

    @property
    def mode(self) -> str | None:
        return self.pv_describe("mode")

    async def async_turn_on(self, **kwargs: Any) -> None:
        await self.async_set_roles({"on": True})

    async def async_turn_off(self, **kwargs: Any) -> None:
        await self.async_set_roles({"on": False})

    async def async_set_humidity(self, humidity: int) -> None:
        await self.async_set_roles({"target_humidity": int(humidity)})

    async def async_set_mode(self, mode: str) -> None:
        await self.async_set_roles({"mode": self.lookup("mode", mode)})


async def async_setup_entry(hass, entry, async_add_entities) -> None:
    await async_setup_platform_entities(hass, entry, async_add_entities, "humidifier", UniHomeHumidifier)
