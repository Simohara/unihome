"""Direct tests for tests/helpers.py (the shared test helpers)."""
from __future__ import annotations

import asyncio
import datetime as dt
import os
import socket

import pytest

from tests import helpers as H


async def test_wait_until_returns_when_true_and_fails_after_timeout():
    box = {"n": 0}

    def pred():
        box["n"] += 1
        return box["n"] >= 3

    await H.wait_until(pred, 1.0, step=0)
    assert box["n"] == 3
    with pytest.raises(AssertionError, match="nope"):
        await H.wait_until(lambda: False, 0.02, step=0.005, msg="nope")
    with pytest.raises(AssertionError, match="condition not reached"):
        await H.wait_until(lambda: False, 0.0)
    t = {"v": 0.0}

    def clock():
        t["v"] += 1.0
        return t["v"]

    with pytest.raises(AssertionError):
        await H.wait_until(lambda: False, 3.0, step=0, clock=clock)
    assert t["v"] == 4.0                                  # start + 3 ticks: the custom clock decides


async def test_poll_until_returns_bool():
    assert await H.poll_until(lambda: 1, 0.1) is True
    assert await H.poll_until(lambda: 0, 0.02, step=0.005) is False
    flips = iter([False, False, True])
    assert await H.poll_until(lambda: next(flips), 1.0, step=0) is True


def test_check_loopback():
    H.check_loopback(("127.0.0.1", 1))
    H.check_loopback(("::1", 1, 0, 0))
    H.check_loopback("/tmp/sock")
    H.check_loopback(())
    with pytest.raises(AssertionError, match="names"):
        H.check_loopback(("example.com", 80))
    with pytest.raises(AssertionError, match="non-loopback"):
        H.check_loopback(("192.0.2.1", 80))


def test_guard_loopback_patches_and_monkeypatch_restores():
    mp = pytest.MonkeyPatch()
    real = socket.socket.connect, socket.socket.connect_ex, socket.socket.sendto
    H.guard_loopback(mp)
    assert socket.socket.sendto is real[2]
    s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    try:
        with pytest.raises(AssertionError):
            s.connect(("192.0.2.1", 9))
        with pytest.raises(AssertionError):
            s.connect_ex(("192.0.2.1", 9))
        H.guard_loopback(mp, sendto=True)
        with pytest.raises(AssertionError):
            s.sendto(b"x", ("192.0.2.1", 9))
        s.sendto(b"x", ("127.0.0.1", H.free_port()))
    finally:
        s.close()
        mp.undo()
    assert (socket.socket.connect, socket.socket.connect_ex, socket.socket.sendto) == real


def test_short_tempdir_and_free_port():
    gen = H.short_tempdir("uhx")
    d = next(gen)
    assert os.path.isdir(d) and os.path.basename(d).startswith("uhx")
    with pytest.raises(StopIteration):
        next(gen)
    assert not os.path.exists(d)
    p = H.free_port()
    assert 0 < p < 65536


async def test_stream_reader():
    r = H.stream_reader(b"abc")
    assert await r.read() == b"abc"
    r2 = H.stream_reader(b"x", eof=False)
    assert await r2.readexactly(1) == b"x" and not r2.at_eof()


def test_leaves_and_shape():
    obj = {"a": {"b": 1, "c": {"d": "x"}}, "e": [1]}
    assert H.leaves(obj) == {".a.b": 1, ".a.c.d": "x", ".e": [1]}
    assert H.leaves(5) == {"": 5}
    assert H.shape(obj) == {"a": {"b": "int", "c": {"d": "str"}}, "e": "list"}


def test_self_signed():
    from cryptography import x509
    from cryptography.x509.oid import NameOID

    cert_pem, key_pem = H.self_signed("mips.1.x.1", valid_for=dt.timedelta(days=10))
    c = x509.load_pem_x509_certificate(cert_pem)
    assert c.subject.get_attributes_for_oid(NameOID.COMMON_NAME)[0].value == "mips.1.x.1"
    assert c.issuer == c.subject and c.serial_number == 1
    left = c.not_valid_after_utc - dt.datetime.now(dt.UTC)
    assert dt.timedelta(days=9, hours=23) < left <= dt.timedelta(days=10)
    before = dt.datetime.now(dt.UTC) - c.not_valid_before_utc
    assert dt.timedelta(minutes=4) < before <= dt.timedelta(minutes=6)
    assert key_pem.startswith(b"-----BEGIN PRIVATE KEY-----")
    with pytest.raises(x509.ExtensionNotFound):
        c.extensions.get_extension_for_class(x509.BasicConstraints)
    ca_pem, _ = H.self_signed("ca", valid_for=dt.timedelta(days=2), valid_before=dt.timedelta(days=1),
                              serial=None, ca=True)
    ca = x509.load_pem_x509_certificate(ca_pem)
    bc = ca.extensions.get_extension_for_class(x509.BasicConstraints)
    assert bc.critical and bc.value.ca and ca.serial_number != 1


async def test_light_plug_harness_matches_the_inline_setup(tmp_path):
    from tests.ha import conftest  # noqa: F401  (HA stubs on sys.path)

    hass, h = H.light_plug_harness(str(tmp_path))
    devs = H.add_numbered_lights_plugs(h, 4)
    assert [(d.did, d.name, d.model) for d in devs] == [
        ("900000", "plug 0", "fake.plug.v1"), ("900001", "lamp 1", "fake.light.v1"),
        ("900002", "plug 2", "fake.plug.v1"), ("900003", "lamp 3", "fake.light.v1")]
    assert devs[1].ip is None
    assert ("127.0.0.1", 1883) in h.probe_open
    entry = await h.setup()
    assert len(h.entities(entry)) > 0
    await hass.config_entries.async_unload(entry.entry_id)
    await asyncio.sleep(0)
