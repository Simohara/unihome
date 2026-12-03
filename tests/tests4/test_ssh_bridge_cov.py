"""Coverage for the central-hub SSH bridge helpers. No ssh binary is ever started: runners and
process spawning are replaced by fakes, and the only sockets are loopback listeners."""
from __future__ import annotations

import asyncio
import os
import sys
from types import SimpleNamespace
from typing import Any

import pytest

from unihome.transports.central_mips import ssh_bridge as sb
from unihome.transports.central_mips.ssh_bridge import (
    CentralSshBridge,
    CentralSshConfig,
    CentralSshError,
    CentralSshProbe,
    probe_central_ssh,
)

HOST = "192.0.2.10"       # TEST-NET-1: never contacted, only used as a string in fake runners


def test_config_from_dict_ignores_bad_input() -> None:
    assert CentralSshConfig.from_dict(None).host == CentralSshConfig().host
    assert CentralSshConfig.from_dict("junk").mode == "ssh_tunnel"          # type: ignore[arg-type]
    cfg = CentralSshConfig.from_dict({"host": HOST, "port": None, "bogus": 1, "mode": "weird"})
    assert cfg.host == HOST and cfg.port == 22 and cfg.mode == "ssh_tunnel"
    assert CentralSshConfig.from_dict({"mode": "lan_direct"}).mode == "lan_direct"


async def test_default_runner_runs_a_real_local_process_and_kills_on_timeout() -> None:
    rc, out, err = await sb._default_runner([sys.executable, "-c", "import sys; print('o'); sys.stderr.write('e'); sys.exit(2)"],
                                            None, 20.0)
    assert (rc, out.strip(), err.strip()) == (2, "o", "e")
    with pytest.raises(TimeoutError):
        await sb._default_runner([sys.executable, "-c", "import time; time.sleep(60)"], None, 0.3)


async def test_probe_falls_back_to_lan_direct_when_ssh_fails() -> None:
    async def lan_open(host: str, port: int, timeout: float) -> bool:
        return True

    async def lan_closed(host: str, port: int, timeout: float) -> bool:
        return False

    def runner_raising(exc: BaseException) -> Any:
        async def run(argv: list[str], env: Any, timeout: float) -> tuple[int, str, str]:
            raise exc

        return run

    async def nonzero(argv: list[str], env: Any, timeout: float) -> tuple[int, str, str]:
        return 255, "", "Permission denied\nsecond line"

    for exc in (TimeoutError(), ConnectionRefusedError()):
        res = await probe_central_ssh({"host": HOST}, runner=runner_raising(exc), direct_probe_fn=lan_open)
        assert res.reachable and res.recommended_mode == "lan_direct" and res.lan_direct_open
    res = await probe_central_ssh({"host": HOST}, runner=nonzero, direct_probe_fn=lan_open)
    assert res.reachable and res.recommended_mode == "lan_direct"

    res = await probe_central_ssh({"host": HOST}, runner=runner_raising(TimeoutError()), direct_probe_fn=lan_closed)
    assert not res.reachable and res.error == "SSH timeout"
    res = await probe_central_ssh({"host": HOST}, runner=runner_raising(PermissionError()), direct_probe_fn=lan_closed)
    assert res.error == "SSH error: PermissionError"
    res = await probe_central_ssh({"host": HOST}, runner=nonzero, direct_probe_fn=lan_closed)
    assert res.error == "Permission denied"

    async def silent(argv: list[str], env: Any, timeout: float) -> tuple[int, str, str]:
        return 7, "", ""

    assert (await probe_central_ssh({"host": HOST}, runner=silent, direct_probe_fn=lan_closed)).error == "SSH exit 7"


async def test_probe_uses_loopback_tcp_probe_with_the_default_runner(monkeypatch: pytest.MonkeyPatch) -> None:
    """With the default runner the LAN pre-probe is a real TCP connect; both probes are faked here."""
    probed: list[tuple[str, int]] = []

    async def fake_tcp(host: str, port: int, timeout: float = 0.4) -> bool:
        probed.append((host, port))
        return False

    async def fake_runner(argv: list[str], env: Any, timeout: float) -> tuple[int, str, str]:
        return 1, "", "no route"

    monkeypatch.setattr(sb, "_probe_tcp_open", fake_tcp)
    monkeypatch.setattr(sb, "_default_runner", fake_runner)
    res = await probe_central_ssh({"host": HOST, "lan_port": 18889}, runner=sb._default_runner)
    assert res.error == "no route" and probed == [(HOST, 18889)]


async def test_tcp_probe_and_wait_for_endpoint() -> None:
    server = await asyncio.start_server(lambda r, w: w.close(), "127.0.0.1", 0)
    port = server.sockets[0].getsockname()[1]
    try:
        assert await sb._probe_tcp_open("127.0.0.1", port, timeout=2.0) is True
        await sb._wait_tcp_open("127.0.0.1", port, 5.0)
    finally:
        server.close()
        await server.wait_closed()
    assert await sb._probe_tcp_open("127.0.0.1", port, timeout=0.5) is False
    with pytest.raises(CentralSshError, match="did not open"):
        await sb._wait_tcp_open("127.0.0.1", port, 0.4)
    with pytest.raises(CentralSshError, match="exited early"):
        await sb._wait_tcp_open("127.0.0.1", port, 5.0, proc=SimpleNamespace(returncode=3))


