"""R11 events1 item 2: miio_lan ``health.last_ok`` is on the monotonic clock like every other path.

Loopback fake device only (tests/miio/fake_device.py)."""
from __future__ import annotations

import re
import time
from pathlib import Path

from unihome.core.bus import EventBus
from unihome.core.types import DeviceInfo, PropKey
from unihome.transports.miio_lan import MiioLanTransport

from tests.miio.fake_device import FAKE_TOKEN, FakeDevice

DID = "123456789"
ROOT = Path(__file__).parents[2]


async def test_last_ok_is_monotonic_after_a_good_read():
    dev = await FakeDevice.create()
    dev.props = {(2, 1): 10}
    info = DeviceInfo(did=DID, model="fake.miot.v1", token=FAKE_TOKEN, ip="127.0.0.1",
                      extra={"miio_port": dev.port})
    t = MiioLanTransport(EventBus(), [info], bind_host="127.0.0.1", timeout=0.2, retry_delay=0.01)
    await t.start()
    try:
        lo = time.monotonic()
        await t.get_props([PropKey(DID, 2, 1)])
        hi = time.monotonic()
        assert t.health.last_ok is not None
        # wall time is ~1.7e9; the monotonic clock is far from it on any real host
        assert lo <= t.health.last_ok <= hi
    finally:
        await t.stop()
        dev.close()


def test_no_caller_compares_health_last_ok():
    """``health.last_ok`` is only written and shown, never compared, so the clock change
    cannot move any decision. A new reader has to update this test on purpose."""
    readers = []
    pat = re.compile(r"health\)?\.last_ok\b(?!\s*=[^=])|getattr\([^)]*health[^)]*\)\s*,\s*['\"]last_ok")
    for base in ("unihome", "custom_components"):
        for p in (ROOT / base).rglob("*.py"):
            for n, line in enumerate(p.read_text(encoding="utf-8").splitlines(), 1):
                if pat.search(line) or re.search(r"""["']last_ok["']\]""", line):
                    readers.append(f"{p.relative_to(ROOT)}:{n}")
    assert readers == []
