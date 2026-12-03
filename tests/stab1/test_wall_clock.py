"""A wall-clock jump (NTP sync after a boot with the RTC at 1970, a DST/timezone fix, a
suspended VM) must not break any scheduler."""
from __future__ import annotations

import asyncio
import time

from unihome.transports.central_mips.renew import RENEW_MARGIN, CertRenewer

from ..xc.test_cert_renewal import pem_valid_for
from .vclock import run


def test_cert_renewer_notices_a_forward_wall_clock_jump(monkeypatch):
    """The renewer used to sleep until (expiry - margin) on the monotonic clock, computed once:
    after the wall clock jumps forward past the margin it slept on and let the cert expire."""
    async def main(loop):
        pem = pem_valid_for(400 * 86400)
        issued = []

        async def issue(reason):
            issued.append((loop.time(), reason))
            return True

        r = CertRenewer(current=lambda: pem, issue=issue, clock=lambda: time.time())
        r.start()
        await asyncio.sleep(3600)
        assert not issued
        loop.jump_wall(400 * 86400 - RENEW_MARGIN + 3600)     # now inside the margin
        t_jump = loop.time()
        await asyncio.sleep(24 * 3600)
        await r.stop()
        return issued, t_jump

    issued, t_jump = run(main, monkeypatch=monkeypatch)
    assert issued, "no renewal after the wall clock moved into the renew margin"
    assert issued[0][0] - t_jump <= 6 * 3600 + 1, issued[0]


def test_cert_renewer_auth_failure_cooldown_survives_a_backward_jump(monkeypatch):
    """The 5 min cooldown compared wall times: after the clock stepped back a day, every
    forced renewal was refused for that whole day."""
    async def main(loop):
        r = CertRenewer(current=lambda: None, issue=lambda reason: asyncio.sleep(0, True),
                        clock=lambda: time.time())
        first = r.report_auth_failure()
        loop.jump_wall(-86400)
        await asyncio.sleep(301)
        second = r.report_auth_failure()
        return first, second

    assert run(main, monkeypatch=monkeypatch) == (True, True)


def test_sgcc_request_pacing_ignores_a_backward_wall_clock_jump(tmp_path):
    """Request pacing reserved the next slot in wall time: after the clock stepped back a day,
    the next request slept for that whole day (in the executor thread)."""
    from unihome.platforms.sgcc.client import SGCCApi

    wall = [1_700_000_000.0]
    slept: list[float] = []
    api = SGCCApi("13800000000", "secret", transport=lambda *a: (200, "{}"),
                  state_path=tmp_path / "s.json", sleep=slept.append, clock=lambda: wall[0],
                  gap_range=(1.0, 1.0))
    api._send("x", b"{}", {})
    wall[0] -= 86400
    api._send("x", b"{}", {})
    assert max(slept, default=0.0) <= 1.0, slept
