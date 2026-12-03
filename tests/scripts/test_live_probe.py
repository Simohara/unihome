"""Tests for scripts/live_probe.py against an ephemeral 127.0.0.1:0 mock HA WebSocket server."""
from __future__ import annotations

import importlib.util
import json
import os
import subprocess
import sys
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import aiohttp
from aiohttp import web
import pytest

ROOT = Path(__file__).resolve().parents[2]
SCRIPT_PATH = ROOT / "scripts" / "live_probe.py"
VALID_TOKEN = "llat-demo-token-ok"


def _load_live_probe():
    spec = importlib.util.spec_from_file_location("live_probe", SCRIPT_PATH)
    assert spec is not None and spec.loader is not None
    mod = importlib.util.module_from_spec(spec)
    sys.modules["live_probe"] = mod
    spec.loader.exec_module(mod)
    return mod


live_probe = _load_live_probe()


STATUS_FIXTURE: dict[str, Any] = {
    "version": "0.1.14",
    "counts": {"devices": 7, "online": 6, "offline": 1, "entities": 19},
    "excluded": 1,
    "transports": [
        {"name": "xiaomihub", "state": "connected", "devices": 3, "rtt_ms": 5.4, "errors": 0},
        {"name": "central_mips", "state": "connected", "devices": 2, "rtt_ms": 16.8, "errors": 1},
        {"name": "cloud_http", "state": "connected", "devices": 1, "rtt_ms": 182.5, "errors": 2},
        {"name": "ble", "state": "searching", "devices": 1, "rtt_ms": None, "errors": 0},
    ],
}

DEVICES_FIXTURE: dict[str, Any] = {
    "rooms": ["客厅", "卧室", "书房"],
    "devices": [
        {
            "did": "100001",
            "name": "吸顶灯",
            "model": "yeelink.light.ceiling22",
            "room": "客厅",
            "online": True,
            "path": "xiaomihub",
            "p50_ms": 4.2,
            "p95_ms": 8.1,
            "excluded": False,
            "badge": {"locality": "local", "code": "best", "why": "Local push active", "order": ["xiaomihub"]},
            "entities": [{"key": "light_2", "platform": "light"}],
        },
        {
            "did": "100002",
            "name": "吸顶灯",
            "model": "yeelink.light.ceiling22",
            "room": "客厅",
            "online": True,
            "path": "xiaomihub",
            "p50_ms": 6.8,
            "p95_ms": 11.4,
            "excluded": False,
            "badge": {"locality": "local", "code": "best", "why": None, "order": ["xiaomihub"]},
            "entities": [{"key": "light_2", "platform": "light"}],
        },
        {
            "did": "100003",
            "name": "xiaomi-router_minet_ab12",
            "model": "xiaomi.router.rd08",
            "room": "书房",
            "online": True,
            "path": "central_mips",
            "p50_ms": 15.0,
            "p95_ms": 28.0,
            "excluded": False,
            "badge": {"locality": "local", "code": "router", "why": "{'text_zh': '本地最优'}", "order": ["central_mips"]},
            "entities": [{"key": "sensor_2", "platform": "sensor"}],
        },
        {
            "did": "100004",
            "name": "lumi.sensor_ht.agl02",
            "model": "lumi.sensor_ht.agl02",
            "room": "",
            "online": True,
            "path": "central_mips",
            "p50_ms": 21.0,
            "p95_ms": 39.5,
            "excluded": False,
            "badge": {"locality": "local", "code": "best", "why": None, "order": ["central_mips"]},
            "entities": [],
        },
        {
            "did": "100005",
            "name": "BLE 1371",
            "model": "cleargrass.sensor_ht.dk1",
            "room": "卧室",
            "online": False,
            "path": None,
            "p50_ms": None,
            "p95_ms": None,
            "excluded": False,
            "badge": {"locality": "none", "code": "no_path", "why": None, "order": []},
            "entities": [],
        },
        {
            "did": "100006",
            "name": "卧室音箱",
            "model": "xiaomi.wifispeaker.l05c",
            "room": "卧室",
            "online": True,
            "path": "cloud_http",
            "p50_ms": 185.4,
            "p95_ms": 310.0,
            "excluded": False,
            "badge": {"locality": "cloud", "code": "only_path", "why": None, "order": ["cloud_http"]},
            "entities": [{"key": "mp_2", "platform": "media_player"}],
        },
        {
            "did": "100007",
            "name": "走廊夜灯",
            "model": "yeelink.light.nl1",
            "room": "客厅",
            "online": True,
            "path": "xiaomihub",
            "p50_ms": 9.0,
            "p95_ms": 14.2,
            "excluded": False,
            "badge": {"locality": "local", "code": "best", "why": None, "order": ["xiaomihub"]},
            "entities": [],
        },
        {
            "did": "900999",
            "name": "xiaomi-excluded_minet_zz",
            "model": "yeelink.light.ceiling22",
            "room": "",
            "online": False,
            "path": "cloud_http",
            "p50_ms": 9999.0,
            "p95_ms": 9999.0,
            "excluded": True,
            "badge": {"locality": "cloud", "code": "router", "why": "{'ignored': True}", "order": []},
            "entities": [],
        },
    ],
}


