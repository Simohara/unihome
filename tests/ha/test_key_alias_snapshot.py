"""A cloud snapshot saved by an older version may still hold ``<did>.sN`` key rows: skip them."""
from __future__ import annotations

from types import SimpleNamespace
from typing import Any

from custom_components.unihome.cloud import CloudAccountManager

from .conftest import MemStore


def test_snapshot_key_alias_rows_are_not_devices(tmp_path) -> None:
    mem: dict[str, Any] = {}
    acc = CloudAccountManager(SimpleNamespace(config=SimpleNamespace(config_dir=str(tmp_path))),
                              store_factory=lambda k: MemStore(mem, k))
    acc.data = {"devices": [
        {"did": "100000001", "model": "xiaomi.switch.pro3", "name": "switch", "room": "Hall"},
        {"did": "100000001.s2", "model": "xiaomi.switch.pro3", "name": "left key"},
        {"did": "100000001.s3", "model": "xiaomi.switch.pro3", "name": "middle key"},
        {"did": "blt.3.1abcdefgh0s00", "model": "miaomiaoce.sensor_ht.t8", "name": "thermometer"},
    ]}
    assert [d.did for d in acc.devices()] == ["100000001", "blt.3.1abcdefgh0s00"]