class _Proc:
    def __init__(self) -> None:
        self.returncode: int | None = None
        self.killed = False

    def kill(self) -> None:
        self.killed = True
        self.returncode = -9

    def terminate(self) -> None:
        self.kill()

    async def wait(self) -> int:
        return self.returncode or 0


async def test_bridge_start_branches() -> None:
    proc = _Proc()
    spawned: list[tuple[list[str], Any]] = []

    async def spawn(argv: list[str], env: Any) -> _Proc:
        spawned.append((argv, env))
        return proc

    waits: list[tuple[str, int]] = []

    async def wait(host: str, port: int, timeout: float, p: Any) -> None:
        waits.append((host, port))

    async def reachable(cfg: Any) -> CentralSshProbe:
        return CentralSshProbe(reachable=True, host=HOST, local_mips_port=1883, plaintext_available=True)

    bridge = CentralSshBridge({"host": HOST, "password": "pw"}, probe_fn=reachable, spawn_fn=spawn, wait_fn=wait)
    endpoint = await bridge.start()
    assert endpoint[0] == "127.0.0.1" and bridge.running and bridge.active_mode == "ssh_tunnel"
    assert bridge.remote_port == 1883 and bridge.use_tls is False
    assert spawned[0][1] is not None and "SSH_ASKPASS" in spawned[0][1]
    assert await bridge.start() == endpoint                       # already running: same endpoint, no respawn
    assert len(spawned) == 1
    await bridge.stop()
    assert proc.killed and bridge.endpoint is None and not bridge.running

    # lan_direct without socat on the router degrades to a tunnel
    async def no_socat(cfg: Any) -> CentralSshProbe:
        return CentralSshProbe(reachable=True, host=HOST, local_mips_port=0, plaintext_available=False,
                               has_socat=False)

    proc2 = _Proc()

    async def spawn2(argv: list[str], env: Any) -> _Proc:
        return proc2

    b2 = CentralSshBridge({"host": HOST, "mode": "lan_direct"}, probe_fn=no_socat, spawn_fn=spawn2, wait_fn=wait,
                          direct_probe_fn=None)
    await b2.start()
    assert b2.active_mode == "ssh_tunnel" and b2.remote_port == 18883
    await b2.stop()

    async def unreachable(cfg: Any) -> CentralSshProbe:
        return CentralSshProbe(reachable=False, host=HOST, error="")

    with pytest.raises(CentralSshError, match="router SSH unreachable"):
        await CentralSshBridge({"host": HOST}, probe_fn=unreachable, spawn_fn=spawn2, wait_fn=wait).start()


async def test_bridge_cleans_up_when_wait_fails_and_removes_askpass() -> None:
    proc = _Proc()
    created: list[str] = []

    async def spawn(argv: list[str], env: Any) -> _Proc:
        created.append(env["SSH_ASKPASS"])
        assert os.path.exists(env["SSH_ASKPASS"])
        return proc

    async def failing_wait(host: str, port: int, timeout: float, p: Any) -> None:
        raise CentralSshError("never opened")

    bridge = CentralSshBridge({"host": HOST, "password": "pw", "remote_port": 1883}, spawn_fn=spawn,
                              wait_fn=failing_wait)
    with pytest.raises(CentralSshError, match="never opened"):
        await bridge.start()
    assert proc.killed and bridge.endpoint is None
    assert created and not os.path.exists(created[0])


async def test_bridge_stop_removes_a_leftover_askpass_file(tmp_path: Any) -> None:
    leftover = tmp_path / "askpass.sh"
    leftover.write_text("#!/bin/sh\n", encoding="utf-8")
    bridge = CentralSshBridge({"host": HOST, "remote_port": 1883}, spawn_fn=lambda a, e: None, wait_fn=lambda *a: None)
    bridge._askpass = str(leftover)
    await bridge.stop()
    assert not leftover.exists() and bridge._askpass is None


async def test_bridge_default_spawn_uses_subprocess_exec_and_default_direct_probe(monkeypatch: pytest.MonkeyPatch) -> None:
    started: list[list[str]] = []
    proc = _Proc()

    async def fake_exec(*argv: str, **kw: Any) -> _Proc:
        started.append(list(argv))
        assert kw["stdin"] == asyncio.subprocess.DEVNULL
        return proc

    async def wait(host: str, port: int, timeout: float, p: Any) -> None:
        return None

    monkeypatch.setattr(sb, "asyncio", SimpleNamespace(
        create_subprocess_exec=fake_exec, subprocess=asyncio.subprocess, to_thread=asyncio.to_thread))
    bridge = CentralSshBridge({"host": HOST, "remote_port": 1883}, wait_fn=wait)
    assert bridge._direct_probe_fn is sb._probe_tcp_open          # nothing injected: real TCP pre-probe
    await bridge.start()
    assert started and "ssh" in os.path.basename(started[0][0])
    assert "ExitOnForwardFailure=yes" in started[0]
    await bridge.stop()
    assert proc.killed
