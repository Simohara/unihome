"""R9 L9: ESPHome subprocesses must not inherit HA's stdin."""
from __future__ import annotations

import asyncio
import sys
from typing import Any

import pytest

from unihome.platforms.esphome import updater


async def test_run_exec_starts_children_with_stdin_devnull(monkeypatch: pytest.MonkeyPatch) -> None:
    seen: dict[str, Any] = {}

    class _Proc:
        returncode = 0

        async def communicate(self) -> tuple[bytes, bytes]:
            return b"ok", b""

    async def fake_exec(*args: Any, **kw: Any) -> _Proc:
        seen.update(kw)
        return _Proc()

    monkeypatch.setattr(asyncio, "create_subprocess_exec", fake_exec)
    assert await updater._run_exec(["esphome", "version"]) == (0, "ok", "")
    assert seen["stdin"] == asyncio.subprocess.DEVNULL


async def test_run_exec_child_reads_eof_from_stdin() -> None:
    code = "import sys; sys.exit(0 if sys.stdin.read() == '' else 3)"
    rc, _out, _err = await updater._run_exec([sys.executable, "-c", code], timeout_s=20.0)
    assert rc == 0
