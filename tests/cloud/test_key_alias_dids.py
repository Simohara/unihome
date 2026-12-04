"""``<did>.sN`` per-key rows of multi-key switches are not devices."""
from __future__ import annotations

import pytest

from unihome.transports.cloud.api import is_key_alias_did, parse_device


@pytest.mark.parametrize("did", ["100000001.s2", "100000001.s3", "100000001.s12"])
def test_key_alias_rows_are_dropped(did: str) -> None:
    assert is_key_alias_did(did)
    assert parse_device({"did": did, "model": "xiaomi.switch.pro3", "name": "left key"}) is None


@pytest.mark.parametrize("did", [
    "100000001",                   # the parent switch itself keeps every key
    "blt.3.1abcdefgh0s00",         # BLE did ending in "s00" but without the ".sN" suffix
    "group.2100000000000000001",
    "ir.1200000000000000001",
    "lumi.158d000000000001",
])
def test_real_devices_are_kept(did: str) -> None:
    assert not is_key_alias_did(did)
    info = parse_device({"did": did, "model": "xiaomi.switch.pro3"})
    assert info is not None and info.did == did
