"""Executor: confirm gate, cooldown, rate limit, kill switch, audit and undo."""
from __future__ import annotations

from unihome.ai.executor import Executor
from unihome.ai.plan import validate_plan
from unihome.core.types import PropKey

from .conftest import Clock


def _plan(hub, *actions):
    return validate_plan({"actions": list(actions)}, hub.catalog())


async def test_runs_safe_steps_and_audits(hub):
    clk = Clock()
    ex = Executor(hub, clock=clk, wall=lambda: 1.7e9)
    plan = _plan(hub, {"device": "d1", "prop": "light.on", "value": True})
    res = await ex.run(plan.steps, source="conversation", reason="turn the lamp on")
    assert [d["target"] for d in res.done] == ["light.on"]
    assert hub.values[PropKey("1001", 2, 1)] is True
    row = ex.audit()[0]
    assert row["before"] is False and row["after"] is True and row["ok"]
    assert row["source"] == "conversation" and row["reason"] == "turn the lamp on"
    assert set(row) >= {"ts", "batch", "did", "name", "target", "value"}


async def test_risky_needs_panel_confirm(hub):
    ex = Executor(hub)
    plan = _plan(hub, {"device": "d4", "prop": "heater.on", "value": True})
    res = await ex.run(plan.steps, source="conversation")
    assert not res.done and "confirm" in res.skipped[0]["why"]
    # a confirm from a non-panel source does not count
    res = await ex.run(plan.steps, source="conversation", confirm=True)
    assert not res.done
    res = await ex.run(plan.steps, source="steward", confirm=True)
    assert not res.done
    assert hub.writes == []
    res = await ex.run(plan.steps, source="panel", confirm=True)
    assert res.done and hub.values[PropKey("1004", 2, 1)] is True


async def test_device_cooldown(hub):
    clk = Clock()
    ex = Executor(hub, clock=clk, cooldown_s=5)
    on = _plan(hub, {"device": "d1", "prop": "light.on", "value": True}).steps
    off = _plan(hub, {"device": "d1", "prop": "light.on", "value": False}).steps
    assert (await ex.run(on, source="rule:1")).done
    res = await ex.run(off, source="rule:2")
    assert res.skipped[0]["why"] == "device cooldown"
    clk.advance(5)
    assert (await ex.run(off, source="rule:2")).done


async def test_global_rate_limit(hub):
    clk = Clock()
    ex = Executor(hub, clock=clk, cooldown_s=0, rate_per_min=3)
    steps = _plan(hub, {"device": "d1", "prop": "light.brightness", "value": 10}).steps
    for _ in range(3):
        assert (await ex.run(steps, source="steward")).done
        clk.advance(1)
    assert (await ex.run(steps, source="steward")).skipped[0]["why"] == "rate limit"
    clk.advance(60)
    assert (await ex.run(steps, source="steward")).done


async def test_kill_switch(hub):
    ex = Executor(hub)
    ex.enabled = False
    res = await ex.run(_plan(hub, {"device": "d1", "prop": "light.on", "value": True}).steps,
                       source="panel", confirm=True)
    assert not res.done and hub.writes == []
    assert ex.audit()[0]["error"] == "AI actions are switched off"


async def test_device_refuse_and_transport_error_are_audited(hub):
    ex = Executor(hub, cooldown_s=0)
    hub.refuse.add("1001")
    res = await ex.run(_plan(hub, {"device": "d1", "prop": "light.on", "value": True}).steps,
                       source="panel")
    assert not res.done and res.skipped[0]["why"] == "device refused"
    hub.refuse.clear()
    hub.fail.add("1001")
    res = await ex.run(_plan(hub, {"device": "d1", "prop": "light.on", "value": True}).steps,
                       source="panel")
    assert res.skipped[0]["why"] == "RuntimeError"


async def test_undo_restores_before_values(hub):
    clk = Clock()
    ex = Executor(hub, clock=clk)
    steps = _plan(hub, {"device": "d1", "prop": "light.on", "value": True},
                  {"device": "d1", "prop": "light.brightness", "value": 90},
                  {"device": "d1", "action": "light.toggle"}).steps
    ex.cooldown_s = 0
    res = await ex.run(steps, source="conversation")
    assert len(res.done) == 3
    undo = await ex.undo()
    assert {(d["target"], d["value"]) for d in undo.done} == {("light.on", False),
                                                             ("light.brightness", 40)}
    assert any(s["why"] == "cannot be undone" for s in undo.skipped)
    assert hub.values[PropKey("1001", 2, 1)] is False
    assert hub.values[PropKey("1001", 2, 2)] == 40
    # nothing left to undo
    assert ex.last_batch() is None
    again = await ex.undo()
    assert again.done == []


async def test_undo_never_unlocks(hub):
    ex = Executor(hub)
    steps = _plan(hub, {"device": "d3", "prop": "lock.lock-state", "value": "Locked"}).steps
    hub.values[PropKey("1003", 2, 1)] = 1          # it was unlocked before
    assert (await ex.run(steps, source="panel", confirm=True)).done
    undo = await ex.undo()
    assert undo.done == [] and undo.skipped[0]["why"] == "AI never unlocks a lock"
    assert hub.values[PropKey("1003", 2, 1)] == 0


async def test_audit_ring_is_bounded(hub):
    ex = Executor(hub, cooldown_s=0, rate_per_min=10_000, audit_size=5)
    steps = _plan(hub, {"device": "d1", "prop": "light.on", "value": True}).steps
    for _ in range(12):
        await ex.run(steps, source="panel")
    assert len(ex.audit()) == 5
    assert ex.audit(limit=2)[0]["batch"] == 12
