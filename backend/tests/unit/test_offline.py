from __future__ import annotations

import socket

import pytest

from backend.core.errors import OfflineViolation
from backend.core.offline import (
    destination_allowed,
    install_offline_guard,
    uninstall_offline_guard,
)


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


def test_extra_host_allowed_by_destination_check() -> None:
    install_offline_guard(extra_hosts=("api.openai.com",))
    try:
        assert destination_allowed(("api.openai.com", 443))
        assert not destination_allowed(("203.0.113.1", 80))
    finally:
        uninstall_offline_guard()


def test_resolved_extra_host_ip_allowed() -> None:
    install_offline_guard(extra_hosts=("api.openai.com",))
    try:
        resolved = socket.getaddrinfo("api.openai.com", 443, type=socket.SOCK_STREAM)[0][4][0]
        assert destination_allowed((resolved, 443))
        assert destination_allowed(("api.openai.com", 443))
    finally:
        uninstall_offline_guard()
