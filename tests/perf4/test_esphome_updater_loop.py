"""perf4: the ESPHome OTA and core-upgrade helpers never touch the disk or PATH on the event loop."""
from __future__ import annotations

import asyncio
import sys
from pathlib import Path

from tests.perf4.loopguard import guard
from unihome.platforms.esphome import updater as U


def _fake_cli(tmp_path: Path, shebang: str | None = None) -> Path:
    cli = tmp_path / "bin" / "esphome"
    cli.parent.mkdir()
    cli.write_text((shebang or f"#!{sys.executable}") + "\nprint('x')\n")
    cli.chmod(0o755)
    return cli


async def _fake_exec(calls):
    async def run(args, *, timeout_s=0.0):
        calls.append(list(args))
        return 0, "ok", ""
    return run


async def test_ota_checks_run_off_the_loop_and_answers_are_unchanged(tmp_path, monkeypatch):
    yml = tmp_path / "node.yaml"
    yml.write_text("esphome: {}\n")
    cli = _fake_cli(tmp_path)
    calls: list[list[str]] = []
    monkeypatch.setattr(U, "_run_exec", await _fake_exec(calls))
    with guard() as hits:
        ok = await U.ota_update_node(str(yml), host="10.0.0.9", cli_path=str(cli))
        missing = await U.ota_update_node(str(tmp_path / "nope.yaml"), cli_path=str(cli))
        monkeypatch.setattr(U, "find_esphome_cli", lambda: None)
        no_cli = await U.ota_update_node(str(yml))
        monkeypatch.setattr(U, "find_esphome_cli", lambda: str(cli))
        found = await U.ota_update_node(str(yml))
        bad_ext = await U.ota_update_node(str(tmp_path / "x.txt"))
        empty = await U.ota_update_node("  ")
    assert hits == []
    assert ok["ok"] is True and ok["host"] == "10.0.0.9" and ok["yaml_path"] == str(yml)
    assert calls[0] == [str(cli), "run", str(yml), "--no-logs", "--device", "10.0.0.9"]
    assert missing == {"ok": False, "error": f"YAML file not found: {tmp_path / 'nope.yaml'}"}
    assert no_cli == {"ok": False, "error": "esphome CLI not found"}
    assert found["ok"] is True and calls[-1][0] == str(cli)
    assert bad_ext["error"].startswith("Invalid YAML extension")
    assert empty == {"ok": False, "error": "yaml_path is required"}


async def test_the_cli_is_only_searched_when_the_yaml_exists(tmp_path, monkeypatch):
    seen = []
    monkeypatch.setattr(U, "find_esphome_cli", lambda: seen.append(1))
    res = await U.ota_update_node(str(tmp_path / "gone.yaml"))
    assert res["ok"] is False and seen == []


async def test_upgrade_core_runs_every_probe_off_the_loop(tmp_path, monkeypatch):
    cli = _fake_cli(tmp_path)
    cmds: list[list[str]] = []

    async def run(args, *, timeout_s=0.0):
        cmds.append(list(args))
        return 0, "done", ""

    async def versions(force=False):
        return {"cli_path": str(cli), "cli_version": "1", "api_version": "2", "homebrew": False}

    monkeypatch.setattr(U, "_run_exec", run)
    monkeypatch.setattr(U, "get_esphome_versions", versions)
    with guard() as hits:
        same = await U.upgrade_esphome_core()                       # cli_path from the version probe
        other = await U.upgrade_esphome_core(cli_path=str(cli))
        none = await U.upgrade_esphome_core(cli_path="")            # falls back to the PATH search
    assert hits == []
    assert same["ok"] and other["ok"] and none["ok"]
    assert all(c[1:4] == ["-m", "pip", "install"] for c in cmds)


async def test_helpers_equal_their_inline_originals(tmp_path):
    cli = _fake_cli(tmp_path)
    assert U._same_python(sys.executable) is True
    assert U._same_python(str(tmp_path / "other-python")) is (str(tmp_path / "other-python") == sys.executable)
    brew = U._find_brew()
    import os
    import shutil
    assert brew == (shutil.which("brew") or ("/opt/homebrew/bin/brew" if os.path.isfile("/opt/homebrew/bin/brew") else None))
    yml = tmp_path / "a.yaml"
    assert U._ota_checks(yml, str(cli)) == (False, None)
    yml.write_text("x")
    assert U._ota_checks(yml, str(cli)) == (True, str(cli))
    assert await asyncio.to_thread(U._ota_checks, yml, None) == (True, U.find_esphome_cli())