@dataclass
class MockHaServer:
    url: str
    connections: int = 0
    commands: list[dict[str, Any]] = field(default_factory=list)


@pytest.fixture
async def mock_ha_ws() -> MockHaServer:
    state = MockHaServer(url="")

    async def ws_handler(request: web.Request) -> web.WebSocketResponse:
        state.connections += 1
        ws = web.WebSocketResponse()
        await ws.prepare(request)
        await ws.send_json({"type": "auth_required", "ha_version": "2026.4.0"})

        auth_msg = await ws.receive_json()
        if auth_msg.get("type") != "auth" or auth_msg.get("access_token") != VALID_TOKEN:
            await ws.send_json({"type": "auth_invalid", "message": "Invalid access token or password"})
            await ws.close()
            return ws

        await ws.send_json({"type": "auth_ok", "ha_version": "2026.4.0"})

        async for msg in ws:
            if msg.type != aiohttp.WSMsgType.TEXT:
                break
            req = json.loads(msg.data)
            state.commands.append(req)
            req_id = req["id"]
            cmd_type = req.get("type")

            # Send an unrelated event frame first to verify client request-ID matching.
            await ws.send_json({"id": 9999, "type": "event", "event": {"noop": True}})

            if cmd_type == "unihome/status":
                await ws.send_json({"id": req_id, "type": "result", "success": True, "result": STATUS_FIXTURE})
            elif cmd_type == "unihome/devices":
                await ws.send_json({"id": req_id, "type": "result", "success": True, "result": DEVICES_FIXTURE})
            elif cmd_type == "call_service":
                svc_data = req.get("service_data") or {}
                if (
                    req.get("domain") == "unihome"
                    and req.get("service") == "get_property"
                    and req.get("return_response") is True
                    and svc_data.get("did") == "100001"
                ):
                    await ws.send_json(
                        {
                            "id": req_id,
                            "type": "result",
                            "success": True,
                            "result": {
                                "context": {"id": "ctx-01"},
                                "response": {
                                    "did": "100001",
                                    "siid": svc_data["siid"],
                                    "piid": svc_data["piid"],
                                    "value": 78,
                                    "code": 0,
                                    "source": "xiaomihub",
                                },
                            },
                        }
                    )
                else:
                    await ws.send_json(
                        {
                            "id": req_id,
                            "type": "result",
                            "success": False,
                            "error": {"code": "home_assistant_error", "message": "unknown UniHome device"},
                        }
                    )
            else:
                await ws.send_json(
                    {
                        "id": req_id,
                        "type": "result",
                        "success": False,
                        "error": {"code": "unknown_command", "message": f"Unknown {cmd_type}"},
                    }
                )
        return ws

    app = web.Application()
    app.router.add_get("/api/websocket", ws_handler)
    runner = web.AppRunner(app)
    await runner.setup()
    site = web.TCPSite(runner, "127.0.0.1", 0)
    await site.start()
    sockets = site._server.sockets  # type: ignore[union-attr]
    port = sockets[0].getsockname()[1]
    state.url = f"http://127.0.0.1:{port}"
    try:
        yield state
    finally:
        await runner.cleanup()


