"""Safety net: tests may only open sockets to loopback."""
import pytest

from tests.helpers import guard_loopback


@pytest.fixture(autouse=True)
def _loopback_only(monkeypatch):
    guard_loopback(monkeypatch)
