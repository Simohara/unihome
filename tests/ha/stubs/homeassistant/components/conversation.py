"""Stand-in for homeassistant.components.conversation (entity + input/result types)."""
from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from homeassistant.helpers.entity import Entity


@dataclass
class ConversationInput:
    text: str
    context: Any = None
    conversation_id: str | None = None
    device_id: str | None = None
    language: str = "en"
    agent_id: str | None = None


@dataclass
class ConversationResult:
    response: Any
    conversation_id: str | None = None


class ConversationEntity(Entity):
    @property
    def supported_languages(self) -> Any:
        raise NotImplementedError

    async def async_process(self, user_input: ConversationInput) -> ConversationResult:
        raise NotImplementedError