async def test_missing_token_exits_2_with_instructions(
    mock_ha_ws: MockHaServer,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
    tmp_path: Path,
) -> None:
    monkeypatch.delenv("UNIHOME_HA_TOKEN", raising=False)
    monkeypatch.delenv("HA_TOKEN", raising=False)

    rc = await live_probe.main(["--url", mock_ha_ws.url])
    captured = capsys.readouterr()
    assert rc == 2
    assert "Profile -> Security" in captured.err
    assert "UNIHOME_HA_TOKEN" in captured.err
    assert mock_ha_ws.connections == 0

    # Missing token file also returns exit code 2.
    rc_missing = await live_probe.main(["--url", mock_ha_ws.url, "--token-file", str(tmp_path / "missing.tok")])
    assert rc_missing == 2

    # Empty token file also returns exit code 2.
    empty_tok = tmp_path / "empty.tok"
    empty_tok.write_text("   \n", encoding="utf-8")
    rc_empty = await live_probe.main(["--url", mock_ha_ws.url, "--token-file", str(empty_tok)])
    assert rc_empty == 2

    # Direct CLI execution without env token exits with code 2.
    clean_env = {k: v for k, v in os.environ.items() if k not in ("UNIHOME_HA_TOKEN", "HA_TOKEN")}
    proc = subprocess.run(
        [sys.executable, str(SCRIPT_PATH), "--url", mock_ha_ws.url],
        env=clean_env,
        capture_output=True,
        text=True,
        check=False,
    )
    assert proc.returncode == 2
    assert "Profile -> Security" in proc.stderr


