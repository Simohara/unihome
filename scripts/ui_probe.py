"""Drive frontend/demo.html in a real headless Chrome and measure or check the devices page.

Usage:
    python scripts/ui_probe.py bench   [--devices 500] [--rounds 20] [--frontend DIR]
    python scripts/ui_probe.py survive [--devices 80]   [--pushes 100] [--frontend DIR]
    python scripts/ui_probe.py layout  [--devices 40]   [--frontend DIR]

Serves the frontend folder (and tests/panel/browser_probe.js) on 127.0.0.1 only, starts one
headless Chrome with a throw-away profile, talks to it over the DevTools websocket on loopback
and closes it when done. Nothing leaves the machine; the page uses fake data.
"""
from __future__ import annotations

import argparse
import asyncio
import functools
import http.server
import json
import os
import shutil
import statistics
import subprocess
import sys
import tempfile
import threading
import time
import urllib.request
from pathlib import Path

import aiohttp

ROOT = Path(__file__).resolve().parents[1]
FE = ROOT / "custom_components" / "unihome" / "frontend"
PROBE_JS = ROOT / "tests" / "panel" / "browser_probe.js"
sys.path.insert(0, str(Path(__file__).resolve().parent))
import ui_shots  # noqa: E402  (browser lookup shared with the screenshot script)


class _Handler(http.server.SimpleHTTPRequestHandler):
    probe: Path = PROBE_JS

    def log_message(self, *a, **k) -> None:
        pass

    def do_GET(self) -> None:  # noqa: N802
        if self.path.split("?")[0] == "/browser_probe.js":
            data = self.probe.read_bytes()
            self.send_response(200)
            self.send_header("Content-Type", "text/javascript")
            self.send_header("Content-Length", str(len(data)))
            self.end_headers()
            self.wfile.write(data)
            return
        super().do_GET()


