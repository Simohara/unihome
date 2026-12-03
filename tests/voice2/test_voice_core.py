"""Spoken answers and alerts, core part (no Home Assistant): settings parsing and the Speaker."""
from __future__ import annotations

import asyncio

import pytest

from unihome.ai.voice import (
    KIND_ALERT,
    KIND_ANSWER,
    KIND_MEDIA_PLAYER,
    KIND_TEST,
    KIND_XIAOAI,
    SpeakError,
    Speaker,
    VoiceConfig,
    VoiceError,
    VoiceTarget,
    alert_text,
    in_quiet,
    parse_voice,
)

HP = {"kind": "media_player", "id": "media_player.ke_ting", "name": "HomePod"}
NEST = {"kind": "media_player", "id": "media_player.nest_hub"}
XA = {"kind": "xiaoai", "id": "sp1"}


class Clock:
    def __init__(self) -> None:
        self.t = 1000.0

    def __call__(self) -> float:
        return self.t


def cfg(**kw) -> VoiceConfig:
    return parse_voice({"enabled": True, "targets": [HP, NEST, XA], **kw})


def test_voice_is_off_by_default():
    c = parse_voice(None)
    assert c.enabled is False and c.targets == [] and c.mode == "first"
    assert parse_voice({}).enabled is False
    assert parse_voice("junk").enabled is False


def test_parse_round_trip_and_dedup():
    c = parse_voice({"enabled": True, "mode": "all", "tts_entity": "tts.edge_tts",
                     "quiet": {"from": "23:00", "to": "07:00"}, "speak_alerts": False,
                     "targets": [HP, HP, XA]}, strict=True)
    assert [t.id for t in c.targets] == ["media_player.ke_ting", "sp1"]
    again = parse_voice(c.to_dict(), strict=True)
    assert again.to_dict() == c.to_dict()
    assert c.to_dict()["quiet"] == {"from": "23:00", "to": "07:00"}


@pytest.mark.parametrize("raw", [
    "x", {"enabled": "yes"}, {"mode": "random"}, {"targets": "a"}, {"tts_entity": "light.x"},
    {"targets": [{"kind": "media_player", "id": "light.lamp"}]},
    {"targets": [{"kind": "alexa", "id": "x"}]}, {"targets": [{"kind": "xiaoai", "id": ""}]},
    {"targets": [{"kind": "xiaoai", "id": "a b"}]}, {"targets": ["x"]},
    {"targets": [{"kind": "xiaoai", "id": f"d{i}"} for i in range(9)]},
    {"quiet": {"from": "25:00", "to": "07:00"}}, {"quiet": "night"}, {"unknown": 1},
])
def test_strict_rejects_bad_input(raw):
    with pytest.raises(VoiceError):
        parse_voice(raw, strict=True)


def test_stored_data_is_read_leniently():
    c = parse_voice({"enabled": True, "mode": "x", "tts_entity": "bad", "targets": [
        {"kind": "alexa", "id": "x"}, HP, "junk"], "quiet": {"from": "bad", "to": "07:00"}})
    assert c.enabled and c.mode == "first" and c.tts_entity == ""
    assert [t.id for t in c.targets] == ["media_player.ke_ting"] and c.quiet_from == ""


def test_quiet_hours_cross_midnight():
    c = parse_voice({"quiet": {"from": "23:00", "to": "07:00"}})
    assert in_quiet(c, "23:30") and in_quiet(c, "03:00") and not in_quiet(c, "07:00")
    assert not in_quiet(c, "12:00")
    day = parse_voice({"quiet": {"from": "13:00", "to": "15:00"}})
    assert in_quiet(day, "14:00") and not in_quiet(day, "15:00")
    assert not in_quiet(parse_voice({}), "03:00")
    assert not in_quiet(parse_voice({"quiet": {"from": "10:00", "to": "10:00"}}), "10:00")


class Backends:
    def __init__(self, **outcomes) -> None:
        self.calls: list[tuple[str, str, str]] = []
        self.outcomes = outcomes

    def make(self, kind: str):
        async def backend(t: VoiceTarget, text: str, lang: str) -> str:
            self.calls.append((t.id, text, lang))
            out = self.outcomes.get(t.id, "ok")
            if isinstance(out, BaseException):
                raise out
            if callable(out):
                return await out()
            return f"{kind}:{out}"
        return backend


def speaker(b: Backends, **kw) -> Speaker:
    return Speaker({KIND_MEDIA_PLAYER: b.make("mp"), KIND_XIAOAI: b.make("xa")},
                   local_hhmm=kw.pop("hhmm", lambda: "12:00"), **kw)


async def test_disabled_says_nothing():
    b = Backends()
    out = await speaker(b).say(parse_voice({"targets": [HP]}), "hello", "en")
    assert out == {"ok": False, "skipped": "voice_off", "attempts": []} and b.calls == []


async def test_no_targets_and_empty_text():
    b = Backends()
    s = speaker(b)
    assert (await s.say(parse_voice({"enabled": True}), "hi", "en"))["skipped"] == "no_targets"
    assert (await s.say(cfg(), "  \x00 ", "en"))["skipped"] == "empty"
    assert b.calls == []


