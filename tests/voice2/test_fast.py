"""Fast path: simple on/off/brightness/temperature commands answer without the model."""
from __future__ import annotations

import pytest

from tests.ai1.conftest import (  # noqa: F401  (fixtures)
    SPECS,
    FakeHub,
    _prop,
    _svc,
    fake_ai,
    session,
    spec_doc,
)
from unihome.ai.catalog import build_catalog, device_from_spec
from unihome.ai.client import ChatClient
from unihome.ai.executor import Executor
from unihome.ai.fast import fast_plan, normalize, zh_int
from unihome.ai.service import SYSTEM_PROMPT, AiService
from unihome.core.spec import parse_spec
from unihome.core.types import PropKey

# an air conditioner (not a risky class) with on + target temperature
SPECS["ac"] = spec_doc("air-conditioner", [_svc(2, "air-conditioner", [
    _prop(1, "on", "bool"),
    _prop(2, "target-temperature", "float", range=(16, 30, 1), unit="celsius"),
])])
# a lamp whose brightness runs 0..255
SPECS["lamp255"] = spec_doc("light", [_svc(2, "light", [
    _prop(1, "on", "bool"),
    _prop(2, "brightness", "uint8", range=(0, 255, 1)),
])])
# a plug with an indicator light that also has an "on" (the real plug fixture has both)
SPECS["outlet2"] = spec_doc("outlet", [
    _svc(2, "switch", [_prop(1, "on", "bool")]), _svc(3, "indicator-light", [_prop(1, "on", "bool")])])
# a plug that is only a switch
SPECS["plug"] = spec_doc("outlet", [_svc(2, "switch", [_prop(1, "on", "bool")])])
SPECS["dual"] = spec_doc("outlet", [_svc(2, "switch", [_prop(1, "on", "bool")]),
                                    _svc(3, "switch", [_prop(1, "on", "bool")])])

HOME = [  # did, kind, name, room
    ("1", "light", "台灯", "书房"),
    ("2", "plug", "灯", "客厅"),
    ("3", "plug", "灯", "卧室"),
    ("4", "fan", "Ceiling Fan", "客厅"),
    ("5", "ac", "空调", "卧室"),
    ("6", "heater", "Space Heater", "书房"),
    ("7", "lock", "Front Door", ""),
    ("8", "sensor", "Study Thermo", "书房"),
    ("9", "lamp255", "Big Lamp", ""),
    ("10", "light", "Light 2", ""),
    ("11", "light", "Light 22", ""),
    ("12", "plug", "A+B (new)", ""),
    ("13", "outlet2", "Wall Plug", ""),
]


def catalog(rows=HOME):
    return build_catalog([device_from_spec(did, name, parse_spec(SPECS[kind]), room=room)
                          for did, kind, name, room in rows])


CAT = catalog()


def step(text, cat=CAT):
    fp = fast_plan(text, cat)
    if fp is None:
        return None
    assert len(fp.plan.steps) == 1
    s = fp.plan.steps[0]
    return s.did, s.target, s.value


