"""MQTT packet types as the 4-bit type nibble, plus framing helpers in that form.

:mod:`unihome.net.mqtt` uses whole first bytes (``PUBLISH = 0x30``). The daemon and cloud
clients (and the fake brokers in their tests) speak the nibble form, so they share these.
"""
from __future__ import annotations

import asyncio

from unihome.net import mqtt as _n

CONNECT = _n.CONNECT >> 4
CONNACK = _n.CONNACK >> 4
PUBLISH = _n.PUBLISH >> 4
PUBACK = _n.PUBACK >> 4
PUBREC = _n.PUBREC >> 4
PUBREL = _n.PUBREL >> 4
PUBCOMP = _n.PUBCOMP >> 4
SUBSCRIBE = _n.SUBSCRIBE >> 4
SUBACK = _n.SUBACK >> 4
UNSUBSCRIBE = _n.UNSUBSCRIBE >> 4
UNSUBACK = _n.UNSUBACK >> 4
PINGREQ = _n.PINGREQ >> 4
PINGRESP = _n.PINGRESP >> 4
DISCONNECT = _n.DISCONNECT >> 4

MAX_PACKET = _n.MAX_PACKET  # refuse any broker packet above 1 MiB


def packet(ptype: int, flags: int, body: bytes) -> bytes:
    """One packet from its type nibble, flag nibble and body."""
    return _n.packet((ptype << 4) | flags, body)


async def read_packet(reader: asyncio.StreamReader) -> tuple[int, int, bytes]:
    """``(type nibble, flag nibble, body)`` of the next packet (at most :data:`MAX_PACKET`)."""
    hdr, body = await _n.read_packet(reader, MAX_PACKET)
    return hdr >> 4, hdr & 0x0F, body