async def test_first_mode_follows_the_fallback_order():
    b = Backends(**{"media_player.ke_ting": SpeakError("unavailable")})
    s = speaker(b)
    out = await s.say(cfg(), "你好", "zh-Hans")
    assert out["ok"] and [a["id"] for a in out["attempts"]] == ["media_player.ke_ting",
                                                                "media_player.nest_hub"]
    assert out["attempts"][0]["error"] == "unavailable"
    assert out["attempts"][1]["method"] == "mp:ok"
    assert [c[0] for c in b.calls] == ["media_player.ke_ting", "media_player.nest_hub"]
    assert b.calls[0][2] == "zh"                       # the language is reduced to zh or en


async def test_first_mode_stops_after_success():
    b = Backends()
    out = await speaker(b).say(cfg(), "hi", "en")
    assert out["ok"] and len(out["attempts"]) == 1 and len(b.calls) == 1


async def test_all_mode_speaks_everywhere_and_survives_one_failure():
    b = Backends(**{"media_player.nest_hub": RuntimeError("secret-token-123")})
    out = await speaker(b).say(cfg(mode="all"), "hi", "en")
    assert out["ok"] and len(out["attempts"]) == 3
    bad = out["attempts"][1]
    assert bad["ok"] is False and bad["error"] == "RuntimeError"
    assert "secret-token-123" not in repr(out)         # only the exception type is reported


async def test_all_fail_is_reported_not_raised():
    b = Backends(**{"media_player.ke_ting": SpeakError("a"), "media_player.nest_hub": SpeakError("b"),
                    "sp1": SpeakError("c")})
    out = await speaker(b).say(cfg(), "hi", "en")
    assert out["ok"] is False and [a["error"] for a in out["attempts"]] == ["a", "b", "c"]


async def test_slow_target_times_out_and_falls_back():
    async def slow():
        await asyncio.sleep(5)
        return "never"

    b = Backends(**{"media_player.ke_ting": slow})
    out = await speaker(b, attempt_timeout_s=0.05).say(cfg(), "hi", "en")
    assert out["ok"] and out["attempts"][0]["error"] == "timeout"
    assert out["attempts"][1]["ok"]


async def test_unknown_kind_has_no_backend():
    out = await Speaker({}).say(cfg(), "hi", "en")
    assert out["attempts"][0]["error"] == "no_backend"


async def test_text_is_cleaned_and_capped():
    b = Backends()
    await speaker(b).say(cfg(), "a\x07b\n" + "x" * 1000, "en")
    spoken = b.calls[0][1]
    assert len(spoken) == 300 and "\x07" not in spoken and "\n" not in spoken


async def test_test_button_ignores_off_and_answers_flags_and_rate():
    b = Backends()
    c = parse_voice({"targets": [HP], "enabled": False})
    s = speaker(b, rate_per_min=1)
    for _ in range(3):
        assert (await s.say(c, "test", "en", kind=KIND_TEST))["ok"]
    assert len(b.calls) == 3
    only = VoiceTarget("media_player", "media_player.nest_hub")
    out = await s.say(c, "t", "en", kind=KIND_TEST, only=only)
    assert [a["id"] for a in out["attempts"]] == ["media_player.nest_hub"]


async def test_answers_can_be_turned_off_alerts_stay():
    b = Backends()
    s = speaker(b)
    c = cfg(speak_answers=False)
    assert (await s.say(c, "x", "en", kind=KIND_ANSWER))["skipped"] == "answers_off"
    assert (await s.say(c, "x", "en", kind=KIND_ALERT))["ok"]


async def test_alert_gates_quiet_hours_repeat_and_off():
    clock = Clock()
    hhmm = ["12:00"]
    b = Backends()
    s = speaker(b, clock=clock, hhmm=lambda: hhmm[0])
    c = cfg(quiet={"from": "23:00", "to": "07:00"})
    assert (await s.say(c, "heater on", "en", kind=KIND_ALERT))["ok"]
    assert (await s.say(c, "heater on", "en", kind=KIND_ALERT))["skipped"] == "repeat"
    assert (await s.say(c, "fan on", "en", kind=KIND_ALERT))["ok"]
    clock.t += 3601
    assert (await s.say(c, "heater on", "en", kind=KIND_ALERT))["ok"]     # the guard expired
    hhmm[0] = "23:30"
    assert (await s.say(c, "new thing", "en", kind=KIND_ALERT))["skipped"] == "quiet_hours"
    assert (await s.say(c, "an answer", "en", kind=KIND_ANSWER))["ok"]    # answers ignore quiet
    assert (await s.say(cfg(speak_alerts=False), "z", "en", kind=KIND_ALERT))["skipped"] == "alerts_off"


async def test_rate_limit_per_minute():
    clock = Clock()
    b = Backends()
    s = speaker(b, clock=clock, rate_per_min=2)
    c = cfg()
    assert (await s.say(c, "1", "en"))["ok"] and (await s.say(c, "2", "en"))["ok"]
    assert (await s.say(c, "3", "en"))["skipped"] == "rate_limit"
    clock.t += 61
    assert (await s.say(c, "3", "en"))["ok"]
    assert s.last["ok"] is True and s.last["kind"] == KIND_ANSWER


def test_alert_text_only_for_real_news():
    assert alert_text({"answer": "已完成", "done": [{"x": 1}]}) == "已完成"
    assert alert_text({"answer": "confirm", "pending_confirm": [{"x": 1}]}) == "confirm"
    assert alert_text({"answer": "nothing to do", "done": [], "pending_confirm": []}) == ""
    assert alert_text({"answer": "down", "error": "ai_unreachable", "done": [1]}) == ""
