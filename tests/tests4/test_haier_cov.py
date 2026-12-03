"""Edge-case coverage for the Haier LAN codec, platform options, client and transport."""
from __future__ import annotations

import asyncio
import json
import struct
from collections.abc import Callable
from types import SimpleNamespace
from typing import Any

import pytest

from unihome.core.bus import AVAILABILITY, EventBus
from unihome.core.types import ActionCall, PropKey, PropValue
from unihome.platforms.haier import (
    HaierLanClient,
    HaierLanConfig,
    HaierLanTransport,
    HaierPlatform,
    probe_haier_lan,
)
from unihome.platforms.haier import protocol as hp
from unihome.platforms.haier.protocol import (
    MSG_HELLO,
    MSG_HELLO_ACK,
    MSG_SET_REQ,
    MSG_SET_RSP,
    MSG_STATUS_REQ,
    MSG_STATUS_RSP,
    HaierProtocolError,
    pack_frame,
    unpack_frame,
)
from unihome.transports.base import NotSupported, TransportError

KEY = bytes(range(16))


def test_derive_aes_key_variants() -> None:
    assert hp.derive_aes_key("") is None and hp.derive_aes_key(None) is None
    assert hp.derive_aes_key(KEY) == KEY
    assert len(hp.derive_aes_key(b"short")) == 16
    assert hp.derive_aes_key("00" * 16) == bytes(16)
    assert len(hp.derive_aes_key("z" * 32)) == 16          # not hex: hashed as a passphrase
    assert hp.derive_aes_key(" pass ") == hp.derive_aes_key("pass")


def test_frame_codec_error_paths() -> None:
    with pytest.raises(HaierProtocolError, match="invalid AES IV"):
        pack_frame(1, MSG_HELLO, {"a": 1}, aes_key=KEY, iv=b"\x00" * 4)
    plain = pack_frame(1, MSG_HELLO, b"raw-bytes")
    frame, used = unpack_frame(plain)
    assert frame.payload == b"raw-bytes" and frame.encrypted is False and used == len(plain)
    with pytest.raises(HaierProtocolError, match="incomplete"):
        unpack_frame(b"\xaa\x55")
    with pytest.raises(HaierProtocolError, match="bad magic"):
        unpack_frame(b"\x00" * 12)
    hdr = struct.pack("!2sBBHH", hp.FRAME_MAGIC, 9, 1, 1, 0)
    with pytest.raises(HaierProtocolError, match="unsupported frame version"):
        unpack_frame(hdr + b"\x00\x00")
    with pytest.raises(HaierProtocolError, match="truncated"):
        unpack_frame(plain[:-4])
    enc = pack_frame(1, MSG_HELLO, {"a": 1}, aes_key=KEY)
    with pytest.raises(HaierProtocolError, match="without key"):
        unpack_frame(enc)
    short = pack_frame(1, MSG_HELLO, b"x" * 4, aes_key=KEY)
    # re-frame a too-short "ciphertext" with a valid CRC
    body = b"\x00" * 8
    hdr2 = struct.pack("!2sBBHH", hp.FRAME_MAGIC, 1, MSG_HELLO | 0x80, 1, len(body))
    crc = struct.pack("!H", hp.crc16_ccitt(hdr2 + body))
    with pytest.raises(HaierProtocolError, match="too short"):
        unpack_frame(hdr2 + body + crc, aes_key=KEY)
    assert short  # sanity: a normal encrypted frame builds
    wrong = hdr2[:6] + hdr2[6:]
    body3 = bytes(32)                                           # decrypts to invalid padding
    hdr3 = struct.pack("!2sBBHH", hp.FRAME_MAGIC, 1, MSG_HELLO | 0x80, 1, len(body3))
    crc3 = struct.pack("!H", hp.crc16_ccitt(hdr3 + body3))
    with pytest.raises(HaierProtocolError, match="decrypt/padding"):
        unpack_frame(hdr3 + body3 + crc3, aes_key=KEY)
    assert wrong


def test_decode_json_payload_errors() -> None:
    def frame_of(payload: bytes) -> Any:
        return unpack_frame(pack_frame(1, MSG_HELLO, payload))[0]

    for payload in (b"\xff\xfe", b"{bad", b"[1]"):
        with pytest.raises(HaierProtocolError):
            hp.decode_json_payload(frame_of(payload))
    assert hp.build_hello_payload()["op"] == "hello"
    assert hp.build_status_payload("m")["mac"] == "m"
    assert hp.build_command_payload({"a": 1})["attrs"] == {"a": 1}


