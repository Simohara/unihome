"""Build the golden values that pin dedup3's merged code (run once on the pre-merge tree).

``.venv/bin/python -m tests.dedup3.make_golden`` writes tests/dedup3/golden.json. The pin
tests compare the current code to that file, so a merge that changes any output fails.
"""
from __future__ import annotations

import dataclasses
import json
import sys
from pathlib import Path
from typing import Any

HERE = Path(__file__).parent
ROOT = HERE.parent.parent

TOKEN = "0123456789abcdef0123456789abcdef"
PUBKEY = "ssh-ed25519 AAAAC3NzaC1lZDI1NTE5AAAAIFAKEFAKEFAKE fake@test"

# words the keyword mappers see in real specs, plus edge cases (case, Chinese, empty)
WORDS = (
    "", "Auto", "auto mode", "Cool", "Cooling", "Heat", "Warm", "HEAT_COOL", "heat cool", "Dry",
    "Dehumidify", "Fan", "Wind", "Ventilation", "Sleep", "Idle", "Standby", "Wait", "Error",
    "Fault", "Abnormal", "Stuck", "Trapped", "Go Charging", "Returning", "Go Home", "Back",
    "Charging", "Charged", "Dock", "Full", "Paused", "Pause", "Sweeping", "Cleaning", "Mopping",
    "Working", "Busy", "Zone", "Spot", "Room", "Clear", "Stop", "Off", "power off", "Shut down",
    "关闭", "关机", "关", "制冷", "制热", "送风", "除湿", "自动", "智能", "故障", "回充", "暂停",
    "充电", "基站", "扫地", "拖地", "待机", "休眠", "空闲", "停止", "Dust Collecting", "Washing",
    "Drying", "blow", "hot", "cold", "refrigerate", "  Cool  ", "AUTO", "unknown", "123",
)

NUMERIC = ("", "0", "1", "-1", "1.5", "1e3", " 2 ", "nan", "inf", "-inf", "0x10", "abc", "1_000",
           "１２", "1.2.3", "+3", ".5", "5.", "e", "true")
MACS = ("", "AA:BB:CC:DD:EE:FF", "aa:bb:cc:dd:ee:ff", "aabbccddeeff", "AA-BB-CC-DD-EE-FF",
        "AA:BB:CC:DD:EE", "GG:BB:CC:DD:EE:FF", "aabb.ccdd.eeff", " AA:BB:CC:DD:EE:FF ",
        "AABBCCDDEEFF00", "0", "not a mac")


def _plans() -> dict[str, Any]:
    from unihome.core.types import DeviceInfo
    from unihome.transports.gateway_root.root import RootManager

    m = RootManager()
    out: dict[str, Any] = {}
    for model in ("lumi.gateway.mgl03", "lumi.gateway.mcn001", "lumi.gateway.aqcn02",
                  "xiaomi.router.rd08", "x.unknown"):
        for pk in (None, PUBKEY):
            for reveal in (False, True):
                for ip, tok in (("10.0.0.9", TOKEN), (None, None)):
                    p = m.plan(DeviceInfo(did="1", model=model, ip=ip, token=tok),
                               pubkey=pk, reveal_token=reveal)
                    key = f"{model}|key={pk is not None}|reveal={reveal}|ip={ip}"
                    out[key] = dataclasses.asdict(p) | {"auto_runnable": p.auto_runnable}
    return out


def _mappers() -> dict[str, Any]:
    sys.path.insert(0, str(ROOT / "tests" / "ha" / "stubs"))
    from custom_components.unihome.climate import hvac_for
    from custom_components.unihome.vacuum import activity_word
    from unihome.core.customizes.converters import hvac_mode_from_text, vacuum_state_from_text

    return {
        "hvac_for": {w: (None if (m := hvac_for(w)) is None else str(m)) for w in WORDS},
        "activity_word": {w: activity_word(w) for w in WORDS},
        "hvac_mode_from_text": {w: hvac_mode_from_text(w) for w in WORDS},
        "vacuum_state_from_text": {w: vacuum_state_from_text(w) for w in WORDS},
    }


def _predicates() -> dict[str, Any]:
    from unihome.ble.mibeacon import is_mac
    from unihome.core.values import _numeric_str

    return {"numeric_str": {s: _numeric_str(s) for s in NUMERIC},
            "is_mac": {s: is_mac(s) for s in MACS}}


def build() -> dict[str, Any]:
    return {"plans": _plans(), "mappers": _mappers(), "predicates": _predicates()}


if __name__ == "__main__":
    (HERE / "golden.json").write_text(json.dumps(build(), ensure_ascii=False, indent=1, sort_keys=True) + "\n",
                                      encoding="utf-8")
