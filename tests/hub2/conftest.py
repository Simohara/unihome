"""hub2 lane: loopback-only sockets and the HA harness fixtures."""
from __future__ import annotations

import pytest

from ..ha.conftest import harness, hass, spec_loader, ws  # noqa: F401  (HA harness fixtures)
from ..te2e.conftest import _check


@pytest.fixture(autouse=True)
def _loopback_only(monkeypatch):
    import socket

    real_connect = socket.socket.connect
    real_connect_ex = socket.socket.connect_ex
    real_sendto = socket.socket.sendto

    def connect(self, addr):
        _check(addr)
        return real_connect(self, addr)

    def connect_ex(self, addr):
        _check(addr)
        return real_connect_ex(self, addr)

    def sendto(self, data, *args):
        _check(args[-1])
        return real_sendto(self, data, *args)

    monkeypatch.setattr(socket.socket, "connect", connect)
    monkeypatch.setattr(socket.socket, "connect_ex", connect_ex)
    monkeypatch.setattr(socket.socket, "sendto", sendto)