def test_platform_builds_transport_with_provider_key() -> None:
    plat = HaierPlatform()
    spec = plat.transports()[0]
    seen: list[str] = []
    providers = SimpleNamespace(haier_key=lambda host: seen.append(host) or "from-provider")
    tr = spec.factory(EventBus(), {"host": "10.0.0.5", "port": "1234", "timeout": "1.5"}, providers)
    cfg = next(iter(tr._devs.values())).cfg
    assert seen == ["10.0.0.5"] and cfg.key == "from-provider" and cfg.port == 1234 and cfg.timeout == 1.5
    no_getter = spec.factory(EventBus(), {"host": "h", "key": "k", "mac": "aa"}, SimpleNamespace())
    assert next(iter(no_getter._devs.values())).cfg.key == "k"
    assert spec.factory(EventBus(), {"host": "h"}, None) is not None


Script = Callable[[Any, bytes], "bytes | str | None"]


async def _serve(script: Script, aes_key: bytes | None = None):
    """Loopback server: `script(frame, raw_buf)` returns reply bytes, 'close', or None (silence)."""

    async def handle(reader: asyncio.StreamReader, writer: asyncio.StreamWriter) -> None:
        buf = bytearray()
        try:
            while True:
                data = await reader.read(4096)
                if not data:
                    return
                buf.extend(data)
                frame, used = unpack_frame(bytes(buf), aes_key=aes_key)
                del buf[:used]
                out = script(frame, bytes(buf))
                if out == "close":
                    return
                if isinstance(out, bytes):
                    writer.write(out)
                    await writer.drain()
        finally:
            writer.close()

    server = await asyncio.start_server(handle, "127.0.0.1", 0)
    return server, server.sockets[0].getsockname()[1]


def _good(frame: Any) -> bytes | None:
    if frame.msg_type == MSG_HELLO:
        return pack_frame(frame.seq, MSG_HELLO_ACK, {"model": "LHPA200-1.0HU1", "mac": "aa"})
    if frame.msg_type == MSG_STATUS_REQ:
        return pack_frame(frame.seq, MSG_STATUS_RSP, {"current_temp": 40.0})   # attrs not nested
    if frame.msg_type == MSG_SET_REQ:
        return pack_frame(frame.seq, MSG_SET_RSP, {"ok": True})
    return None


async def _client(port: int, **kw: Any) -> HaierLanClient:
    return HaierLanClient(HaierLanConfig(host="127.0.0.1", port=port, timeout=kw.pop("timeout", 1.0), **kw))


async def test_client_status_without_attrs_key_and_property_clamping() -> None:
    server, port = await _serve(lambda f, _b: _good(f))
    sent: list[dict] = []
    try:
        client = await _client(port)
        await client.connect()
        assert await client.get_status() == {"current_temp": 40.0}
        with pytest.raises(NotSupported, match="not writable"):
            await client.set_property("current_temp", 1)
        with pytest.raises(NotSupported):
            await client.set_property("nope", 1)
        orig = client._exchange

        async def spy(msg_type: int, payload: dict, *, expect: int) -> dict:
            sent.append(payload)
            return await orig(msg_type, payload, expect=expect)

        client._exchange = spy  # type: ignore[method-assign]
        await client.set_property("target_temp", 999)
        await client.set_property("target_temp", 1)
        await client.set_property("mode", "eco")
        assert [p["attrs"].get("target_temp") for p in sent[:2]] == [75.0, 35.0]
        assert sent[2]["attrs"] == {"mode": "eco"}
        await client.close()
        await client.close()
    finally:
        server.close()
        await server.wait_closed()


