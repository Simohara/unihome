"""The poll loop: off by default, opt-in, bounded rate, backoff, history never answered, one
answer per speaker, XiaoAI silenced, timeouts, no text in the status."""
from __future__ import annotations

import asyncio

import pytest

from unihome.voice import xiaoai_bridge as xb
from unihome.voice.mina import MinaAuthError, MinaDevice, MinaError, Record
from unihome.voice.xiaoai_bridge import (
    ANSWER_EMPTY,
    ANSWER_FAILED,
    BridgeSettings,
    BridgeSettingsError,
    XiaoAiBridge,
    match_trigger,
    parse_settings,
)

D1 = MinaDevice("mina-1", "LX06", "3001", "spk1")
D2 = MinaDevice("mina-2", "L05C", "3002", "spk2")


class FakeClient:
    def __init__(self) -> None:
        self.ok = True
        self.devices = [D1, D2]
        self.records: dict[str, list[Record]] = {"mina-1": [], "mina-2": []}
        self.calls: list[tuple] = []
        self.conv_errors: list[BaseException] = []
        self.list_errors: list[BaseException] = []

    async def available(self):
        self.calls.append(("available",))
        return self.ok

    async def device_list(self):
        self.calls.append(("device_list",))
        if self.list_errors:
            raise self.list_errors.pop(0)
        return list(self.devices)

    async def conversations(self, dev, *, limit=2):
        self.calls.append(("conv", dev.device_id))
        if self.conv_errors:
            raise self.conv_errors.pop(0)
        return sorted(self.records[dev.device_id], key=lambda r: r.time_ms)[-limit:]

    async def pause(self, dev):
        self.calls.append(("pause", dev.device_id))
        return True

    async def tts(self, dev, text):
        self.calls.append(("tts", dev.device_id, text))
        return True

    def net(self):
        return [c for c in self.calls if c[0] != "available"]


class Clock:
    def __init__(self) -> None:
        self.t = 1000.0

    def __call__(self) -> float:
        return self.t


def make(client=None, ask=None, **kw):
    client = client or FakeClient()
    asked: list[tuple[str, str]] = []

    async def default_ask(text, did):
        asked.append((text, did))
        return f"好的:{text}"

    clock = Clock()
    b = XiaoAiBridge(client, ask=ask or default_ask, clock=clock, **kw)
    return b, client, asked, clock


async def settle():
    for _ in range(20):
        await asyncio.sleep(0)


def on(*dids, **kw):
    return BridgeSettings(enabled=True, speakers=tuple(dids), **kw)


# ------------------------------------------------------------------ settings

def test_defaults_are_off():
    s = parse_settings(None)
    assert s == BridgeSettings() and s.enabled is False and s.speakers == ()
    assert s.triggers == ("管家",) and s.active is False


def test_parse_settings_validates_and_clamps():
    s = parse_settings({"enabled": True, "triggers": [" 管家，", "管家", "阿福"],
                        "interval_s": 0.1, "speakers": ["3001", "3001 "]})
    assert s.triggers == ("管家", "阿福") and s.interval_s == xb.MIN_INTERVAL_S
    assert s.speakers == ("3001",)
    assert parse_settings({"interval_s": 1e9}).interval_s == xb.MAX_INTERVAL_S
    bad = [{"enabled": "yes"}, {"interval_s": "2"}, {"interval_s": float("nan")},
           {"interval_s": True}, {"triggers": []}, {"triggers": ["x" * 9]}, {"triggers": [1]},
           {"triggers": ["a"] * 6}, {"speakers": "3001"}, {"speakers": [""]},
           {"speakers": [str(i) for i in range(xb.MAX_SPEAKERS + 1)]}, {"stop_xiaoai": 1}]
    for raw in bad:
        with pytest.raises(BridgeSettingsError):
            parse_settings(raw)
        # a bad stored value falls back to the default instead of failing
        assert parse_settings(raw, strict=False).enabled is False
    assert parse_settings({"speakers": 5, "enabled": True}, strict=False).speakers == ()


def test_round_trip_store():
    s = on("3001", triggers=("管家", "阿福"), interval_s=3.0, stop_xiaoai=False)
    assert parse_settings(s.to_store()) == s


