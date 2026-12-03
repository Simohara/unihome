"""R9 links 1: the HA poll loop must not call the cloud again and again for an offline device."""
from __future__ import annotations

from unihome.core.types import TransportKind

from ..ha.conftest import harness, hass, light_info, plug_info, spec_loader  # noqa: F401


async def test_a_device_whose_every_prop_fails_backs_off_instead_of_polling_each_interval(hass, harness):
    # 1002 answers every prop with an error code (an offline device); 1001 answers
    harness.add(TransportKind.XIAOMIHUB, [light_info(), plug_info()], push=False,
                state={("1001", 2, 1): True})
    harness.probe_open.add(("127.0.0.1", 1883))
    entry = await harness.setup()
    rt = entry.runtime_data
    refreshed: list[str] = []
    orig = rt.hub.refresh

    async def spy(did, **kw):
        refreshed.append(did)
        return await orig(did, **kw)

    rt.hub.refresh = spy
    assert await rt.async_poll_once() == 1                 # only 1001 got values
    assert sorted(refreshed) == ["1001", "1002"]
    refreshed.clear()
    assert await rt.async_poll_once() == 1
    assert refreshed == ["1001"]                           # 1002 is backed off
    assert rt._poll_backoff["1002"][0] == 1
