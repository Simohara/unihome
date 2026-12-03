"""Small async helpers for the t-e2e tests."""
from __future__ import annotations

from tests.helpers import poll_until as until  # noqa: F401  (re-exported)


def record(scenario: str, **values) -> None:
    """Append one timing row to ``$UNIHOME_E2E_TIMINGS`` (JSON lines) when it is set.

    Used to fill docs/perf.md; a normal test run writes nothing."""
    import json
    import os

    path = os.environ.get("UNIHOME_E2E_TIMINGS")
    if not path:
        return
    with open(path, "a", encoding="utf-8") as f:
        f.write(json.dumps({"scenario": scenario, **values}, sort_keys=True) + "\n")
