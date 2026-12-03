"""Render frontend/demo.html (fake data only) into docs/ui/*.png with a headless Chromium.

Usage: python scripts/ui_shots.py [path/to/chrome-headless-shell]
Serves the frontend folder on 127.0.0.1 only; nothing leaves the machine.
"""
from __future__ import annotations

import functools
import glob
import http.server
import os
import shutil
import subprocess
import sys
import tempfile
import threading
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
FE = ROOT / "custom_components" / "unihome" / "frontend"
OUT = ROOT / "docs" / "ui"

SHOTS = [
    ("devices.png", "1280,1100", "page=devices"),
    ("device-dialog.png", "1280,1020", "page=devices&dev=100001"),
    ("device-settings.png", "1280,1020", "page=devices&dev=100001&tab=settings"),
    ("devices-dark-en.png", "1280,1100", "page=devices&theme=dark&lang=en"),
    ("mobile-dark.png", "390,844", "page=devices&theme=dark&narrow=1"),
    ("ecosystems.png", "1280,1000", "page=ecosystems"),
    ("migrate.png", "1280,1320", "page=migrate"),
    ("overview.png", "1280,1400", "page=advanced/paths&expand=100009"),
    ("hubs.png", "1280,1240", "page=advanced/hubs"),
    ("wizard-plan.png", "1280,900", "page=advanced/root&wizard=2"),
    ("wizard-run-en.png", "1280,900", "page=advanced/root&wizard=4&lang=en"),
    ("cloud-qr.png", "1280,700", "page=advanced/cloud&cloud=0&cloudflow=hold"),
    ("keys.png", "1280,800", "page=advanced/keys"),
    ("logs-dark.png", "1280,800", "page=advanced/logs&theme=dark"),
    ("settings.png", "1280,1000", "page=advanced/settings"),
]


def _browser(explicit: str | None = None) -> str:
    """Browser path: ``explicit`` (empty string = detect), else the first command-line argument, else detect."""
    if explicit is None and len(sys.argv) > 1:
        explicit = sys.argv[1]
    if explicit:
        return explicit
    found = sorted(glob.glob(os.path.expanduser(
        "~/Library/Caches/ms-playwright/chromium_headless_shell-*/chrome-headless-shell-*/chrome-headless-shell")))
    if found:
        return found[-1]
    for cand in (
        "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome",
        shutil.which("google-chrome"),
        shutil.which("chromium"),
        shutil.which("chromium-browser"),
    ):
        if cand and Path(cand).exists():
            return str(cand)
    sys.exit("no chrome-headless-shell or Chrome found; pass its path")


def main() -> None:
    exe = _browser()
    extra = [] if "headless_shell" in Path(exe).name else ["--headless=new"]
    class Quiet(http.server.SimpleHTTPRequestHandler):
        def log_message(self, *a, **k) -> None:
            pass

    handler = functools.partial(Quiet, directory=str(FE))
    srv = http.server.ThreadingHTTPServer(("127.0.0.1", 0), handler)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    port = srv.server_address[1]
    ud = tempfile.mkdtemp(prefix="uh-shots-", dir=os.environ.get("UH_SHOTS_TMP") or None)
    try:
        for name, size, q in SHOTS:
            url = f"http://127.0.0.1:{port}/demo.html?shot=1&{q}"
            try:
                subprocess.run([exe, *extra, "--no-sandbox", "--hide-scrollbars", f"--user-data-dir={ud}",
                                f"--window-size={size}", "--virtual-time-budget=4000",
                                f"--screenshot={OUT / name}", url],
                               stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=40)
            except subprocess.TimeoutExpired:
                print(name, "timeout")
                continue
            print(name, (OUT / name).stat().st_size if (OUT / name).exists() else "missing")
    finally:
        srv.shutdown()
        shutil.rmtree(ud, ignore_errors=True)


if __name__ == "__main__":
    main()
