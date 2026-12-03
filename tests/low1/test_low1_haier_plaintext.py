"""R9 L11: with a key configured, plaintext Haier frames are rejected (mirrors S3 for BTHome)."""
from __future__ import annotations

import asyncio

import pytest

from unihome.platforms.haier.protocol import (
    MSG_HELLO,
    MSG_HELLO_ACK,
    HaierProtocolError,
    decode_json_payload,
    derive_aes_key,
    pack_frame,
    unpack_frame,
)
from unihome.platforms.haier.transport import HaierLanClient, HaierLanConfig
from unihome.transports.base import TransportError

KEY_HEX = "00112233445566778899aabbccddeeff"
KEY = derive_aes_key(KEY_HEX)


def test_plaintext_frame_is_rejected_when_a_key_is_set() -> None:
    plain = pack_frame(1, MSG_HELLO_ACK, {"model": "LHPA200-1.0HU1"})
    with pytest.raises(HaierProtocolError, match="plaintext"):
        unpack_frame(plain, aes_key=KEY)


def test_plaintext_still_works_without_a_key_and_encrypted_with_one() -> None:
    plain = pack_frame(1, MSG_HELLO_ACK, {"a": 1})
    frame, used = unpack_frame(plain)
    assert not frame.encrypted and used == len(plain) and decode_json_payload(frame) == {"a": 1}
    enc = pack_frame(2, MSG_HELLO_ACK, {"a": 2}, aes_key=KEY)
    frame2, _ = unpack_frame(enc, aes_key=KEY)
    assert frame2.encrypted and decode_json_payload(frame2) == {"a": 2}


async def test_client_with_key_drops_a_plaintext_reply_from_the_peer() -> None:
    async def handle(reader: asyncio.StreamReader, writer: asyncio.StreamWriter) -> None:
        try:
            data = await reader.read(4096)
            frame, _ = unpack_frame(data, aes_key=KEY)
            assert frame.msg_type == MSG_HELLO
            # a man in the middle (or a downgraded device) answers in plaintext
            writer.write(pack_frame(frame.seq, MSG_HELLO_ACK, {"model": "FAKE", "mac": "001122334455"}))
            await writer.drain()
            await asyncio.sleep(0.2)
        finally:
            writer.close()

    server = await asyncio.start_server(handle, "127.0.0.1", 0)
    port = server.sockets[0].getsockname()[1]
    try:
        client = HaierLanClient(HaierLanConfig(host="127.0.0.1", port=port, mac="001122334455", key=KEY_HEX, timeout=2.0))
        with pytest.raises(TransportError, match="plaintext"):
            await client.connect()
        await client.close()
    finally:
        server.close()
        await server.wait_closed()
