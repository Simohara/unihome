"""Number platform: writable numeric props with a value range."""
from __future__ import annotations

from typing import Any

from homeassistant.components.number import NumberEntity, NumberMode

from ._platform_helpers import make_platform_setup, role_float_prop
from .entity import UniHomeEntity


class UniHomeNumber(UniHomeEntity, NumberEntity):
    _attr_mode = NumberMode.AUTO
    native_value = role_float_prop()

    def __init__(self, rt, info, desc, use_device_name=False) -> None:
        super().__init__(rt, info, desc, use_device_name)
        o = self.desc_opts
        self._attr_native_min_value = float(o.get("min", 0))
        self._attr_native_max_value = float(o.get("max", 100))
        self._attr_native_step = float(o.get("step") or 1)
        self._attr_native_unit_of_measurement = desc.unit
        self._int = float(self._attr_native_step).is_integer() and float(o.get("min", 0)).is_integer()

    async def async_set_native_value(self, value: float) -> None:
        out: Any = int(round(value)) if self._int else value
        await self.async_set_roles({"value": out})


async_setup_entry = make_platform_setup("number", UniHomeNumber, esphome=True)