@pytest.mark.parametrize("text,want", [
    # on / off, Chinese
    ("打开台灯", ("1", "light.on", True)),
    ("开台灯", ("1", "light.on", True)),
    ("请帮我把台灯打开吧", ("1", "light.on", True)),
    ("把台灯关掉", ("1", "light.on", False)),
    ("台灯关闭", ("1", "light.on", False)),
    ("关了台灯", ("1", "light.on", False)),
    ("打开卧室的空调", ("5", "air-conditioner.on", True)),
    ("关闭空调。", ("5", "air-conditioner.on", False)),
    ("打开 ceiling fan", ("4", "fan.on", True)),
    # on / off, English
    ("Turn on the ceiling fan", ("4", "fan.on", True)),
    ("please turn the ceiling fan off", ("4", "fan.on", False)),
    ("switch off my ceiling fan!", ("4", "fan.on", False)),
    ("ceiling fan on", ("4", "fan.on", True)),
    ("Switch the Ceiling Fan on, please.", ("4", "fan.on", True)),
    # brightness
    ("把台灯亮度调到50", ("1", "light.brightness", 50)),
    ("台灯亮度调到百分之五十", ("1", "light.brightness", 50)),
    ("台灯调到 30%", ("1", "light.brightness", 30)),
    ("台灯设为二十", ("1", "light.brightness", 20)),
    ("台灯亮度 80", ("1", "light.brightness", 80)),
    ("set the 台灯 brightness to 70%", ("1", "light.brightness", 70)),
    ("dim 台灯 to 15 percent", ("1", "light.brightness", 15)),
    ("set 台灯 to 40", ("1", "light.brightness", 40)),
    ("brightness of 台灯 to 60", ("1", "light.brightness", 60)),
    ("set Big Lamp brightness to 50%", ("9", "light.brightness", 128)),       # 0..255 scale
    ("set Big Lamp brightness to 200", ("9", "light.brightness", 200)),
    # temperature
    ("空调调到26度", ("5", "air-conditioner.target-temperature", 26)),
    ("把空调温度设为二十四", ("5", "air-conditioner.target-temperature", 24)),
    ("空调调到 26", ("5", "air-conditioner.target-temperature", 26)),       # bare number: AC has no brightness
    ("卧室空调调到二十六度", ("5", "air-conditioner.target-temperature", 26)),
    ("set the 空调 to 22 degrees", ("5", "air-conditioner.target-temperature", 22)),
    ("set 空调 temperature to 25", ("5", "air-conditioner.target-temperature", 25)),
    ("set 空调 to 23.0", ("5", "air-conditioner.target-temperature", 23)),
    ("temperature of 空调 to 21", ("5", "air-conditioner.target-temperature", 21)),
])
def test_simple_commands_are_understood(text, want):
    assert step(text) == want


@pytest.mark.parametrize("text", [
    "", "   ", "台灯", "turn on", "打开", "开",
    "台灯开着吗", "is the ceiling fan on", "what is the 台灯 brightness",           # questions
    "打开台灯和空调", "turn on the ceiling fan and 台灯", "关掉所有灯", "turn off everything",
    "把台灯调亮一点", "make the 台灯 brighter", "空调调高两度", "increase the 空调",  # relative
    "打开台灯然后关掉空调", "打开台灯，五分钟后关闭", "turn on the ceiling fan when I get home",
    "don't turn on the ceiling fan", "别开台灯", "打开台灯 and tell me a joke",
    "开灯",                                            # two devices are named 灯, no room said
    "打开书房的灯",                                    # no 灯 in the study
    "unlock the front door", "open front door", "打开 Front Door", "lock Front Door",
    "把空调调到 50 %", "台灯调到 26 度", "set Space Heater to 50%",                    # unit says the other thing
    "台灯亮度调到 500", "台灯亮度调到 0 点 5", "台灯亮度调到 50.5", "set 台灯 brightness to -5",
    "空调调到 5 度", "空调调到 99",                                                   # out of range
    "Study Thermo on", "打开 Study Thermo", "set Study Thermo to 20",                # read only / not writable
    "空调 25°C", "turn on the desk lamp",                                             # no such device
    "x" * 200,
])
def test_everything_else_goes_to_the_model(text):
    assert step(text) is None


def test_rooms_tell_equal_names_apart():
    assert step("开客厅的灯") == ("2", "switch.on", True)
    assert step("把卧室灯关掉") == ("3", "switch.on", False)
    assert step("turn off 客厅 灯") == ("2", "switch.on", False)
    # a name inside a longer name never matches the shorter device
    both = catalog([("1", "light", "客厅灯", ""), ("2", "plug", "灯", "")])
    assert step("开客厅灯", both) == ("1", "light.on", True)
    assert step("开灯", both) == ("2", "switch.on", True)


