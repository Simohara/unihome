"""MQTT packet types as the 4-bit type nibble, plus framing helpers in that form.

:mod:`unihome.net.mqtt` uses whole first bytes (``PUBLISH = 0x30``). The daemon and cloud
clients (and the fake brokers in their tests) speak the nibble form, so they share these.
"""
from __future__ import annotations

import asyncio

from unihome.net import mqtt as _n

CONNECT, CONNACK, PUBLISH, PUBACK, PUBREC, PUBREL, PUBCOMP = 1, 2, 3, 4, 5, 6, 7
SUBSCRIBE, SUBACK, UNSUBSCRIBE, UNSUBACK, PINGREQ, PINGRESP, DISCONNECT = 8, 9, 10, 11, 12, 13, 14

MAX_PACKET = 1 << 20  # refuse any broker packet above 1 MiB


def packet(ptype: int, flags: int, body: bytes) -> bytes:
    """One packet from its type nibble, flag nibble and body."""
    return _n.packet((ptype << 4) | flags, body)


async def read_packet(reader: asyncio.StreamReader) -> tuple[int, int, bytes]:
    """``(type nibble, flag nibble, body)`` of the next packet (at most :data:`MAX_PACKET`)."""
    hdr, body = await _n.read_packet(reader, MAX_PACKET)
    return hdr >> 4, hdr & 0x0F, body
