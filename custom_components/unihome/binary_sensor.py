"""Binary sensor platform."""
from __future__ import annotations

import asyncio
from typing import Any

from homeassistant.components.binary_sensor import BinarySensorDeviceClass, BinarySensorEntity
from homeassistant.const import STATE_ON
from homeassistant.core import callback
from homeassistant.helpers.restore_state import RestoreEntity

from .entity import UniHomeEntity, async_setup_platform_entities, coerce_device_class, role_ref

DEFAULT_LUMI_MOTION_TIMEOUT_S = 90.0


def _motion_timeout_for(info: Any, dc: str | None) -> float | None:
    if dc not in ("motion", "occupancy"):
        return None
    model = str(getattr(info, "model", "") or "").lower()
    if not model.startswith(("lumi.sensor_motion", "lumi.motion.")):
        return None
    try:
        from unihome.core.customizes.store import for_model

        cfg = for_model(model) or {}
        raw = cfg.get("occupancy_timeout", cfg.get("motion_timeout"))
        if isinstance(raw, (int, float)) and not isinstance(raw, bool) and raw > 0:
            return float(max(raw, DEFAULT_LUMI_MOTION_TIMEOUT_S) if raw == 60 else raw)
    except Exception:
        pass
    return DEFAULT_LUMI_MOTION_TIMEOUT_S


class UniHomeBinarySensor(UniHomeEntity, RestoreEntity, BinarySensorEntity):
    _restored: bool | None = None
    _motion_timeout: float | None = None
    _clear_handle: asyncio.TimerHandle | None = None

    def __init__(self, rt, info, desc, use_device_name=False) -> None:
        super().__init__(rt, info, desc, use_device_name)
        dc = desc.device_class
        self._attr_device_class = coerce_device_class(BinarySensorDeviceClass, dc)
        # MIoT contact-state is true while the contact is closed; HA "door" is on = open.
        self._invert = bool(self.desc_opts.get("invert", dc == "door"))
        self._restored: bool | None = None
        self._motion_timeout: float | None = _motion_timeout_for(info, dc)
        self._clear_handle: asyncio.TimerHandle | None = None

    def _cancel_motion_timer(self) -> None:
        if self._clear_handle is not None:
            self._clear_handle.cancel()
            self._clear_handle = None

    def _arm_motion_timer(self) -> None:
        timeout = self._motion_timeout
        if not timeout or timeout <= 0:
            return
        self._cancel_motion_timer()
        try:
            loop = asyncio.get_running_loop()
        except RuntimeError:
            return
        self._clear_handle = loop.call_later(timeout, self._expire_motion)

    def _expire_motion(self) -> None:
        self._clear_handle = None
        ref = role_ref(self.desc, "value")
        if ref is None:
            return
        from unihome.core.bus import PROP
        from unihome.core.types import PropKey, PropValue

        bus = getattr(self.rt, "bus", None)
        if bus is not None and callable(getattr(bus, "publish", None)):
            bus.publish(PROP, PropValue(PropKey(self.did, ref[0], ref[1]), False))
        else:
            self.async_write_ha_state()

    @callback
    def _on_push(self, kind: str, payload: Any = None) -> None:
        if self._motion_timeout and kind == "prop" and payload is not None:
            ref = role_ref(self.desc, "value")
            if payload == ref:
                v = self.pv()
                if bool(v) and not self._invert:
                    self._arm_motion_timer()
                elif v is False:
                    self._cancel_motion_timer()
        super()._on_push(kind, payload)

    def _on_bus_event(self, ev: Any) -> None:
        if getattr(ev, "did", None) != self.did:
            return
        if getattr(ev, "siid", None) == 2 and getattr(ev, "eiid", None) == 1:
            ref = role_ref(self.desc, "value")
            from unihome.core.bus import PROP
            from unihome.core.types import PropKey, PropValue

            bus = getattr(self.rt, "bus", None)
            if ref is not None and bus is not None and callable(getattr(bus, "publish", None)):
                bus.publish(PROP, PropValue(PropKey(self.did, ref[0], ref[1]), True, source=getattr(ev, "source", None)))
            self._arm_motion_timer()

    async def async_added_to_hass(self) -> None:
        await super().async_added_to_hass()
        val = await self.async_restore_last_value()
        if val is not None:
            if not (self._motion_timeout and val == STATE_ON):
                self._restored = val == STATE_ON
        if self._motion_timeout:
            from unihome.core.bus import EVENT

            bus = getattr(self.rt, "bus", None)
            if bus is not None and callable(getattr(bus, "subscribe", None)):
                self.async_on_remove(bus.subscribe(EVENT, self._on_bus_event))
            self.async_on_remove(self._cancel_motion_timer)
            if self.pv() is True and not self._invert:
                self._arm_motion_timer()

    @property
    def is_on(self) -> bool | None:
        v = self.pv()
        if v is None:
            return getattr(self, "_restored", None)
        self._restored = None
        return (not bool(v)) if self._invert else bool(v)


async def async_setup_entry(hass, entry, async_add_entities) -> None:
    await async_setup_platform_entities(hass, entry, async_add_entities, "binary_sensor", UniHomeBinarySensor, esphome=True)
