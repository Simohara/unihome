"""Find containers that keep growing: walk an object graph and record every container's length.

``sizes(root)`` returns ``{path: len}`` for every list/dict/set/deque/OrderedDict reachable from
``root`` through instance attributes (``__dict__`` and ``__slots__``) and container items, up to
``depth`` levels. Comparing two snapshots taken some simulated hours apart shows what grows with
time instead of with the size of the home.
"""
from __future__ import annotations

import asyncio
import collections
import types
from typing import Any

_SKIP = (types.ModuleType, types.FunctionType, types.BuiltinFunctionType, types.MethodType, type,
         str, bytes, bytearray, int, float, bool, type(None), asyncio.AbstractEventLoop)
_CONTAINERS = (list, dict, set, frozenset, tuple, collections.deque)


def _attrs(obj: Any) -> list[tuple[str, Any]]:
    out: list[tuple[str, Any]] = []
    d = getattr(obj, "__dict__", None)
    if isinstance(d, dict):
        out.extend(d.items())
    for cls in type(obj).__mro__:
        for name in getattr(cls, "__slots__", ()) or ():
            if isinstance(name, str) and name not in ("__dict__", "__weakref__"):
                try:
                    out.append((name, getattr(obj, name)))
                except AttributeError:
                    pass
    return out


def sizes(*roots: tuple[str, Any], depth: int = 6) -> dict[str, int]:
    seen: set[int] = set()
    out: dict[str, int] = {}

    def walk(path: str, obj: Any, level: int) -> None:
        if isinstance(obj, _SKIP) or id(obj) in seen or level > depth:
            return
        seen.add(id(obj))
        if isinstance(obj, _CONTAINERS):
            bounded = isinstance(obj, collections.deque) and obj.maxlen is not None
            if not isinstance(obj, (tuple, frozenset)) and not bounded:
                out[path] = max(out.get(path, 0), len(obj))
            if isinstance(obj, dict):
                items = list(obj.items())[:64]
                for _k, v in items:
                    walk(f"{path}[*]", v, level + 1)
            else:
                for v in list(obj)[:64]:
                    walk(f"{path}[*]", v, level + 1)
            return
        if type(obj).__module__.startswith(("unihome", "custom_components")):
            for name, v in _attrs(obj):
                walk(f"{path}.{name}", v, level + 1)

    for name, root in roots:
        walk(name, root, 0)
    return out


def grown(before: dict[str, int], after: dict[str, int], *, slack: int = 8) -> dict[str, tuple[int, int]]:
    """Containers present in both snapshots whose length grew by more than ``slack``."""
    return {p: (before[p], n) for p, n in after.items() if p in before and n > before[p] + slack}
