"""Fan platform: fans and air purifiers."""
from __future__ import annotations

import math
from typing import Any

from homeassistant.components.fan import FanEntity, FanEntityFeature

from ._platform_helpers import (
    const_role_method,
    make_platform_setup,
    role_bool_prop,
    set_role_arg_method,
)
from .entity import UniHomeEntity


def pct_from_speed(v: Any, lo: int, hi: int) -> int | None:
    # floor here and ceil in speed_from_pct, so a percentage read back maps to the same speed
    if v is None:
        return None
    n = hi - lo + 1
    return max(0, min(100, (int(v) - lo + 1) * 100 // n))


def speed_from_pct(pct: int, lo: int, hi: int) -> int:
    n = hi - lo + 1
    return max(lo, min(hi, lo - 1 + math.ceil(pct * n / 100)))


class UniHomeFan(UniHomeEntity, FanEntity):
    _enable_turn_on_off_backwards_compatibility = False

    is_on = role_bool_prop("on")
    oscillating = role_bool_prop("swing")
    async_turn_off = const_role_method("on", False)
    async_oscillate = set_role_arg_method("swing", "oscillating")

    def __init__(self, rt, info, desc, use_device_name=False) -> None:
        super().__init__(rt, info, desc, use_device_name)
        sr = self.desc_opts.get("speed_range")
        self._speed = (int(sr[0]), int(sr[1])) if sr and self.has("speed") else None
        # presets: fan level list, else working mode list
        self._preset_role = "fan_level" if self.vlist("fan_level") else ("mode" if self.vlist("mode") else None)
        # TURN_ON / TURN_OFF exist from HA 2024.8; the floor is 2024.7, where turn_on/off need no flag.
        f = FanEntityFeature(0)
        for flag in ("TURN_ON", "TURN_OFF"):
            f |= getattr(FanEntityFeature, flag, FanEntityFeature(0))
        if self._speed:
            f |= FanEntityFeature.SET_SPEED
            self._attr_speed_count = self._speed[1] - self._speed[0] + 1
        if self._preset_role:
            f |= FanEntityFeature.PRESET_MODE
        if self.has("swing"):
            f |= FanEntityFeature.OSCILLATE
        self._attr_supported_features = f

    @property
    def percentage(self) -> int | None:
        if not self._speed:
            return None
        if self.pv("on") is False:
            return 0
        return pct_from_speed(self.pv("speed"), *self._speed)

    @property
    def preset_modes(self) -> list[str] | None:
        return self.vlist_descriptions(self._preset_role) if self._preset_role else None

    @property
    def preset_mode(self) -> str | None:
        return self.pv_describe(self._preset_role) if self._preset_role else None

    async def async_turn_on(self, percentage: int | None = None, preset_mode: str | None = None,
                            **kwargs: Any) -> None:
        values: dict[str, Any] = {"on": True}
        if percentage is not None and self._speed:
            if percentage == 0:
                await self.async_turn_off()
                return
            values["speed"] = speed_from_pct(percentage, *self._speed)
        if preset_mode is not None and self._preset_role:
            values[self._preset_role] = self.lookup(self._preset_role, preset_mode)
        await self.async_set_roles(values)

    async def async_set_percentage(self, percentage: int) -> None:
        await self.async_turn_on(percentage=percentage)

    async def async_set_preset_mode(self, preset_mode: str) -> None:
        await self.async_turn_on(preset_mode=preset_mode)


async_setup_entry = make_platform_setup("fan", UniHomeFan)
