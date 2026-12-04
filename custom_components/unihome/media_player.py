"""Media player platform: speakers, TVs and anything with a play-control service."""
from __future__ import annotations

from homeassistant.components.media_player import (
    MediaPlayerDeviceClass,
    MediaPlayerEntity,
    MediaPlayerEntityFeature,
    MediaPlayerState,
)

from ._platform_helpers import (
    action_feature_flags,
    linear_scale,
    make_platform_setup,
    role_bool_prop,
    run_action_method,
    set_role_arg_method,
)
from .entity import UniHomeEntity

F = MediaPlayerEntityFeature


class UniHomeMediaPlayer(UniHomeEntity, MediaPlayerEntity):
    is_volume_muted = role_bool_prop("mute")
    async_mute_volume = set_role_arg_method("mute", "mute", bool)
    async_media_play = run_action_method("play")
    async_media_pause = run_action_method("pause")
    async_media_next_track = run_action_method("next")
    async_media_previous_track = run_action_method("previous")
    async_turn_on = run_action_method("power_on")
    async_turn_off = run_action_method("power_off")

    def __init__(self, rt, info, desc, use_device_name=False) -> None:
        super().__init__(rt, info, desc, use_device_name)
        f = action_feature_flags(
            self,
            F(0),
            (
                ("play", F.PLAY),
                ("pause", F.PAUSE),
                ("next", F.NEXT_TRACK),
                ("previous", F.PREVIOUS_TRACK),
                ("power_on", F.TURN_ON),
                ("power_off", F.TURN_OFF),
            ),
        )
        if self.has("volume"):
            f |= F.VOLUME_SET
        if self.has("mute"):
            f |= F.VOLUME_MUTE
        self._attr_supported_features = f
        model = (info.model or "").lower()
        self._attr_device_class = (MediaPlayerDeviceClass.TV if ".tv." in model or "television" in model
                                   else MediaPlayerDeviceClass.SPEAKER)

    def _vol_range(self) -> tuple[float, float]:
        r = self.prange("volume")
        return (r[0], r[1]) if r and r[1] > r[0] else (0.0, 100.0)

    @property
    def state(self) -> MediaPlayerState | None:
        if not self.available:
            return None
        v = self.pv("playing_state")
        if v is not None:
            d = (self.describe("playing_state", v) or str(v)).lower()
            if "pause" in d:
                return MediaPlayerState.PAUSED
            if "play" in d:
                return MediaPlayerState.PLAYING
            return MediaPlayerState.IDLE
        return MediaPlayerState.ON

    @property
    def volume_level(self) -> float | None:
        return linear_scale(self.pv("volume"), *self._vol_range(), 0.0, 1.0)

    async def async_set_volume_level(self, volume: float) -> None:
        scaled = linear_scale(volume, 0.0, 1.0, *self._vol_range())
        assert scaled is not None
        await self.async_set_roles({"volume": round(scaled)})


async_setup_entry = make_platform_setup("media_player", UniHomeMediaPlayer)