async def test_auth_invalid_error_never_prints_token(
    mock_ha_ws: MockHaServer,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    bad_secret = "super-secret-bad-token-value"
    client = live_probe.HaWsClient(mock_ha_ws.url, bad_secret)
    assert bad_secret not in repr(client)

    with pytest.raises(live_probe.ProbeAuthError) as exc_info:
        await live_probe.probe_summary(mock_ha_ws.url, bad_secret)
    assert bad_secret not in str(exc_info.value)

    monkeypatch.setenv("UNIHOME_HA_TOKEN", bad_secret)
    rc = await live_probe.main(["--url", mock_ha_ws.url, "summary"])
    captured = capsys.readouterr()
    assert rc == 1
    assert "Authentication rejected" in captured.err
    assert bad_secret not in captured.out
    assert bad_secret not in captured.err


async def test_summary_subcommand_and_token_file(
    mock_ha_ws: MockHaServer,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
    tmp_path: Path,
) -> None:
    monkeypatch.delenv("UNIHOME_HA_TOKEN", raising=False)
    monkeypatch.delenv("HA_TOKEN", raising=False)
    tok_file = tmp_path / "ha.token"
    tok_file.write_text(f"  {VALID_TOKEN}\n", encoding="utf-8")

    summary = await live_probe.probe_summary(mock_ha_ws.url, VALID_TOKEN)
    assert summary["version"] == "0.1.14"
    assert summary["counts"] == {
        "devices": 7,
        "online": 6,
        "offline": 1,
        "entities": 19,
        "excluded": 1,
    }
    assert len(summary["transports"]) == 4
    assert summary["transports"][0] == {
        "name": "xiaomihub",
        "state": "connected",
        "devices": 3,
        "rtt_ms": 5.4,
        "errors": 0,
    }

    # Default subcommand (omitted) prints human-readable summary table.
    rc = await live_probe.main(["--url", mock_ha_ws.url, "--token-file", str(tok_file)])
    out_text = capsys.readouterr().out
    assert rc == 0
    assert "0.1.14" in out_text
    assert "xiaomihub" in out_text
    assert "central_mips" in out_text
    assert VALID_TOKEN not in out_text

    # --json mode emits machine-readable JSON.
    rc_json = await live_probe.main(["summary", "--url", mock_ha_ws.url, "--token-file", str(tok_file), "--json"])
    parsed = json.loads(capsys.readouterr().out)
    assert rc_json == 0
    assert parsed["version"] == "0.1.14"
    assert len(parsed["transports"]) == 4


async def test_latency_subcommand_computes_stats_and_ignores_excluded(
    mock_ha_ws: MockHaServer,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    monkeypatch.delenv("UNIHOME_HA_TOKEN", raising=False)
    monkeypatch.setenv("HA_TOKEN", VALID_TOKEN)

    lat = await live_probe.probe_latency(mock_ha_ws.url, VALID_TOKEN, top=2)
    assert lat["device_count"] == 7
    assert lat["sampled_count"] == 6
    assert lat["missing_latency_count"] == 1
    assert lat["by_path"]["xiaomihub"] == {
        "count": 3,
        "min": 4.2,
        "median": 6.8,
        "p95": 8.78,
        "max": 9.0,
    }
    assert lat["by_path"]["central_mips"]["count"] == 2
    assert lat["by_path"]["central_mips"]["median"] == 18.0
    # Excluded device (9999.0 ms) must not pollute cloud_http stats or slowest list.
    assert lat["by_path"]["cloud_http"] == {
        "count": 1,
        "min": 185.4,
        "median": 185.4,
        "p95": 185.4,
        "max": 185.4,
    }
    assert [d["did"] for d in lat["slowest"]] == ["100006", "100004"]

    rc = await live_probe.main(["latency", "--top", "3", "--url", mock_ha_ws.url])
    out = capsys.readouterr().out
    assert rc == 0
    assert "xiaomihub" in out
    assert "卧室音箱" in out


async def test_cards_subcommand_audits_all_five_checks(
    mock_ha_ws: MockHaServer,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    monkeypatch.setenv("UNIHOME_HA_TOKEN", VALID_TOKEN)

    audit = await live_probe.probe_cards(mock_ha_ws.url, VALID_TOKEN)
    assert audit["total_cards"] == 7
    assert audit["clean"] is False
    assert audit["duplicate_room_names"] == [
        {"room": "客厅", "name": "吸顶灯", "count": 2, "dids": ["100001", "100002"]},
    ]
    assert [d["did"] for d in audit["unassigned_room"]] == ["100004"]
    assert [d["did"] for d in audit["offline"]] == ["100005"]
    ph_by_did = {d["did"]: d["reason"] for d in audit["placeholder_names"]}
    assert ph_by_did == {
        "100003": "_minet_",
        "100004": "model_slug",
        "100005": "generic_placeholder",
    }
    assert [d["did"] for d in audit["raw_badge_why"]] == ["100003"]

    rc = await live_probe.main(["cards", "--url", mock_ha_ws.url, "--json"])
    parsed = json.loads(capsys.readouterr().out)
    assert rc == 0
    assert parsed["duplicate_room_names"][0]["count"] == 2
    assert len(parsed["placeholder_names"]) == 3


async def test_prop_subcommand_measures_rtt_and_handles_service_error(
    mock_ha_ws: MockHaServer,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    monkeypatch.setenv("UNIHOME_HA_TOKEN", VALID_TOKEN)

    prop = await live_probe.probe_prop(mock_ha_ws.url, VALID_TOKEN, "100001", 2, 1)
    assert prop["did"] == "100001"
    assert prop["siid"] == 2
    assert prop["piid"] == 1
    assert prop["value"] == 78
    assert prop["code"] == 0
    assert prop["source"] == "xiaomihub"
    assert isinstance(prop["rtt_ms"], float) and prop["rtt_ms"] >= 0.0

    svc_cmds = [c for c in mock_ha_ws.commands if c.get("type") == "call_service"]
    assert len(svc_cmds) == 1
    assert svc_cmds[0]["return_response"] is True
    assert svc_cmds[0]["domain"] == "unihome"
    assert svc_cmds[0]["service"] == "get_property"

    rc_ok = await live_probe.main(["prop", "100001", "2", "1", "--url", mock_ha_ws.url])
    out_ok = capsys.readouterr().out
    assert rc_ok == 0
    assert "100001 2.1 = 78" in out_ok
    assert "source=xiaomihub" in out_ok

    rc_err = await live_probe.main(["prop", "999999", "2", "1", "--url", mock_ha_ws.url])
    err_txt = capsys.readouterr().err
    assert rc_err == 1
    assert "unknown UniHome device" in err_txt
