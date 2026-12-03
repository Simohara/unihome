"""Shared fakes for the voice2 lane: HA states and services, and a harness with one XiaoAI speaker.

Nothing here talks to a real media player, AI endpoint or Home Assistant: the HA stubs, the fake
transport and the loopback fake AI server only.
"""
from __future__ import annotations

import json
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import pytest

from tests.ai1.conftest import fake_ai, session  # noqa: F401  (fixtures)
from tests.ha.conftest import (  # noqa: F401  (fixtures)
    DOMAIN,
    FakeConnection,
    harness,
    hass,
    light_info,
    plug_info,
    spec_loader,
    ws,
)
from unihome.core.types import DeviceInfo, TransportKind

ROOT = Path(__file__).resolve().parents[2]
SPEAKER_DOC = json.loads((ROOT / "tests" / "xb" / "fixtures" / "speaker.json").read_text("utf-8"))
SPEAKER_URN = SPEAKER_DOC["type"]


@dataclass
class FakeState:
    entity_id: str
    state: str = "idle"
    attributes: dict[str, Any] = field(default_factory=dict)


class FakeStates:
    def __init__(self) -> None:
        self.items: dict[str, FakeState] = {}

    def set(self, entity_id: str, state: str = "idle", **attrs: Any) -> None:
        self.items[entity_id] = FakeState(entity_id, state, dict(attrs))

    def get(self, entity_id: str) -> FakeState | None:
        return self.items.get(entity_id)

    def async_all(self, domain: str | None = None) -> list[FakeState]:
        return [s for s in self.items.values()
                if domain is None or s.entity_id.split(".", 1)[0] == domain]


class FakeMedia:
    """Registers fake ``tts.speak`` and ``media_player.play_media`` and records every call."""

    def __init__(self, hass: Any) -> None:
        self.calls: list[tuple[str, str, dict]] = []
        self.fail: dict[str, Exception] = {}          # "tts.speak" -> exception to raise
        self.fail_for: dict[str, set[str]] = {}       # "tts.speak" -> {media player ids that fail}
        hass.states = FakeStates()
        self.states = hass.states
        for dom, svc in (("tts", "speak"), ("media_player", "play_media")):
            hass.services.async_register(dom, svc, self._handler(dom, svc))

    def _handler(self, dom: str, svc: str):
        async def handle(call):
            key = f"{dom}.{svc}"
            self.calls.append((dom, svc, dict(call.data)))
            target = call.data.get("media_player_entity_id") or call.data.get("entity_id")
            if key in self.fail:
                raise self.fail[key]
            if target in self.fail_for.get(key, ()):
                raise RuntimeError("player unreachable")
            return None
        return handle

    def of(self, key: str) -> list[dict]:
        return [c[2] for c in self.calls if f"{c[0]}.{c[1]}" == key]


def speaker_info(did: str = "sp1") -> DeviceInfo:
    return DeviceInfo(did=did, model="fake.wifispeaker.a", name="Living speaker", urn=SPEAKER_URN,
                      protocol="wifi")


@pytest.fixture
def media(hass):
    return FakeMedia(hass)


async def setup_home(harness, session, fake_ai=None, *, ai=None, with_speaker=True):
    """The real stack with a light, a plug and a XiaoAI speaker behind fake transports."""
    harness.spec_loader.add(SPEAKER_DOC, model="fake.wifispeaker.a")
    devs = [light_info(), plug_info()] + ([speaker_info()] if with_speaker else [])
    harness.add(TransportKind.XIAOMIHUB, devs,
                state={("1001", 2, 1): False, ("1001", 2, 2): 40, ("1002", 2, 1): False,
                       ("sp1", 2, 1): 40, ("sp1", 3, 1): 1})
    harness.probe_open.add(("127.0.0.1", 1883))
    data = harness.hass.data.setdefault(DOMAIN, {})
    data["ai_session"] = session
    data["ai_detect_candidates"] = [fake_ai.base_url] if fake_ai else ["http://127.0.0.1:9/v1"]
    opts = {"ai": ai} if ai is not None else {}
    entry = await harness.setup(options=opts)
    rt = entry.runtime_data
    for did in ("1001", "1002", "sp1"):
        await rt.hub.ensure_spec(did)
    return entry, rt


def ai_on(fake_ai, **kw):
    return {"enabled": True, "base_url": fake_ai.base_url, "model": "claude55sonnet",
            "allowed": ["1001", "1002"], **kw}
