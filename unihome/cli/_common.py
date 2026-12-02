"""Shared CLI formatting and safe JSON file I/O helpers."""
from __future__ import annotations

import json
import os
import secrets
from collections.abc import Sequence
from pathlib import Path
from typing import Any


def format_table(rows: Sequence[Sequence[str]]) -> str:
    """Format rows (first row is header) into space-aligned fixed-width columns."""
    if not rows:
        return ""
    ncols = len(rows[0])
    widths = [max(len(r[i]) for r in rows) for i in range(ncols)]
    return "\n".join(
        "  ".join(c.ljust(w) for c, w in zip(r, widths, strict=True)).rstrip()
        for r in rows
    )


def atomic_write_json(path: Path, data: Any, *, indent: int = 2, mode: int = 0o600) -> None:
    """Atomically write *data* as UTF-8 JSON, fsyncing and cleaning up temp files on error."""
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(f".{path.name}.{secrets.token_hex(4)}.tmp")
    raw = json.dumps(data, indent=indent, ensure_ascii=False).encode("utf-8")
    fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, mode)
    try:
        try:
            os.fchmod(fd, mode)
        except OSError:
            pass
        with os.fdopen(fd, "wb") as fh:
            fh.write(raw)
            fh.flush()
            os.fsync(fh.fileno())
        os.replace(tmp, path)
    except BaseException:
        try:
            os.unlink(tmp)
        except OSError:
            pass
        raise


def read_json_file(path: Path, *, error_cls: type[Exception] = ValueError, label: str = "JSON") -> Any:
    """Read and decode a UTF-8 JSON file, raising *error_cls* on OS or parse errors."""
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError) as exc:
        raise error_cls(f"Invalid {label} in {path}: {exc}") from exc
