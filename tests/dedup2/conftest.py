"""tests/dedup2 runs with the Home Assistant test stubs and the offline hass fixture of tests/ha."""
from __future__ import annotations

import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
for p in (str(ROOT / "tests" / "ha" / "stubs"), str(ROOT)):
    if p not in sys.path:
        sys.path.insert(0, p)


@pytest.fixture
async def hass(tmp_path):
    from homeassistant.core import HomeAssistant

    from tests.ha.conftest import FakeConfigEntries, FakeHttp

    h = HomeAssistant(str(tmp_path))
    h.config_entries = FakeConfigEntries(h)
    h.http = FakeHttp()
    yield h
