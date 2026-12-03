import pytest

from unihome.core.bus import EventBus


@pytest.fixture
def bus():
    return EventBus()


@pytest.fixture
async def cloud():
    from ..cloud.fakes import FakeCloud

    c = await FakeCloud().start()
    yield c
    await c.close()
