"""t-e2e safety net: sockets may only reach loopback (connect and sendto), never the LAN."""
from __future__ import annotations

import pytest

from tests.helpers import guard_loopback, short_tempdir

from ..ha.conftest import harness, hass, spec_loader, ws  # noqa: F401  (HA harness fixtures)


@pytest.fixture(autouse=True)
def _loopback_only(monkeypatch):
    guard_loopback(monkeypatch, sendto=True)


@pytest.fixture
def sockdir():
    """Short private directory for Unix sockets (sun_path is limited to ~104 bytes)."""
    yield from short_tempdir("uhe")