class Browser:
    """One headless Chrome on a loopback debugging port (never a LAN address)."""

    def __init__(self, exe: str, size: str = "1280,900") -> None:
        self.exe = exe
        self.size = size
        self.proc: subprocess.Popen | None = None
        self.ud = ""
        self.http: aiohttp.ClientSession | None = None
        self.ws: aiohttp.ClientWebSocketResponse | None = None
        self._id = 0

    async def start(self) -> None:
        extra = [] if "headless_shell" in Path(self.exe).name else ["--headless=new"]
        self.ud = tempfile.mkdtemp(prefix="uh-probe-", dir=os.environ.get("UH_SHOTS_TMP") or None)
        self.proc = subprocess.Popen(
            [self.exe, *extra, "--no-sandbox", "--hide-scrollbars", "--disable-gpu", "--disable-extensions",
             "--remote-debugging-address=127.0.0.1", "--remote-debugging-port=0",
             f"--user-data-dir={self.ud}", f"--window-size={self.size}", "about:blank"],
            stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        port_file = Path(self.ud) / "DevToolsActivePort"
        for _ in range(100):
            if port_file.exists() and port_file.read_text().count("\n") >= 1:
                break
            await asyncio.sleep(0.1)
        else:
            raise RuntimeError("chrome did not open its debugging port")
        port = int(port_file.read_text().splitlines()[0])
        with urllib.request.urlopen(f"http://127.0.0.1:{port}/json/list", timeout=10) as r:
            page = next(t for t in json.load(r) if t["type"] == "page")
        self.http = aiohttp.ClientSession()
        self.ws = await self.http.ws_connect(page["webSocketDebuggerUrl"], max_msg_size=64 * 1024 * 1024)
        await self.call("Page.enable")
        await self.call("Runtime.enable")

    async def call(self, method: str, **params):
        assert self.ws is not None
        self._id += 1
        mid = self._id
        await self.ws.send_json({"id": mid, "method": method, "params": params})
        while True:
            msg = await asyncio.wait_for(self.ws.receive_json(), 120)
            if msg.get("id") == mid:
                if "error" in msg:
                    raise RuntimeError(f"{method}: {msg['error']}")
                return msg["result"]

    async def goto(self, url: str) -> None:
        await self.call("Page.navigate", url=url)
        await asyncio.sleep(0.2)

    async def eval(self, expr: str):
        r = await self.call("Runtime.evaluate", expression=expr, awaitPromise=True, returnByValue=True)
        if "exceptionDetails" in r:
            d = r["exceptionDetails"]
            raise RuntimeError(d.get("exception", {}).get("description") or d.get("text"))
        return r["result"].get("value")

    async def close(self) -> None:
        try:
            if self.ws is not None and not self.ws.closed:
                try:
                    await self.call("Browser.close")
                except Exception:
                    pass
                await self.ws.close()
            if self.http is not None:
                await self.http.close()
        finally:
            if self.proc is not None:
                try:
                    self.proc.wait(timeout=8)
                except subprocess.TimeoutExpired:
                    self.proc.kill()
                    self.proc.wait(timeout=5)
            shutil.rmtree(self.ud, ignore_errors=True)


def serve(frontend: Path = FE) -> tuple[http.server.ThreadingHTTPServer, int]:
    handler = functools.partial(_Handler, directory=str(frontend))
    srv = http.server.ThreadingHTTPServer(("127.0.0.1", 0), handler)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    return srv, srv.server_address[1]


async def _open(b: Browser, port: int, query: str) -> None:
    await b.goto(f"http://127.0.0.1:{port}/demo.html?shot=1&{query}")
    for _ in range(100):
        ok = await b.eval("(() => { const p = document.querySelector('unihome-panel'); "
                          "return !!(p && p._mount && p._mount.querySelector('article.dev')); })()")
        if ok:
            break
        await asyncio.sleep(0.1)
    else:
        raise RuntimeError("the devices page never painted")
    await b.eval("import('/browser_probe.js').then((m) => (window.__probe = m, true))")


async def run_bench(frontend: Path, devices: int, rounds: int, exe: str) -> dict:
    srv, port = serve(frontend)
    b = Browser(exe)
    try:
        await b.start()
        await _open(b, port, f"page=devices&lang=en&devices={devices}")
        return await b.eval(f"window.__probe.bench({rounds})")
    finally:
        await b.close()
        srv.shutdown()


async def run_layout(frontend: Path, devices: int, exe: str) -> dict:
    srv, port = serve(frontend)
    b = Browser(exe, "1280,900")
    try:
        await b.start()
        await _open(b, port, f"page=devices&lang=en&devices={devices}")
        return await b.eval("window.__probe.layoutChanges()")
    finally:
        await b.close()
        srv.shutdown()


async def run_survive(frontend: Path, devices: int, pushes: int, exe: str) -> dict:
    srv, port = serve(frontend)
    b = Browser(exe, "1280,700")
    try:
        await b.start()
        await _open(b, port, f"page=devices&lang=en&devices={devices}")
        return await b.eval(f"window.__probe.survive({pushes})")
    finally:
        await b.close()
        srv.shutdown()


def bench_median(frontend: Path, devices: int, rounds: int, runs: int, exe: str) -> dict:
    rows = [asyncio.run(run_bench(frontend, devices, rounds, exe)) for _ in range(runs)]
    out = {"devices": devices, "rounds": rounds, "runs": runs}
    for k in rows[0]:
        out[k] = round(statistics.median(r[k] for r in rows), 2)
    out["all_runs"] = rows
    return out


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("mode", choices=["bench", "survive", "layout"])
    ap.add_argument("--devices", type=int, default=0)
    ap.add_argument("--rounds", type=int, default=20)
    ap.add_argument("--pushes", type=int, default=100)
    ap.add_argument("--runs", type=int, default=1)
    ap.add_argument("--frontend", default=str(FE))
    ap.add_argument("--browser", default="")
    a = ap.parse_args()
    exe = ui_shots._browser(a.browser)
    t0 = time.time()
    if a.mode == "bench":
        res = bench_median(Path(a.frontend), a.devices or 500, a.rounds, a.runs, exe)
    elif a.mode == "layout":
        res = asyncio.run(run_layout(Path(a.frontend), a.devices or 40, exe))
    else:
        res = asyncio.run(run_survive(Path(a.frontend), a.devices or 80, a.pushes, exe))
    res["seconds"] = round(time.time() - t0, 1)
    print(json.dumps(res, indent=1))


if __name__ == "__main__":
    main()
