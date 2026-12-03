"""Mina client against the loopback fake: token from the existing session, lists, records,
ubus, re-mint on a rejected session, caps, and no secret in any repr."""
from __future__ import annotations

import base64
import hashlib
import json

import pytest

from tests.xiaoai1.conftest import FAKE_PASS, FAKE_ST, account, dev, make_client
from unihome.voice.mina import (
    MAX_TEXT,
    MinaAuthError,
    MinaError,
    MinaToken,
    PassTokenExchange,
    client_sign,
    parse_records,
)


def test_client_sign_matches_definition():
    want = base64.b64encode(hashlib.sha1(b"nonce=7&sec").digest()).decode()
    assert client_sign(7, "sec") == want


async def test_token_minted_from_pass_token_once_and_cached(http, fake_mina):
    c = make_client(http, fake_mina)
    assert await c.available() is True
    devs = await c.device_list()
    await c.device_list()
    assert fake_mina.mints == 1
    login = fake_mina.mina_requests("/pass/serviceLogin")
    assert len(login) == 1 and login[0][2]["passToken"] == FAKE_PASS
    assert [(d.device_id, d.hardware, d.miot_did, d.name) for d in devs] == [
        ("mina-1", "LX06", "3001", "客厅小爱"), ("mina-2", "L05C", "3002", "小爱音箱")]
    # the Mina calls carry the minted token
    assert fake_mina.mina_requests("/admin/v2/device_list")[0][2]["serviceToken"] == FAKE_ST


async def test_no_account_session_means_no_network(http, fake_mina):
    async def none():
        return None

    c = make_client(http, fake_mina, source=none)
    assert await c.available() is False
    with pytest.raises(MinaAuthError):
        await c.device_list()
    assert fake_mina.requests == []


async def test_expired_pass_token_is_auth_error(http, fake_mina):
    fake_mina.pass_valid = False
    c = make_client(http, fake_mina)
    with pytest.raises(MinaAuthError):
        await c.device_list()
    assert fake_mina.mina_requests("/admin/v2/device_list") == []


async def test_rejected_session_is_reminted_once(http, fake_mina):
    c = make_client(http, fake_mina)
    await c.device_list()
    fake_mina.service_token = "fake-service-token-0002"      # cloud rotated the session
    await c.device_list()
    assert fake_mina.mints == 2
    fake_mina.reject_next = 2
    with pytest.raises(MinaAuthError):
        await c.device_list()


async def test_conversations_oldest_first_and_limited(http, fake_mina):
    fake_mina.add_record("mina-1", 1000, "今天天气", "晴")
    fake_mina.add_record("mina-1", 3000, "管家 开灯")
    fake_mina.add_record("mina-1", 2000, "几点了")
    c = make_client(http, fake_mina, clock=lambda: 5.0)
    recs = await c.conversations(dev(1), limit=2)
    assert [(r.time_ms, r.query) for r in recs] == [(2000, "几点了"), (3000, "管家 开灯")]
    path, query, cookies = fake_mina.mina_requests("/device_profile/v2/conversation")[0]
    assert query == {"source": "dialogu", "hardware": "LX06", "timestamp": "5000", "limit": "2"}
    assert cookies["deviceId"] == "mina-1"


async def test_ubus_pause_and_tts(http, fake_mina):
    c = make_client(http, fake_mina)
    assert await c.pause(dev(1)) is True
    assert await c.tts(dev(2), "好" * (MAX_TEXT + 50)) is True
    p, t = fake_mina.ubus
    assert (p["deviceId"], p["method"], p["path"]) == ("mina-1", "player_play_operation",
                                                       "mediaplayer")
    assert json.loads(p["message"]) == {"action": "pause", "media": "app_ios"}
    assert (t["method"], t["path"]) == ("text_to_speech", "mibrain")
    assert len(json.loads(t["message"])["text"]) == MAX_TEXT


async def test_http_error_and_oversized_reply(http, fake_mina):
    c = make_client(http, fake_mina)
    fake_mina.fail_next = 1
    with pytest.raises(MinaError) as e:
        await c.device_list()
    assert not isinstance(e.value, MinaAuthError)
    fake_mina.big_reply = True
    with pytest.raises(MinaError, match="too large"):
        await c.conversations(dev(1))


async def test_unreachable_cloud_is_mina_error(http):
    async def src():
        return account()

    tokens = PassTokenExchange(http, src, account_base="http://127.0.0.1:9")
    with pytest.raises(MinaError):
        await tokens.token()


def test_parse_records_skips_bad_rows_and_caps_text():
    data = json.dumps({"records": [
        {"time": 5, "query": "x" * (MAX_TEXT + 9), "answers": [{"tts": {"text": "a"}}]},
        {"time": "6", "query": "bad time"}, {"time": 7}, "junk", {"time": True, "query": "b"},
        {"time": 1, "query": "first"},
    ]})
    recs = parse_records(data)
    assert [r.time_ms for r in recs] == [1, 5]
    assert len(recs[1].query) == MAX_TEXT and recs[1].answer == "a"
    assert parse_records(None) == [] and parse_records({"records": None}) == []
    for bad in ("{", "[1]", {"records": "x"}, 5):
        with pytest.raises(MinaError):
            parse_records(bad)


def test_no_secret_in_repr():
    tok = MinaToken(user_id="42", service_token=FAKE_ST)
    acc = account()
    assert FAKE_ST not in repr(tok) and FAKE_PASS not in repr(acc)
