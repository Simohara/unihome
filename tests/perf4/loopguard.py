"""A blocking-call detector for tests: records file, process and socket calls made on the event-loop thread.

Only the outermost call counts (``Path.is_file`` calling ``os.stat`` is one hit) and only when the
direct caller lives in this repository, so asyncio, pytest and importlib internals are ignored.
Work that was moved to an executor runs on another thread and is not counted.
"""
from __future__ import annotations

import builtins
import contextlib
import os
import pathlib
import shutil
import socket
import subprocess
import sys
import threading
import time
from collections.abc import Iterator
from pathlib import Path

REPO = str(Path(__file__).resolve().parents[2])
_PATH_METHODS = ("read_text", "write_text", "read_bytes", "write_bytes", "exists", "is_file", "is_dir", "mkdir",
                 "iterdir", "stat", "unlink", "rename", "replace", "glob", "rglob", "touch", "open", "resolve",
                 "samefile", "expanduser")
_OS = ("stat", "lstat", "listdir", "scandir", "replace", "rename", "makedirs", "mkdir", "remove", "unlink",
       "fsync", "access", "readlink", "walk")
_OS_PATH = ("isfile", "isdir", "exists", "realpath", "getsize")
_SHUTIL = ("which", "copy", "copy2", "copyfile", "copytree", "move", "rmtree", "disk_usage")
_SOCKET = ("create_connection", "getaddrinfo", "gethostbyname")
_SUBPROCESS = ("run", "check_output", "check_call", "call")


@contextlib.contextmanager
def guard(extra_ok: tuple[str, ...] = ()) -> Iterator[list[str]]:
    """Patch the blocking stdlib entry points; the yielded list collects ``"name @ file:line"`` hits."""
    hits: list[str] = []
    local = threading.local()
    main = threading.get_ident()
    undo: list[tuple[object, str, object]] = []

    def wrap(obj: object, attr: str, label: str) -> None:
        orig = getattr(obj, attr)

        def w(*a, **k):
            if threading.get_ident() == main and not getattr(local, "busy", False):
                fr = sys._getframe(1)
                fn = fr.f_code.co_filename
                if fn.startswith(REPO) and "/tests/" not in fn and not any(x in fn for x in extra_ok):
                    hits.append(f"{label} @ {fn[len(REPO) + 1:]}:{fr.f_lineno}")
            local.busy = True
            try:
                return orig(*a, **k)
            finally:
                local.busy = False

        w.__wrapped__ = orig  # type: ignore[attr-defined]
        undo.append((obj, attr, orig))
        setattr(obj, attr, w)

    wrap(time, "sleep", "time.sleep")
    wrap(builtins, "open", "open")
    for a in _OS:
        if hasattr(os, a):
            wrap(os, a, f"os.{a}")
    for a in _OS_PATH:
        wrap(os.path, a, f"os.path.{a}")
    for a in _PATH_METHODS:
        wrap(pathlib.Path, a, f"Path.{a}")
    for a in _SHUTIL:
        wrap(shutil, a, f"shutil.{a}")
    for a in _SOCKET:
        wrap(socket, a, f"socket.{a}")
    for a in _SUBPROCESS:
        wrap(subprocess, a, f"subprocess.{a}")
    try:
        yield hits
    finally:
        for obj, attr, orig in reversed(undo):
            setattr(obj, attr, orig)
