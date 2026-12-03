"""Sample SGCC rows for the statistics pin (fake values)."""
from __future__ import annotations

from typing import Any

DAILY: list[dict[str, Any]] = [
    {"date": "2026-11-03", "total_usage": 12.5, "peak_usage": 4.0, "valley_usage": 3.0, "tip_usage": 1.0},
    {"date": "2026-11-01", "total_usage": 9.0, "peak_usage": 2.0, "valley_usage": None},
    {"date": "", "total_usage": 99},
    {"date": "2026-11-02", "total_usage": -1, "flat_usage": 5.0},
    {"date": "2026-12-01", "total_usage": "3.25", "valley_usage": "1.5"},
]
COSTS: list[dict[str, Any]] = [
    {"date": "2026-11-03", "cost": 6.12345, "periods": {"peak": 2.5, "valley": 0.75, "flat": 1.0}},
    {"date": "2026-11-02", "cost": -3, "periods": {"peak": None}},
    {"date": "2026-12-05", "cost": "1.5", "periods": {"valley": 0.2}},
    {"date": None, "cost": 100},
    {"date": "2026-11-05", "cost": 2.0, "periods": "bad"},
]


def build() -> Any:
    from unihome.platforms.sgcc import statistics as S

    out = {"all": S.build_all_account_statistics("户号 3101-2345-6789", DAILY, COSTS),
           "all_tz": S.build_all_account_statistics("42", DAILY, COSTS, "+00:00"),
           "empty": S.build_all_account_statistics("42", [], [])}
    return [[list(s) for s in out["all"]], out]
