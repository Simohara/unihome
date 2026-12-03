"""Helpers shared by many test packages (R11 dedup3: one copy instead of one per package).

* :func:`wait_until` (fails the test) and :func:`poll_until` (returns a bool): wait for a condition.
* :func:`check_loopback` / :func:`guard_loopback`: the "sockets reach loopback only" safety net.
* :func:`short_tempdir`: a short private directory for Unix sockets.
* :func:`self_signed`: a throwaway self-signed EC certificate and key (fake, made per call).
* :func:`free_port`, :func:`stream_reader`, :func:`leaves`, :func:`shape`: small fixtures.
* :func:`light_plug_harness` / :func:`add_numbered_lights_plugs`: the HA harness with the
  light and plug specs, used by the perf tests and the HA benches (imports HA lazily).

Nothing here opens a socket to anything but loopback.
"""
from __future__ import annotations

import asyncio
import datetime as _dt
import ipaddress
import shutil
import socket
import tempfile
import time
from collections.abc import Callable, Iterator
from typing import Any

_REAL_CONNECT = socket.socket.connect
_REAL_CONNECT_EX = socket.socket.connect_ex
_REAL_SENDTO = socket.socket.sendto


# ------------------------------------------------------------------ waiting
async def wait_until(pred: Callable[[], Any], timeout: float = 3.0, *, step: float = 0.01,
                     msg: str = "condition not reached", clock: Callable[[], float] | None = None) -> None:
    """Yield to the loop until ``pred()`` holds; raise ``AssertionError(msg)`` after ``timeout``
    seconds (an upper bound, not a delay). ``clock`` defaults to the running loop's clock."""
    now = clock or asyncio.get_running_loop().time
    end = now() + timeout
    while not pred():
        if now() >= end:
            raise AssertionError(msg)
        await asyncio.sleep(step)


async def poll_until(pred: Callable[[], Any], timeout: float = 3.0, step: float = 0.01) -> bool:
    """Poll ``pred()`` for up to ``timeout`` seconds; return whether it held."""
    end = time.monotonic() + timeout
    while time.monotonic() < end:
        if pred():
            return True
        await asyncio.sleep(step)
    return bool(pred())


# ------------------------------------------------------------------ loopback only
def check_loopback(addr: Any) -> None:
    """Refuse a socket address that is a name or a non-loopback IP (tuples only; Unix paths pass)."""
    if isinstance(addr, tuple) and addr:
        host = addr[0]
        try:
            ip = ipaddress.ip_address(host)
        except ValueError as exc:
            raise AssertionError(f"tests must not resolve/connect to names: {host!r}") from exc
        if not ip.is_loopback:
            raise AssertionError(f"tests must not connect to non-loopback {host}")


def guard_loopback(monkeypatch: Any, *, sendto: bool = False) -> None:
    """Patch ``socket.connect`` / ``connect_ex`` (and ``sendto`` if asked) to loopback only."""

    def connect(self, addr):
        check_loopback(addr)
        return _REAL_CONNECT(self, addr)

    def connect_ex(self, addr):
        check_loopback(addr)
        return _REAL_CONNECT_EX(self, addr)

    monkeypatch.setattr(socket.socket, "connect", connect)
    monkeypatch.setattr(socket.socket, "connect_ex", connect_ex)
    if sendto:
        def send_to(self, data, *args):
            check_loopback(args[-1])
            return _REAL_SENDTO(self, data, *args)

        monkeypatch.setattr(socket.socket, "sendto", send_to)


def short_tempdir(prefix: str) -> Iterator[str]:
    """Generator for a fixture: a short private directory (sun_path is limited to ~104 bytes)."""
    d = tempfile.mkdtemp(prefix=prefix)
    yield d
    shutil.rmtree(d, ignore_errors=True)


def free_port() -> int:
    """A loopback TCP port that was free a moment ago."""
    s = socket.socket()
    s.bind(("127.0.0.1", 0))
    port = s.getsockname()[1]
    s.close()
    return port


def stream_reader(data: bytes, eof: bool = True) -> asyncio.StreamReader:
    """A StreamReader that already holds ``data`` (and EOF unless ``eof=False``)."""
    r = asyncio.StreamReader()
    r.feed_data(data)
    if eof:
        r.feed_eof()
    return r


