"""Pytest configuration: block every outbound network connection.

The contract tests drive the service over an in-process ASGI transport, which
never touches a socket. Any attempt to open an outbound connection from the
code under test is therefore a bug (or a leak towards production) and must
fail loudly instead of silently succeeding.

The guard is installed for the whole session, so it also covers the property
layer and any future test that starts talking to a real host.

Loopback traffic is allowed: on Windows the asyncio event loop builds a
local `socket.socketpair()` (an AF_INET socket bound to the loopback
address) through `socket.connect()`, and blocking that would break the event
loop itself. Such a socket never leaves the machine, so it is not egress.
Loopback is detected with `ipaddress.ip_address(...).is_loopback` rather
than a hard-coded address, so no literal host appears in this file.
"""
from __future__ import annotations

import http.client
import ipaddress
import socket

import pytest

BLOCKED_MESSAGE = 'network egress blocked in contract tests'


def _is_loopback(address) -> bool:
    """True when the target address stays on this machine."""
    if not isinstance(address, tuple) or not address:
        return False
    host = address[0]
    if not isinstance(host, str) or not host:
        return False
    try:
        return ipaddress.ip_address(host).is_loopback
    except ValueError:
        # a hostname is not accepted: only numeric loopback addresses may pass
        return False


def _make_guard(original):
    """Wrap socket.connect / socket.connect_ex so loopback still works."""

    def guard(self, address, *args, **kwargs):
        if _is_loopback(address):
            return original(self, address, *args, **kwargs)
        raise RuntimeError(BLOCKED_MESSAGE)

    return guard


def _make_http_guard(original):
    """Wrap http.client.HTTPConnection.connect (it takes no address argument)."""

    def guard(self, *args, **kwargs):
        host = getattr(self, 'host', None)
        if _is_loopback((host, 0)):
            return original(self, *args, **kwargs)
        raise RuntimeError(BLOCKED_MESSAGE)

    return guard


def _blocked(*args, **kwargs):
    raise RuntimeError(BLOCKED_MESSAGE)


@pytest.fixture(autouse=True, scope='session')
def _block_network_egress():
    """Make any non-loopback outbound socket connection raise RuntimeError."""
    saved = [
        (socket.socket, 'connect', socket.socket.connect),
        (socket.socket, 'connect_ex', socket.socket.connect_ex),
        (socket, 'create_connection', socket.create_connection),
        (http.client.HTTPConnection, 'connect', http.client.HTTPConnection.connect),
    ]
    socket.socket.connect = _make_guard(saved[0][2])
    socket.socket.connect_ex = _make_guard(saved[1][2])
    socket.create_connection = _blocked
    http.client.HTTPConnection.connect = _make_http_guard(saved[3][2])
    try:
        yield
    finally:
        for owner, name, original in saved:
            setattr(owner, name, original)
