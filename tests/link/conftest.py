"""Safety net: tests may only open sockets to loopback."""
import pytest

from tests.helpers import guard_loopback, short_tempdir


@pytest.fixture(autouse=True)
def _loopback_only(monkeypatch):
    guard_loopback(monkeypatch)


@pytest.fixture
def sockdir():
    """Short private directory for Unix sockets (sun_path is limited to ~104 bytes)."""
    yield from short_tempdir("uhl")
