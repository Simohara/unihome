"""hub2 lane: loopback-only sockets and the HA harness fixtures."""
from __future__ import annotations

import pytest

from ..ha.conftest import harness, hass, spec_loader, ws  # noqa: F401  (HA harness fixtures)
from ..helpers import guard_loopback


@pytest.fixture(autouse=True)
def _loopback_only(monkeypatch):
    # R11 dedup3 moved this guard into tests.helpers; hub2 used te2e.conftest._check before.
    guard_loopback(monkeypatch, sendto=True)
