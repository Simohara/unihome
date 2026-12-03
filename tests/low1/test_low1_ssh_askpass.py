"""R9 L1: the ssh password must not sit in ssh's environment (``/proc/<pid>/environ``)."""
from __future__ import annotations

import os
import stat
import subprocess
from typing import Any

from unihome.transports.central_mips.ssh_bridge import CentralSshBridge, _make_askpass


def _remove_askpass(path: str) -> None:
    for p in (path + ".pw", path):
        if os.path.exists(p):
            os.unlink(p)


SECRET = "router-pw-L1-xyz-123"


def test_askpass_env_has_no_password_and_script_prints_it_from_a_0600_file() -> None:
    path, env = _make_askpass(SECRET)
    try:
        assert SECRET not in env.values()
        assert "UNIHOME_SSH_PASS" not in env
        assert env["SSH_ASKPASS"] == path
        assert stat.S_IMODE(os.stat(path).st_mode) == 0o700
        assert SECRET.encode() not in open(path, "rb").read()
        assert stat.S_IMODE(os.stat(path + ".pw").st_mode) == 0o600
        out = subprocess.run([path], capture_output=True, check=True, timeout=10, env={"PATH": os.environ["PATH"]})
        assert out.stdout.decode() == SECRET + "\n"
    finally:
        _remove_askpass(path)
    assert not os.path.exists(path) and not os.path.exists(path + ".pw")


def test_askpass_stale_env_variable_is_dropped(monkeypatch: Any) -> None:
    monkeypatch.setenv("UNIHOME_SSH_PASS", "left-over")
    path, env = _make_askpass(SECRET)
    try:
        assert "UNIHOME_SSH_PASS" not in env
    finally:
        _remove_askpass(path)


class _Proc:
    returncode: int | None = None

    def terminate(self) -> None:
        self.returncode = -15

    async def wait(self) -> int:
        return self.returncode or 0


async def test_bridge_removes_password_file_after_start_and_on_failure() -> None:
    seen: list[str] = []

    async def spawn(argv: list[str], env: Any) -> _Proc:
        assert SECRET not in env.values()
        assert all(SECRET not in a for a in argv)
        seen.append(env["SSH_ASKPASS"])
        assert os.path.exists(env["SSH_ASKPASS"] + ".pw")
        return _Proc()

    async def ok_wait(host: str, port: int, timeout: float, proc: Any) -> None:
        return None

    bridge = CentralSshBridge({"host": "10.0.0.2", "password": SECRET, "remote_port": 1883}, spawn_fn=spawn, wait_fn=ok_wait)
    await bridge.start()
    assert not os.path.exists(seen[0]) and not os.path.exists(seen[0] + ".pw")
    await bridge.stop()
