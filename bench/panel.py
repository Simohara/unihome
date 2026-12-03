"""Panel repaint cost in Node with the DOM shim: first paint, one push, one HA state change.

``python -m bench panel`` or ``python -m bench.panel [--devices 500] [--rounds 15] [--runs 3]``

Runs ``bench/panel_bench.mjs`` (500 fake devices by default). Node has no DOM here, so the
numbers are the JavaScript share of a repaint (templates, filters, sorts, string joins);
the browser's own ``innerHTML`` parse and layout come on top and are not measured.
"""
from __future__ import annotations

import argparse
import asyncio
import json
import shutil
import statistics
import subprocess
import sys
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parent.parent
FRONTEND = ROOT / "custom_components" / "unihome" / "frontend"
SCRIPT = ROOT / "bench" / "panel_bench.mjs"


def available() -> bool:
    return shutil.which("node") is not None


def run_once(devices: int = 500, rounds: int = 15, root: Path = ROOT) -> dict[str, Any]:
    """One node run against the frontend of ``root`` (a checkout) with this checkout's script."""
    cmd = ["node", "--import", str(root / "tests" / "panel" / "dom_shim.mjs"), str(SCRIPT),
           str(root / "custom_components" / "unihome" / "frontend"), str(devices), str(rounds)]
    p = subprocess.run(cmd, capture_output=True, text=True, timeout=120, cwd=str(root))
    line = (p.stdout.strip().splitlines() or ["{}"])[-1]
    try:
        return json.loads(line)
    except ValueError:
        return {"error": (p.stderr or p.stdout)[-400:]}


def run(devices: int = 500, rounds: int = 15, runs: int = 3, root: Path = ROOT) -> dict[str, Any]:
    """Median of ``runs`` node processes for every number."""
    rows = [run_once(devices, rounds, root) for _ in range(max(1, runs))]
    bad = [r for r in rows if "error" in r]
    if bad:
        return bad[0]
    out: dict[str, Any] = {"devices": devices, "rounds": rounds, "runs": len(rows)}
    for k in rows[0]:
        if k not in out:
            out[k] = round(statistics.median(r[k] for r in rows), 2)
    return out


async def bench_panel(quick: bool) -> dict[str, Any]:
    if not available():
        return {"skipped": "node not installed"}
    return await asyncio.to_thread(run, 500, 5 if quick else 15, 2 if quick else 3)


def main() -> None:
    ap = argparse.ArgumentParser(prog="bench.panel", description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--devices", type=int, default=500)
    ap.add_argument("--rounds", type=int, default=15)
    ap.add_argument("--runs", type=int, default=3)
    ap.add_argument("--root", default=str(ROOT), help="checkout whose frontend to measure")
    a = ap.parse_args()
    if not available():
        sys.exit("node is not installed")
    print(json.dumps(run(a.devices, a.rounds, a.runs, Path(a.root)), indent=1))


if __name__ == "__main__":
    main()
