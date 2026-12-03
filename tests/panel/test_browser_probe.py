"""The devices page in a real headless Chrome (R11 ui5): pushes patch single cards, nothing else moves.

Runs frontend/demo.html on 127.0.0.1 with fake data through ``scripts/ui_probe.py`` and skips when no
Chrome or chrome-headless-shell is installed.
"""
from __future__ import annotations

import asyncio
import importlib.util
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
pytest.importorskip("aiohttp")


def _load():
    sys.path.insert(0, str(ROOT / "scripts"))
    try:
        spec = importlib.util.spec_from_file_location("ui_probe", ROOT / "scripts" / "ui_probe.py")
        mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(mod)
    finally:
        sys.path.remove(str(ROOT / "scripts"))
    return mod


@pytest.fixture(scope="module")
def probe():
    mod = _load()
    try:
        exe = mod.ui_shots._browser("")
    except SystemExit:
        pytest.skip("no chrome-headless-shell or Chrome installed")
    return mod, exe


def _run_or_skip(coro):
    try:
        return asyncio.run(coro)
    except RuntimeError as e:
        if "debugging port" in str(e) or "chrome" in str(e).lower():
            pytest.skip(f"headless Chrome could not start on this host: {e}")
        raise


def test_scroll_focus_text_and_dialog_survive_100_pushes(probe):
    mod, exe = probe
    res = _run_or_skip(mod.run_survive(mod.FE, 120, 100, exe))
    assert res["ok"], res
    assert res["mid_scroll_drift_max"] == 0, res
    assert res["dialog_settings_scroll_ok"] is True, res
    assert res["search_failures"] == [] and res["card_focus_failures"] == [] and res["dialog_failures"] == []
    assert res["dialog_open_before"] and res["dialog_open_after"]
    # each push touches at most one card (the search box filters the list, so many pushes touch none)
    assert res["search_cards_replaced_max"] <= 2, res
    # the patched page is the page a full repaint would give
    assert res["same_as_full_repaint"] is True


def test_layout_changes_repaint_correctly(probe):
    mod, exe = probe
    res = _run_or_skip(mod.run_layout(mod.FE, 40, exe))
    assert res["layout_failures"] == []
