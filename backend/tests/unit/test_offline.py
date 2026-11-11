from __future__ import annotations

import socket

import pytest

from backend.app.core.errors import OfflineViolation
from backend.app.core.offline import install_offline_guard, uninstall_offline_guard


@pytest.fixture
def offline_guard() -> None:
    install_offline_guard()
    try:
        yield
    finally:
        uninstall_offline_guard()


def test_blocks_non_loopback_connect(offline_guard: None) -> None:
    sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    try:
        with pytest.raises(OfflineViolation):
            sock.connect(("203.0.113.1", 80))
    finally:
        sock.close()


def test_allows_loopback_connect(offline_guard: None) -> None:
    server = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    server.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
    server.bind(("127.0.0.1", 0))
    server.listen(1)
    port = server.getsockname()[1]
    client = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    try:
        client.connect(("127.0.0.1", port))
    finally:
        client.close()
        server.close()


def test_create_connection_blocked(offline_guard: None) -> None:
    with pytest.raises(OfflineViolation):
        socket.create_connection(("203.0.113.1", 443), timeout=0.1)
