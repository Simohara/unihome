"""A fake Xiaomi account server + XiaoAI (Mina) cloud on 127.0.0.1, for the xiaoai1 lane.

Nothing here reaches the real Xiaomi cloud, the live HA or a device. All secrets are obviously
fake values.
"""
from __future__ import annotations

import json
from typing import Any

import aiohttp
import pytest
from aiohttp import web

from unihome.voice.mina import (
    AccountSession,
    MinaClient,
    MinaDevice,
    PassTokenExchange,
    client_sign,
)

FAKE_PASS = "fake-pass-token-not-real"
FAKE_SSEC = "fake-ssecurity-AAAA"
FAKE_ST = "fake-service-token-0001"
FAKE_NONCE = 123456789


class FakeMina:
    """State + request log of the fake cloud. Tests change ``records`` / flags and read logs."""

    def __init__(self) -> None:
        self.requests: list[tuple[str, dict[str, str], dict[str, str]]] = []
        self.devices: list[dict[str, Any]] = [
            {"deviceID": "mina-1", "hardware": "LX06", "miotDID": "3001", "name": "小爱音箱Pro",
             "alias": "客厅小爱"},
            {"deviceID": "mina-2", "hardware": "L05C", "miotDID": "3002", "name": "小爱音箱"},
        ]
        self.records: dict[str, list[dict[str, Any]]] = {"mina-1": [], "mina-2": []}
        self.ubus: list[dict[str, str]] = []
        self.service_token = FAKE_ST
        self.mints = 0
        self.pass_valid = True
        self.reject_next = 0            # answer 401 to this many Mina requests
        self.fail_next = 0              # answer 500 to this many Mina requests
        self.big_reply = False
        self.base = ""

    def add_record(self, device_id: str, time_ms: int, query: str, answer: str = "") -> None:
        row: dict[str, Any] = {"time": time_ms, "query": query, "requestId": f"r{time_ms}"}
        if answer:
            row["answers"] = [{"type": "TTS", "tts": {"text": answer}}]
        self.records[device_id].append(row)

    def mina_requests(self, path: str) -> list[tuple[str, dict[str, str], dict[str, str]]]:
        return [r for r in self.requests if r[0] == path]

    # ----------------------------------------------------------- handlers
    def _log(self, request: web.Request, form: dict[str, str] | None = None) -> None:
        self.requests.append((request.path, dict(request.query), dict(request.cookies)))
        if form is not None:
            self.ubus.append(form)

    def _gate(self, request: web.Request) -> web.Response | None:
        if self.reject_next > 0:
            self.reject_next -= 1
            return web.Response(status=401, text="auth")
        if self.fail_next > 0:
            self.fail_next -= 1
            return web.Response(status=500, text="boom")
        if request.cookies.get("serviceToken") != self.service_token:
            return web.Response(status=401, text="auth")
        return None

    async def service_login(self, request: web.Request) -> web.Response:
        self._log(request)
        assert request.query.get("sid") == "micoapi"
        if not self.pass_valid or request.cookies.get("passToken") != FAKE_PASS:
            body = {"code": 70016, "desc": "login required"}
        else:
            body = {"code": 0, "userId": 42, "nonce": FAKE_NONCE, "ssecurity": FAKE_SSEC,
                    "location": f"{self.base}/sts?d=x"}
        return web.Response(text="&&&START&&&" + json.dumps(body))

    async def sts(self, request: web.Request) -> web.Response:
        self._log(request)
        r = web.Response(text="ok")
        if request.query.get("clientSign") == client_sign(FAKE_NONCE, FAKE_SSEC):
            self.mints += 1
            r.set_cookie("serviceToken", self.service_token)
        return r

    async def device_list(self, request: web.Request) -> web.Response:
        self._log(request)
        return self._gate(request) or web.json_response({"code": 0, "data": self.devices})

    async def conversation(self, request: web.Request) -> web.Response:
        self._log(request)
        gate = self._gate(request)
        if gate is not None:
            return gate
        if self.big_reply:
            return web.Response(text="x" * (300 * 1024))
        dev = request.cookies.get("deviceId", "")
        limit = int(request.query.get("limit", "2"))
        rows = sorted(self.records.get(dev, []), key=lambda r: -r["time"])[:limit]
        return web.json_response({"code": 0, "data": json.dumps({"records": rows})})

    async def remote_ubus(self, request: web.Request) -> web.Response:
        form = {k: str(v) for k, v in (await request.post()).items()}
        self._log(request, form)
        return self._gate(request) or web.json_response(
            {"code": 0, "data": {"code": 0, "info": "{}"}})


@pytest.fixture
async def fake_mina():
    fm = FakeMina()
    app = web.Application()
    app.router.add_get("/pass/serviceLogin", fm.service_login)
    app.router.add_get("/sts", fm.sts)
    app.router.add_get("/admin/v2/device_list", fm.device_list)
    app.router.add_get("/device_profile/v2/conversation", fm.conversation)
    app.router.add_post("/remote/ubus", fm.remote_ubus)
    runner = web.AppRunner(app)
    await runner.setup()
    site = web.TCPSite(runner, "127.0.0.1", 0)
    await site.start()
    port = site._server.sockets[0].getsockname()[1]
    fm.base = f"http://127.0.0.1:{port}"
    try:
        yield fm
    finally:
        await runner.cleanup()


@pytest.fixture
async def http():
    s = aiohttp.ClientSession(cookie_jar=aiohttp.DummyCookieJar())
    try:
        yield s
    finally:
        await s.close()


def account(pass_token: str = FAKE_PASS) -> AccountSession:
    return AccountSession(user_id="42", pass_token=pass_token)


def make_client(http, fm: FakeMina, source=None, clock=None) -> MinaClient:
    async def default_source():
        return account()

    tokens = PassTokenExchange(http, source or default_source, account_base=fm.base)
    kw = {"clock": clock} if clock is not None else {}
    return MinaClient(http, tokens, api_base=fm.base, profile_base=fm.base, **kw)


def dev(i: int = 1) -> MinaDevice:
    return MinaDevice(device_id=f"mina-{i}", hardware="LX06" if i == 1 else "L05C",
                      miot_did=f"300{i}", name=f"spk{i}")
