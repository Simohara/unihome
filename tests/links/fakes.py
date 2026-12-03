"""Fakes for the links lane: a cloud API that answers from a script, no network."""
from __future__ import annotations

from typing import Any

from unihome.core.types import DeviceInfo
from unihome.transports.cloud.api import CloudApi

OFFLINE = -704042011


class ScriptedApi(CloudApi):
    """``_call`` answers ``replies[path]`` (a body dict, or an exception to raise)."""

    path_prop_get = "/prop/get"
    path_prop_set = "/prop/set"
    path_action = "/action"

    def __init__(self, replies: dict[str, Any] | None = None) -> None:
        self.replies = dict(replies or {})
        self.calls: list[tuple[str, dict[str, Any]]] = []

    async def _call(self, path: str, payload: dict[str, Any]) -> Any:
        self.calls.append((path, payload))
        r = self.replies.get(path, {"code": 0, "result": []})
        if isinstance(r, BaseException):
            raise r
        return r

    async def device_list(self) -> list[DeviceInfo]:
        return []
