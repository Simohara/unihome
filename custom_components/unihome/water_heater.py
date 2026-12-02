"""Water heater platform: on/off, target temperature, operation mode."""
from __future__ import annotations

from typing import Any

from homeassistant.components.water_heater import WaterHeaterEntity, WaterHeaterEntityFeature
from homeassistant.const import ATTR_TEMPERATURE, STATE_OFF

from .entity import UniHomeEntity, async_setup_platform_entities

F = WaterHeaterEntityFeature
DEFAULT_MODE = "on"


class UniHomeWaterHeater(UniHomeEntity, WaterHeaterEntity):
    def __init__(self, rt, info, desc, use_device_name=False) -> None:
        super().__init__(rt, info, desc, use_device_name)
        self.init_temperature_range(WaterHeaterEntity, desc)
        f = F(0)
        if self.has("target_temperature"):
            f |= F.TARGET_TEMPERATURE
        if self.has("on"):
            f |= F.ON_OFF
        if self.has("on") or self.vlist("mode"):
            f |= F.OPERATION_MODE
        self._attr_supported_features = f

    @property
    def operation_list(self) -> list[str]:
        modes = self.vlist_descriptions("mode") or ([DEFAULT_MODE] if self.has("on") else [])
        return ([STATE_OFF] if self.has("on") else []) + modes

    @property
    def current_operation(self) -> str | None:
        if self.has("on") and self.pv("on") is False:
            return STATE_OFF
        desc = self.pv_describe("mode")
        if desc is not None:
            return desc
        return DEFAULT_MODE if self.pv("on") else None

    @property
    def native_target_temperature(self) -> float | None:
        return self.pv_float("target_temperature")

    @property
    def native_current_temperature(self) -> float | None:
        return self.pv_float("current_temperature")

    async def async_set_temperature(self, **kwargs: Any) -> None:
        if ATTR_TEMPERATURE in kwargs:
            await self.async_set_roles({"target_temperature": kwargs[ATTR_TEMPERATURE]})

    async def async_set_operation_mode(self, operation_mode: str) -> None:
        if operation_mode == STATE_OFF:
            await self.async_set_roles({"on": False})
            return
        values: dict[str, Any] = {"on": True} if self.has("on") else {}
        if operation_mode != DEFAULT_MODE and self.vlist("mode"):
            values["mode"] = self.lookup("mode", operation_mode)
        await self.async_set_roles(values)

    async def async_turn_on(self, **kwargs: Any) -> None:
        await self.async_set_roles({"on": True})

    async def async_turn_off(self, **kwargs: Any) -> None:
        await self.async_set_roles({"on": False})


if not hasattr(WaterHeaterEntity, "native_current_temperature"):
    UniHomeWaterHeater.target_temperature = UniHomeWaterHeater.native_target_temperature  # type: ignore[assignment]
    UniHomeWaterHeater.current_temperature = UniHomeWaterHeater.native_current_temperature  # type: ignore[assignment]


async def async_setup_entry(hass, entry, async_add_entities) -> None:
    await async_setup_platform_entities(hass, entry, async_add_entities, "water_heater", UniHomeWaterHeater)
