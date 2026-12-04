"""Humidifier platform: humidifiers and dehumidifiers."""
from __future__ import annotations

from homeassistant.components.humidifier import (
    HumidifierDeviceClass,
    HumidifierEntity,
    HumidifierEntityFeature,
)

from ._platform_helpers import (
    const_role_method,
    lookup_role_method,
    make_platform_setup,
    role_bool_prop,
    role_describe_prop,
    role_float_prop,
    role_vlist_prop,
    set_role_arg_method,
)
from .entity import UniHomeEntity


class UniHomeHumidifier(UniHomeEntity, HumidifierEntity):
    is_on = role_bool_prop("on")
    target_humidity = role_float_prop("target_humidity")
    current_humidity = role_float_prop("current_humidity")
    available_modes = role_vlist_prop("mode")
    mode = role_describe_prop("mode")
    async_turn_on = const_role_method("on", True)
    async_turn_off = const_role_method("on", False)
    async_set_humidity = set_role_arg_method("target_humidity", "humidity", int)
    async_set_mode = lookup_role_method("mode", "mode")

    def __init__(self, rt, info, desc, use_device_name=False) -> None:
        super().__init__(rt, info, desc, use_device_name)
        self._attr_device_class = (HumidifierDeviceClass.DEHUMIDIFIER if desc.device_class == "dehumidifier"
                                   else HumidifierDeviceClass.HUMIDIFIER)
        hr = self.desc_opts.get("humidity_range")
        if hr:
            self._attr_min_humidity, self._attr_max_humidity = float(hr[0]), float(hr[1])
        if self.vlist("mode"):
            self._attr_supported_features = HumidifierEntityFeature.MODES


async_setup_entry = make_platform_setup("humidifier", UniHomeHumidifier)
