"""Stand-in for homeassistant.helpers.intent.IntentResponse (speech only)."""
from __future__ import annotations

from typing import Any


class IntentResponse:
    def __init__(self, language: str) -> None:
        self.language = language
        self.speech: dict[str, Any] = {}

    def async_set_speech(self, speech: str, speech_type: str = "plain",
                         extra_data: Any = None) -> None:
        self.speech[speech_type] = {"speech": speech, "extra_data": extra_data}