async def test_exchange_failure_modes() -> None:
    state = {"mode": "hello_only"}

    def script(frame: Any, _buf: bytes) -> bytes | str | None:
        if frame.msg_type == MSG_HELLO:
            return _good(frame)
        mode = state["mode"]
        if mode == "close":
            return "close"
        if mode == "silent":
            return None
        if mode == "wrong_type":
            return pack_frame(frame.seq, MSG_SET_RSP, {"x": 1})
        if mode == "junk":
            return b"\x00" * 16
        if mode == "partial":
            return pack_frame(frame.seq, MSG_STATUS_RSP, {"x": 1})[:5]
        if mode == "not_json":
            return pack_frame(frame.seq, MSG_STATUS_RSP, b"not json")
        if mode == "flood":
            return struct.pack("!2sBBHH", hp.FRAME_MAGIC, 1, MSG_STATUS_RSP, 1, 65535) + b"\x00" * 70000
        return None

    server, port = await _serve(script)
    client = await _client(port, timeout=0.3)
    try:
        with pytest.raises(TransportError, match="not connected"):
            await client.get_status()
        await client.connect()
        for mode, exc, text in [
            ("close", TransportError, "peer closed"),
            ("wrong_type", TransportError, "unexpected haier reply"),
            ("junk", TransportError, "bad magic"),
            ("not_json", TransportError, "invalid frame JSON"),
            ("flood", TransportError, "exceeded limit"),
            ("silent", TimeoutError, None),
            ("partial", TimeoutError, None),
        ]:
            state["mode"] = mode
            await client.connect()
            with pytest.raises(exc, match=text):
                await client.get_status()
    finally:
        await client.close()
        server.close()
        await server.wait_closed()


async def test_connect_closes_when_hello_fails() -> None:
    server, port = await _serve(lambda f, _b: pack_frame(f.seq, MSG_STATUS_RSP, {"x": 1}))
    try:
        client = await _client(port)
        with pytest.raises(TransportError, match="unexpected"):
            await client.connect()
        assert client._writer is None
    finally:
        server.close()
        await server.wait_closed()


async def test_probe_reports_connection_failure() -> None:
    server, port = await _serve(lambda f, _b: None)
    server.close()
    await server.wait_closed()
    result = await probe_haier_lan("127.0.0.1", port=port, timeout=0.3)
    assert result["reachable"] is False and result["error"]


async def test_transport_error_paths_and_availability() -> None:
    server, port = await _serve(lambda f, _b: _good(f))
    bus = EventBus()
    avail: list[Any] = []
    bus.subscribe(AVAILABILITY, avail.append)
    cfg = HaierLanConfig(host="127.0.0.1", port=port, mac="", name="Heater", timeout=1.0)
    empty = HaierLanTransport(bus)
    await empty.start()
    assert empty.health.state == "idle" and empty.health.connected is False
    await empty.stop()
    tr = HaierLanTransport(bus, [cfg])
    did = "haier:127.0.0.1"
    try:
        await tr.start()
        assert tr.health.connected and [d.name for d in await tr.list_devices()] == ["Heater"]
        assert tr.can_reach(did) and not tr.can_reach("other")
        with pytest.raises(NotSupported, match="unknown device"):
            await tr.get_props([PropKey("nope", 1, 1)])
        with pytest.raises(NotSupported, match="unknown device"):
            await tr.set_props([(PropKey("nope", 1, 1), 1)])
        with pytest.raises(NotSupported, match="invalid property index"):
            await tr.set_props([(PropKey(did, 1, 99), 1)])
        got = await tr.get_props([PropKey(did, 1, 4), PropKey(did, 1, 999)])
        assert got[0].value == 40.0 and got[1].value is None
        await tr.get_props([PropKey(did, 1, 4)])
        assert len(avail) == 1                         # availability is only published on change
        with pytest.raises(NotSupported, match="not writable"):
            await tr.set_props([(PropKey(did, 1, 4), 1)])
        res = await tr.set_props([(PropKey(did, 1, 3), 50.0), PropValue(PropKey(did, 1, 1), True)])
        assert [r.value for r in res] == [50.0, True]
        with pytest.raises(NotSupported, match="not supported"):
            await tr.call_action(ActionCall(did, 1, 1, []))
    finally:
        await tr.stop()
        server.close()
        await server.wait_closed()
    assert not tr.can_reach(did)


async def test_transport_wraps_connection_errors() -> None:
    server, port = await _serve(lambda f, _b: None)
    server.close()
    await server.wait_closed()
    tr = HaierLanTransport(EventBus(), [HaierLanConfig(host="127.0.0.1", port=port, mac="aa", timeout=0.3)])
    await tr.start()
    with pytest.raises(TransportError):
        await tr.get_props([PropKey("haier:aa", 1, 1)])
    with pytest.raises(TransportError):
        await tr.set_props([(PropKey("haier:aa", 1, 3), 50.0)])
    assert json.dumps(tr.health.state)