def test_names_need_word_edges_and_are_not_patterns():
    assert step("turn on light 22") == ("11", "light.on", True)
    assert step("turn on light 2") == ("10", "light.on", True)
    assert step("turn on a+b (new)") == ("12", "switch.on", True)
    assert step("turn on a b new") is None
    fan = catalog([("1", "fan", "fan", "")])
    assert step("turn on the fan", fan) == ("1", "fan.on", True)
    assert step("turn on the fantastic lights", fan) is None


def test_risky_devices_keep_their_confirm_and_locks_stay_locked():
    fp = fast_plan("turn on Space Heater", CAT)
    assert fp is not None and [s.needs_confirm for s in fp.plan.steps] == [True]
    assert fp.plan.safe_steps == [] and fp.plan.confirm_steps[0].risk == "heater"
    off = fast_plan("turn off Space Heater", CAT)
    assert off is not None and off.plan.steps[0].needs_confirm
    # the temperature of a heater is set the same way, with a confirm
    t = fast_plan("set Space Heater to 24 degrees", CAT)
    assert t is not None and t.plan.steps[0].target == "heater.target-temperature"
    assert t.plan.steps[0].needs_confirm
    # nothing for a lock whatever the words: it has no on/off prop
    for text in ("turn on Front Door", "turn off Front Door", "Front Door on", "关闭 Front Door"):
        assert step(text) is None


def test_a_side_feature_switch_does_not_make_the_device_ambiguous():
    assert step("turn on Wall Plug") == ("13", "switch.on", True)
    twin = catalog([("1", "dual", "Twin", "")])
    assert step("turn on Twin", twin) is None                    # two equal switches: the model decides


def test_no_catalog_no_fast_path():
    assert fast_plan("开台灯", build_catalog([])) is None


def test_number_helpers():
    assert [zh_int(x) for x in ("五", "十", "十五", "二十", "二十五", "一百", "一百二十", "两", "零")] == [
        5, 10, 15, 20, 25, 100, 120, 2, 0]
    assert zh_int("") is None and zh_int("五x") is None
    assert normalize("  Turn ON, the Lamp！ ") == "turn on the lamp"
    assert normalize("５０％") == "50%"           # full-width forms
    assert normalize("set to 23.5. ok.") == "set to 23.5 ok"      # a decimal point stays, a full stop goes


def test_answers_are_plain_in_both_languages():
    fp = fast_plan("打开台灯", CAT)
    assert fp.answer("zh-Hans") == "好的，台灯已打开。" and fp.answer("en") == "Okay, 台灯 is on."
    assert fast_plan("关掉台灯", CAT).answer("zh") == "好的，台灯已关闭。"
    b = fast_plan("台灯亮度调到50", CAT)
    assert b.answer("zh") == "好的，台灯亮度已调到 50。" and b.answer("en") == "Okay, 台灯 brightness is 50."
    t = fast_plan("空调调到26度", CAT)
    assert t.answer("zh") == "好的，空调已调到 26 度。" and t.answer("en") == "Okay, 空调 is set to 26 degrees."


# ------------------------------------------------------------------ in the service


def hub_for(rows):
    h = FakeHub()
    for did, kind, name, _room in rows:
        h.add(did, kind, name, values={(2, 1): False})
    return h


def make(hub, fake_ai, session, *, rows=None, with_client=True):
    client = ChatClient(session, fake_ai.base_url, model="m", retry_delay=0, timeout=5)
    ex = Executor(hub, cooldown_s=0)
    svc = AiService(client=(lambda: client) if with_client else (lambda: None),
                    catalog=lambda: hub.catalog(), executor=ex)
    return svc


@pytest.fixture
def home():
    h = FakeHub()
    h.add("1001", "light", "Desk Lamp", values={(2, 1): False, (2, 2): 40, (2, 3): 0})
    h.add("1004", "heater", "Space Heater", values={(2, 1): False})
    h.add("1003", "lock", "Front Door", values={(2, 1): 0})
    h.add("1005", "fan", "Ceiling Fan", values={(2, 1): False, (2, 2): 1})
    return h


