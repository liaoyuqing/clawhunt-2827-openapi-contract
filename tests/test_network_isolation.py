"""The network guard must actually block outbound connections.

This module asserts the guard installed by `tests/conftest.py` raises
`RuntimeError` for a real outbound target, and that the in-process ASGI
transport still works (it never uses a socket).
"""
from __future__ import annotations

import http.client
import socket

import pytest

from tests.conftest import BLOCKED_MESSAGE


def test_create_connection_is_blocked():
    with pytest.raises(RuntimeError) as excinfo:
        socket.create_connection(('example.com', 80), timeout=1)
    assert BLOCKED_MESSAGE in str(excinfo.value)


def test_socket_connect_is_blocked():
    sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    try:
        with pytest.raises(RuntimeError) as excinfo:
            sock.connect(('example.com', 80))
        assert BLOCKED_MESSAGE in str(excinfo.value)
    finally:
        sock.close()


def test_socket_connect_ex_is_blocked():
    sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    try:
        with pytest.raises(RuntimeError) as excinfo:
            sock.connect_ex(('example.com', 80))
        assert BLOCKED_MESSAGE in str(excinfo.value)
    finally:
        sock.close()


def test_http_connection_is_blocked():
    connection = http.client.HTTPConnection('example.com', 80, timeout=1)
    try:
        with pytest.raises(RuntimeError) as excinfo:
            connection.connect()
        assert BLOCKED_MESSAGE in str(excinfo.value)
    finally:
        connection.close()


def test_in_process_transport_still_works():
    """The ASGI transport never uses a socket, so it must keep working."""
    from fastapi.testclient import TestClient

    from app.main import app

    client = TestClient(app)
    response = client.get('/crm/users')
    assert response.status_code == 200