@pytest.mark.parametrize("query,cmd", [
    ("管家打开客厅灯", "打开客厅灯"), ("管家，打开客厅灯。", "打开客厅灯"), ("  管家 关灯", "关灯"),
    ("管家", ""), ("管家！", ""), ("打开客厅灯", None), ("小管家开灯", None), ("", None),
])
def test_match_trigger(query, cmd):
    assert match_trigger(query, ("管家",)) == cmd


def test_match_trigger_longest_first():
    assert match_trigger("管家婆开灯", ("管家", "管家婆")) == "开灯"


# ------------------------------------------------------------------ off / opt-in

async def test_nothing_runs_when_off_or_no_speaker():
    b, c, asked, _ = make()
    b.configure(BridgeSettings())
    b.configure(BridgeSettings(enabled=True))             # enabled but nobody opted in
    b.configure(BridgeSettings(speakers=("3001",)))      # opted in but bridge off
    await settle()
    assert b.running is False and b.state == "off" and c.calls == []


async def test_last_speaker_off_ends_the_loop():
    b, c, _, _ = make()
    b.configure(on("3001"))
    await settle()
    assert b.running
    b.configure(on())
    await settle()
    assert not b.running and b.state == "off"
    n = len(c.calls)
    await settle()
    assert len(c.calls) == n
    await b.async_stop()


# ------------------------------------------------------------------ rounds

async def test_history_is_never_answered_then_new_trigger_is():
    b, c, asked, _ = make()
    c.records["mina-1"] = [Record(100, "管家开灯")]           # already there before opt-in
    b.settings = on("3001")
    b.configure(b.settings)
    b._loop_task.cancel()
    assert await b._round() == xb.DEFAULT_INTERVAL_S
    await settle()
    assert asked == []
    c.records["mina-1"].append(Record(200, "今天天气怎么样"))  # not for us
    c.records["mina-1"].append(Record(300, "管家，把客厅灯关了"))
    await b._round()
    await settle()
    assert asked == [("把客厅灯关了", "3001")]
    assert ("pause", "mina-1") in c.calls
    assert c.calls[-1] == ("tts", "mina-1", "好的:把客厅灯关了")
    st = b.status()
    assert st["speakers"]["3001"]["answered"] == 1
    assert "把客厅灯关了" not in repr(st) and "开灯" not in repr(st)    # no text kept
    await b.async_stop()


async def test_only_opted_in_speakers_are_polled():
    b, c, _, _ = make()
    b.configure(on("3002"))
    b._loop_task.cancel()
    await b._round()
    assert [x for x in c.net() if x[0] == "conv"] == [("conv", "mina-2")]
    await b.async_stop()


async def test_round_delay_is_bounded_by_speaker_count():
    b, c, _, _ = make()
    dids = tuple(f"x{i}" for i in range(xb.MAX_SPEAKERS))
    b.configure(on(*dids, interval_s=1.0))
    b._loop_task.cancel()
    assert b._round_s() == xb.PER_SPEAKER_S * xb.MAX_SPEAKERS
    b.configure(on("3001", interval_s=5.0))
    b._loop_task.cancel()
    assert b._round_s() == 5.0
    await b.async_stop()


async def test_unknown_speaker_device_list_refresh_is_rate_limited():
    b, c, _, clock = make()
    b.configure(on("9999"))
    b._loop_task.cancel()
    await b._round()
    await b._round()
    assert [x for x in c.net() if x[0] == "device_list"] == [("device_list",)]
    clock.t += xb.DEVICE_LIST_MIN_GAP_S
    await b._round()
    assert len([x for x in c.net() if x[0] == "device_list"]) == 2
    assert not any(x[0] == "conv" for x in c.net())
    await b.async_stop()