async def test_simple_command_runs_without_calling_the_model(home, fake_ai, session):
    svc = make(home, fake_ai, session)
    out = await svc.command("turn on the desk lamp", lang="en", source="conversation")
    assert fake_ai.requests == [] and out["fast"] is True
    assert out["answer"] == "Okay, Desk Lamp is on."
    assert home.values[PropKey("1001", 2, 1)] is True
    assert [d["target"] for d in out["done"]] == ["light.on"] and out["batch"] == 1
    out = await svc.command("把 Desk Lamp 亮度调到 70", lang="zh-Hans", source="service")
    assert out["answer"] == "好的，Desk Lamp亮度已调到 70。"
    assert home.values[PropKey("1001", 2, 2)] == 70 and fake_ai.requests == []


async def test_works_when_the_ai_service_is_off_or_unreachable(home, fake_ai, session):
    svc = make(home, fake_ai, session, with_client=False)       # no client: AI endpoint missing
    out = await svc.command("turn off desk lamp", lang="en", source="panel")
    assert out["error"] is None and out["fast"] and out["done"]
    # a command that needs the model still reports the missing service
    out = await svc.command("make it cozy in here", lang="en", source="panel")
    assert out["error"] == "ai_disabled" and out["fast"] is False
    assert out["answer"] == "AI control is off."


async def test_audit_and_undo_work_like_any_ai_action(home, fake_ai, session):
    svc = make(home, fake_ai, session)
    await svc.command("turn on desk lamp", lang="en", source="conversation")
    rows = svc.executor.audit()
    assert rows[0]["source"] == "conversation" and rows[0]["ok"] and rows[0]["after"] is True
    assert rows[0]["reason"] == "fast path" and rows[0]["before"] is False
    res = await svc.executor.undo()
    assert res.done and home.values[PropKey("1001", 2, 1)] is False


async def test_risky_device_is_parked_not_run(home, fake_ai, session):
    svc = make(home, fake_ai, session)
    out = await svc.command("turn on Space Heater", lang="en", source="conversation")
    assert fake_ai.requests == [] and out["fast"]
    assert out["done"] == [] and [p["target"] for p in out["pending_confirm"]] == ["heater.on"]
    assert "confirm in the UniHome panel" in out["answer"]
    assert home.values[PropKey("1004", 2, 1)] is False
    res = await svc.confirm(out["plan_id"])
    assert res["done"] and home.values[PropKey("1004", 2, 1)] is True


async def test_lock_is_never_touched_by_the_fast_path(home, fake_ai, session):
    svc = make(home, fake_ai, session)
    fake_ai.reply({"actions": [], "reply": "no"})
    out = await svc.command("open Front Door", lang="en", source="conversation")
    assert out["fast"] is False and len(fake_ai.requests) == 1       # the model got it
    assert home.actions == [] and home.writes == []


async def test_other_requests_still_use_the_model_with_the_same_validation(home, fake_ai, session):
    svc = make(home, fake_ai, session)
    fake_ai.reply({"actions": [{"device": "d1", "prop": "light.on", "value": True}], "reply": "ok"})
    out = await svc.command("turn on the desk lamp and tell me a joke", lang="en", source="conversation")
    assert out["fast"] is False and len(fake_ai.requests) == 1
    assert [d["target"] for d in out["done"]] == ["light.on"]


async def test_steward_prompt_and_custom_prompts_never_use_it(home, fake_ai, session):
    svc = make(home, fake_ai, session)
    assert svc.try_fast("turn on desk lamp", source="steward") is None
    assert svc.try_fast("turn on desk lamp", system="other prompt") is None
    assert svc.try_fast("turn on desk lamp", system=SYSTEM_PROMPT) is not None
    svc.fast_enabled = False
    assert svc.try_fast("turn on desk lamp") is None
    fake_ai.reply({"actions": [{"device": "d1", "prop": "light.on", "value": True}]})
    out = await svc.command("turn on desk lamp", lang="en", source="conversation")
    assert out["fast"] is False and len(fake_ai.requests) == 1


