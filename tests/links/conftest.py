import pytest

from unihome.core.bus import EventBus


@pytest.fixture
def bus():
    return EventBus()
