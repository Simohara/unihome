"""R9 S3: a BTHome device with a bindkey only accepts encrypted frames.

Before the fix a plaintext BTHome v2 frame with a keyed device's MAC (as the advertiser address,
or in the payload's MAC field) was published as that device's state and events, so anyone in
radio range could fake a door, motion or button press of an encrypted sensor.
"""
from __future__ import annotations

import struct

from cryptography.hazmat.primitives.ciphers.aead import AESCCM

from unihome.ble import BTHOME_V2_UUID16, BleAdapter, BleKeyInfo, BleSettings, CachedKeyProvider
from unihome.core import bus as busmod
from unihome.core.bus import EventBus

MAC = "54:48:E6:8F:80:A5"
KEY = bytes.fromhex("231d39c1d7cc1ab1aee224cd096db932")      # BTHome spec example key (fake)
# v2 plain: door=open, button=press
PLAIN = bytes([0x40, 0x1A, 1, 0x3A, 0x01])


def _adapter():
    bus = EventBus()
    got: list = []
    bus.subscribe(busmod.PROP, got.append)
    bus.subscribe(busmod.EVENT, got.append)
    keys = CachedKeyProvider([BleKeyInfo(mac=MAC, bindkey=KEY, did="door1")])
    return BleAdapter(bus, keys, BleSettings(publish_rssi=False)), got


def _encrypted(counter: int) -> bytes:
    mac_b = bytes.fromhex(MAC.replace(":", ""))
    cnt = struct.pack("<I", counter)
    nonce = mac_b + struct.pack("<HB", BTHOME_V2_UUID16, 0x41) + cnt
    ct = AESCCM(KEY, tag_length=4).encrypt(nonce, bytes([0x1A, 0]), None)
    return bytes([0x41]) + ct[:-4] + cnt + ct[-4:]


def test_plaintext_frame_from_keyed_mac_is_rejected():
    ad, got = _adapter()
    assert ad.ingest_bthome(BTHOME_V2_UUID16, PLAIN, mac=MAC) == 0
    assert got == []
    assert ad.stats["plain_rejected"] == 1


def test_plaintext_frame_naming_keyed_mac_in_payload_is_rejected():
    ad, got = _adapter()
    mac_le = bytes(reversed(bytes.fromhex(MAC.replace(":", ""))))
    spoof = bytes([0x42]) + mac_le + PLAIN[1:]          # has-MAC flag, advertised from another address
    assert ad.ingest_bthome(BTHOME_V2_UUID16, spoof, mac="11:22:33:44:55:66") == 0
    assert got == []


def test_plaintext_rejected_even_after_device_was_seen_encrypted():
    ad, got = _adapter()
    assert ad.ingest_bthome(BTHOME_V2_UUID16, _encrypted(7), mac=MAC) == 1
    assert got[0].key.did == "door1" and got[0].value is False
    assert ad.ingest_bthome(BTHOME_V2_UUID16, PLAIN, mac=MAC) == 0
    assert len(got) == 1


def test_plaintext_device_without_key_still_works():
    bus = EventBus()
    got: list = []
    bus.subscribe(busmod.PROP, got.append)
    ad = BleAdapter(bus, CachedKeyProvider([BleKeyInfo(mac=MAC, did="door1")]), BleSettings(publish_rssi=False))
    assert ad.ingest_bthome(BTHOME_V2_UUID16, PLAIN, mac=MAC) == 2
    assert got[0].value is True