async def test_dry_run_previews_the_fast_plan_and_confirm_runs_it(home, fake_ai, session):
    svc = make(home, fake_ai, session)
    out = await svc.command("set desk lamp brightness to 20%", lang="en", source="panel", dry_run=True)
    assert out["fast"] and out["plan_id"] and out["done"] == [] and fake_ai.requests == []
    assert out["answer"] == "Okay, Desk Lamp brightness is 20."
    assert home.writes == []
    res = await svc.confirm(out["plan_id"])
    assert res["done"] and home.values[PropKey("1001", 2, 2)] == 20


async def test_only_allowed_devices_are_reachable(home, fake_ai, session):
    client = ChatClient(session, fake_ai.base_url, model="m", retry_delay=0, timeout=5)
    svc = AiService(client=lambda: client, catalog=lambda: home.catalog(["1005"]),
                    executor=Executor(home, cooldown_s=0))
    fake_ai.reply({"actions": [], "reply": "none"})
    out = await svc.command("turn on desk lamp", lang="en", source="conversation")
    assert out["fast"] is False and home.writes == []        # the lamp is not allowed: the model path
    out = await svc.command("turn on ceiling fan", lang="en", source="conversation")
    assert out["fast"] and home.values[PropKey("1005", 2, 1)] is True


async def test_repeated_command_is_not_held_by_the_cooldown_but_the_rate_limit_applies(home, fake_ai, session):
    client = ChatClient(session, fake_ai.base_url, model="m", retry_delay=0, timeout=5)
    ex = Executor(home, cooldown_s=60.0, rate_per_min=3)
    svc = AiService(client=lambda: client, catalog=lambda: home.catalog(), executor=ex)
    a = await svc.command("turn on desk lamp", lang="en", source="conversation")
    b = await svc.command("turn off desk lamp", lang="en", source="conversation")
    assert a["done"] and b["done"] and home.values[PropKey("1001", 2, 1)] is False
    await svc.command("turn on desk lamp", lang="en", source="conversation")
    c = await svc.command("turn off desk lamp", lang="en", source="conversation")      # the 4th in a minute
    assert c["done"] == [] and c["skipped"][0]["why"] == "rate limit" and "not run" in c["answer"]
    ex.enabled = False
    d = await svc.command("turn off ceiling fan", lang="en", source="conversation")
    assert d["done"] == [] and d["skipped"][0]["why"] == "AI actions are switched off"


async def test_the_model_path_keeps_its_device_cooldown(home, fake_ai, session):
    client = ChatClient(session, fake_ai.base_url, model="m", retry_delay=0, timeout=5)
    svc = AiService(client=lambda: client, catalog=lambda: home.catalog(),
                    executor=Executor(home, cooldown_s=60.0))
    for want in (True, False):
        fake_ai.reply({"actions": [{"device": "d1", "prop": "light.on", "value": want}]})
    a = await svc.command("lamp please", lang="en", source="conversation")
    b = await svc.command("lamp again", lang="en", source="conversation")
    assert a["done"] and b["skipped"][0]["why"] == "device cooldown"


async def test_a_bug_in_the_shortcut_falls_back_to_the_model(home, fake_ai, session, monkeypatch):
    import unihome.ai.service as mod

    def boom(*a, **k):
        raise RuntimeError("bug")

    monkeypatch.setattr(mod, "fast_plan", boom)
    svc = make(home, fake_ai, session)
    fake_ai.reply({"actions": [{"device": "d1", "prop": "light.on", "value": True}]})
    out = await svc.command("turn on desk lamp", lang="en", source="conversation")
    assert out["fast"] is False and out["done"]