async def test_failing_speaker_backs_off_exponentially_to_cap():
    b, c, _, clock = make()
    b.configure(on("3001"))
    b._loop_task.cancel()
    gaps = []
    for _ in range(12):
        c.conv_errors.append(MinaError("boom"))
        await b._round()
        sp = b._speakers["3001"]
        gaps.append(sp.next_at - clock.t)
        clock.t = sp.next_at
    assert gaps[:3] == [4.0, 8.0, 16.0] and max(gaps) == xb.MAX_BACKOFF_S
    convs = len([x for x in c.net() if x[0] == "conv"])
    await b._round()                              # still waiting: no request
    clock.t += 1
    assert len([x for x in c.net() if x[0] == "conv"]) == convs + 1   # due again -> one request
    assert b._speakers["3001"].fails == 0
    assert b.status()["speakers"]["3001"]["errors"] == {"MinaError": 12}
    await b.async_stop()


async def test_auth_failure_stops_polling_for_a_long_time():
    b, c, _, _ = make()
    b.configure(on("3001", "3002"))
    b._loop_task.cancel()
    c.conv_errors.append(MinaAuthError("rejected"))
    assert await b._round() == xb.AUTH_BACKOFF_S
    assert b.state == "auth_failed"
    assert [x for x in c.net() if x[0] == "conv"] == [("conv", "mina-1")]   # mina-2 not tried
    c.list_errors.append(MinaAuthError("x"))
    b._devices_at = None
    assert await b._round() == xb.AUTH_BACKOFF_S
    await b.async_stop()


async def test_device_list_error_backs_off():
    b, c, _, _ = make()
    b.configure(on("3001"))
    b._loop_task.cancel()
    c.list_errors.append(MinaError("x"))
    assert await b._round() == 30.0 and b.state == "backoff"
    await b.async_stop()


async def test_no_session_means_no_network():
    b, c, _, _ = make()
    c.ok = False
    b.configure(on("3001"))
    b._loop_task.cancel()
    assert await b._round() == xb.NO_SESSION_RETRY_S
    assert b.state == "no_session" and c.net() == []

    async def boom():
        raise RuntimeError("x")

    c.available = boom
    assert await b._round() == xb.NO_SESSION_RETRY_S
    await b.async_stop()


# ------------------------------------------------------------------ answers

async def _primed(b, c, did="3001"):
    b.configure(on(did, *(() if did == "3001" else ())))
    b._loop_task.cancel()
    await b._round()


async def test_one_answer_at_a_time_and_drops_extra_triggers():
    gate = asyncio.Event()
    asked = []

    async def slow_ask(text, did):
        asked.append(text)
        await gate.wait()
        return "ok"

    b, c, _, _ = make(ask=slow_ask)
    await _primed(b, c)
    c.records["mina-1"].append(Record(10, "管家一"))
    await b._round()
    await settle()
    c.records["mina-1"].append(Record(20, "管家二"))
    await b._round()
    await settle()
    assert asked == ["一"] and b.status()["speakers"]["3001"]["dropped"] == 1
    assert b.status()["speakers"]["3001"]["busy"] is True
    gate.set()
    await settle()
    assert b.status()["speakers"]["3001"]["answered"] == 1
    await b.async_stop()


async def test_only_trigger_word_gets_ready_answer_without_ai():
    b, c, asked, _ = make()
    await _primed(b, c)
    c.records["mina-1"].append(Record(10, "管家"))
    await b._round()
    await settle()
    assert asked == [] and c.calls[-1] == ("tts", "mina-1", ANSWER_EMPTY)
    await b.async_stop()


async def test_ai_failure_speaks_fixed_apology():
    async def bad(text, did):
        raise RuntimeError("secret detail sk-xyz")

    b, c, _, _ = make(ask=bad)
    await _primed(b, c)
    c.records["mina-1"].append(Record(10, "管家开灯"))
    await b._round()
    await settle()
    assert c.calls[-1] == ("tts", "mina-1", ANSWER_FAILED)
    assert b.status()["speakers"]["3001"]["errors"] == {"ask_RuntimeError": 1}
    await b.async_stop()


async def test_ai_timeout(monkeypatch):
    monkeypatch.setattr(xb, "ASK_TIMEOUT_S", 0.01)

    async def hang(text, did):
        await asyncio.sleep(10)

    b, c, _, _ = make(ask=hang)
    await _primed(b, c)
    c.records["mina-1"].append(Record(10, "管家开灯"))
    await b._round()
    for _ in range(50):
        await asyncio.sleep(0.005)
        if c.calls[-1][0] == "tts":
            break
    assert c.calls[-1] == ("tts", "mina-1", ANSWER_FAILED)
    assert b.status()["speakers"]["3001"]["errors"] == {"ask_TimeoutError": 1}
    await b.async_stop()