# ------------------------------------------------------------------ nested dicts
def leaves(obj: Any, path: str = "") -> dict[str, Any]:
    """``{".a.b": leaf}`` for every non-dict value of a nested dict."""
    if isinstance(obj, dict):
        out: dict[str, Any] = {}
        for k, v in obj.items():
            out.update(leaves(v, f"{path}.{k}"))
        return out
    return {path: obj}


def shape(obj: Any) -> Any:
    """The nested dict with every leaf replaced by its type name."""
    if isinstance(obj, dict):
        return {k: shape(v) for k, v in obj.items()}
    return type(obj).__name__


# ------------------------------------------------------------------ certificates
def self_signed(cn: str, *, valid_for: _dt.timedelta, valid_before: _dt.timedelta = _dt.timedelta(minutes=5),
                serial: int | None = 1, ca: bool = False) -> tuple[bytes, bytes]:
    """``(cert_pem, key_pem)``: a fresh EC P-256 self-signed certificate for ``cn`` that is valid
    from ``now - valid_before`` to ``now + valid_for``. ``serial=None`` picks a random serial;
    ``ca=True`` adds a critical ``BasicConstraints(ca=True)``. Key is PKCS8, unencrypted."""
    from cryptography import x509
    from cryptography.hazmat.primitives import hashes, serialization
    from cryptography.hazmat.primitives.asymmetric import ec
    from cryptography.x509.oid import NameOID

    key = ec.generate_private_key(ec.SECP256R1())
    name = x509.Name([x509.NameAttribute(NameOID.COMMON_NAME, cn)])
    now = _dt.datetime.now(_dt.UTC)
    b = (x509.CertificateBuilder().subject_name(name).issuer_name(name).public_key(key.public_key())
         .serial_number(x509.random_serial_number() if serial is None else serial)
         .not_valid_before(now - valid_before).not_valid_after(now + valid_for))
    if ca:
        b = b.add_extension(x509.BasicConstraints(ca=True, path_length=None), critical=True)
    cert = b.sign(key, hashes.SHA256())
    return (cert.public_bytes(serialization.Encoding.PEM),
            key.private_bytes(serialization.Encoding.PEM, serialization.PrivateFormat.PKCS8,
                              serialization.NoEncryption()))


# ------------------------------------------------------------------ HA harness with lights and plugs
def light_plug_harness(config_dir: str) -> tuple[Any, Any]:
    """``(hass, harness)``: the HA stub with the fake light and plug specs loaded.

    The HA stubs must be importable (tests/ha/conftest.py or the bench puts them on sys.path)."""
    from homeassistant.core import HomeAssistant

    from tests.ha.conftest import FakeConfigEntries, FakeHttp, Harness, load_doc
    from unihome.core.spec import SpecLoader

    hass = HomeAssistant(config_dir)
    hass.config_entries = FakeConfigEntries(hass)
    hass.http = FakeHttp()
    loader = SpecLoader(None, None)
    loader.add(load_doc("light"), model="fake.light.v1")
    loader.add(load_doc("plug"), model="fake.plug.v1")
    return hass, Harness(hass, loader)


def add_numbered_lights_plugs(h: Any, n: int) -> list[Any]:
    """Add ``n`` devices (plugs at even, lights at odd indexes, dids ``9xxxxx``, all off) on the
    xiaomihub path, mark MQTT 1883 as open, and return the device list."""
    from tests.ha.conftest import light_info, plug_info
    from unihome.core.types import TransportKind

    devs, state = [], {}
    for i in range(n):
        did = f"9{i:05d}"
        if i % 2:
            devs.append(light_info(did=did, name=f"lamp {i}", ip=None))
            state[(did, 2, 1)], state[(did, 2, 2)] = False, 10
        else:
            devs.append(plug_info(did=did, name=f"plug {i}"))
            state[(did, 2, 1)] = False
    h.add(TransportKind.XIAOMIHUB, devs, state=state)
    h.probe_open.add(("127.0.0.1", 1883))
    return devs
