"""Vacuum platform."""
from __future__ import annotations

from typing import Any

from homeassistant.components import vacuum as ha_vacuum
from homeassistant.components.vacuum import StateVacuumEntity, VacuumEntityFeature

from ._platform_helpers import (
    action_feature_flags,
    lookup_role_method,
    make_platform_setup,
    role_describe_prop,
    role_vlist_prop,
    run_action_method,
)
from .entity import UniHomeEntity, first_keyword

# HA >= 2025.1 uses VacuumActivity + ``activity``; older releases use string ``state``.
VacuumActivity = getattr(ha_vacuum, "VacuumActivity", None)

_WORDS: tuple[tuple[tuple[str, ...], str], ...] = (
    (("error", "fault", "abnormal"), "error"),
    (("go charging", "returning", "go home", "back"), "returning"),
    (("charging", "charged", "dock", "full"), "docked"),
    (("pause",), "paused"),
    (("sweep", "clean", "mop", "working", "busy"), "cleaning"),
    (("idle", "sleep", "standby", "wait"), "idle"),
)


def activity_word(description: str) -> str | None:
    return first_keyword(description, _WORDS)


class UniHomeVacuum(UniHomeEntity, StateVacuumEntity):
    fan_speed_list = role_vlist_prop("fan_level", empty_none=False)
    fan_speed = role_describe_prop("fan_level")
    async_start = run_action_method("start")
    async_stop = run_action_method("stop")
    async_pause = run_action_method("pause")
    async_return_to_base = run_action_method("dock")
    async_set_fan_speed = lookup_role_method("fan_level", "fan_speed")

    def __init__(self, rt, info, desc, use_device_name=False) -> None:
        super().__init__(rt, info, desc, use_device_name)
        f = action_feature_flags(
            self,
            VacuumEntityFeature.STATE | VacuumEntityFeature.START,
            (
                ("stop", VacuumEntityFeature.STOP),
                ("pause", VacuumEntityFeature.PAUSE),
                ("dock", VacuumEntityFeature.RETURN_HOME),
            ),
        )
        if self.vlist("fan_level"):
            f |= VacuumEntityFeature.FAN_SPEED
        self._attr_supported_features = f

    def _word(self) -> str | None:
        v = self.pv("status")
        if v is None:
            return None
        return activity_word(self.describe("status", v) or "")

    if VacuumActivity is not None:
        @property
        def activity(self) -> Any:
            w = self._word()
            return VacuumActivity(w) if w else None
    else:  # pragma: no cover - old HA
        @property
        def state(self) -> str | None:
            return self._word()

    @property
    def extra_state_attributes(self) -> dict[str, Any] | None:
        b = self.pv("battery")
        return {"battery_level": b} if b is not None else None


async_setup_entry = make_platform_setup("vacuum", UniHomeVacuum)