async def test_stop_xiaoai_off_never_pauses_and_custom_speak_is_used():
    spoken = []

    async def speak(did, dev, text):
        spoken.append((did, dev.device_id, text))

    b, c, _, _ = make(speak=speak)
    b.configure(on("3001", stop_xiaoai=False))
    b._loop_task.cancel()
    await b._round()
    c.records["mina-1"].append(Record(10, "管家开灯"))
    await b._round()
    await settle()
    assert not any(x[0] in ("pause", "tts") for x in c.calls)
    assert spoken == [("3001", "mina-1", "好的:开灯")]
    await b.async_stop()


async def test_keep_quiet_pauses_while_ai_thinks():
    gate = asyncio.Event()
    naps = []

    async def fake_sleep(d):
        naps.append(d)
        await asyncio.sleep(0)

    async def ask(text, did):
        await gate.wait()
        return "ok"

    b, c, _, _ = make(ask=ask, sleep=fake_sleep)
    await _primed(b, c)
    c.records["mina-1"].append(Record(10, "管家开灯"))
    await b._round()
    await settle()
    assert [x for x in c.calls if x[0] == "pause"] == [("pause", "mina-1")] * 3
    assert naps[:2] == [1.0, 1.5]
    gate.set()
    await settle()
    assert [x[0] for x in c.calls[-2:]] == ["pause", "tts"]      # one more pause, then speak
    await b.async_stop()


async def test_speak_failure_is_counted_not_raised():
    async def speak(did, dev, text):
        raise MinaError("x")

    b, c, _, _ = make(speak=speak)
    await _primed(b, c)
    c.records["mina-1"].append(Record(10, "管家开灯"))
    await b._round()
    await settle()
    st = b.status()["speakers"]["3001"]
    assert st["answered"] == 0 and st["errors"] == {"speak_MinaError": 1}

    b2, c2, _, _ = make()
    await _primed(b2, c2)

    async def refuse(dev, text):
        return False

    c2.tts = refuse
    c2.records["mina-1"].append(Record(10, "管家开灯"))
    await b2._round()
    await settle()
    assert b2.status()["speakers"]["3001"]["errors"] == {"speak_MinaError": 1}
    await b.async_stop()
    await b2.async_stop()


# ------------------------------------------------------------------ the real loop

async def test_loop_runs_rounds_and_settings_change_wakes_it():
    naps = []
    release = asyncio.Event()

    async def fake_sleep(d):
        naps.append(d)
        await release.wait()

    b, c, _, _ = make(sleep=fake_sleep)
    b.configure(on("3001", interval_s=7.0))
    await settle()
    assert naps == [7.0] and [x for x in c.net() if x[0] == "conv"] == [("conv", "mina-1")]
    b.configure(on("3001", "3002", interval_s=7.0))         # wakes the nap at once
    await settle()
    assert naps == [7.0, 7.0]
    assert [x for x in c.net() if x[0] == "conv"][-2:] == [("conv", "mina-1"), ("conv", "mina-2")]
    await b.async_stop()
    assert not b.running and b.state == "off"
    # after stop, configure never restarts it
    b.configure(on("3001"))
    await settle()
    assert not b.running


async def test_async_stop_cancels_answer_tasks():
    gate = asyncio.Event()

    async def ask(text, did):
        await gate.wait()

    b, c, _, _ = make(ask=ask)
    await _primed(b, c)
    c.records["mina-1"].append(Record(10, "管家开灯"))
    await b._round()
    await settle()
    task = b._speakers["3001"].task
    await b.async_stop()
    assert task.cancelled() or task.done()
    assert not any(x[0] == "tts" for x in c.calls)


async def test_speakers_lists_and_remembers():
    b, c, _, _ = make()
    devs = await b.speakers()
    assert [d.miot_did for d in devs] == ["3001", "3002"]
    assert b.status()["speakers"] == {}
    b.configure(on("3001"))
    assert b.status()["speakers"]["3001"]["known"] is True
    await b.async_stop()
