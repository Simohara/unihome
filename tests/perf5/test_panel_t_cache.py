"""perf5: the panel keeps its translated strings instead of copying ~700 keys per read."""
from __future__ import annotations

import shutil
import subprocess
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
FE = ROOT / "custom_components" / "unihome" / "frontend"


@pytest.mark.skipif(shutil.which("node") is None, reason="node not installed")
def test_panel_t_cache_equals_strings():
    r = subprocess.run(
        ["node", "--import", str(ROOT / "tests" / "panel" / "dom_shim.mjs"),
         str(Path(__file__).with_name("panel_t_equiv.mjs")), str(FE)],
        capture_output=True, text=True, timeout=60)
    assert r.returncode == 0, r.stderr + r.stdout
    assert "panel t equivalence ok" in r.stdout
