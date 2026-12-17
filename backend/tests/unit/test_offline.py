from __future__ import annotations

import socket

import pytest

from backend.core.errors import ConfigError, OfflineViolation
from backend.core.offline import (
    destination_allowed,
    install_offline_guard,
    resolve_egress_extra_hosts,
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


def test_resolve_local_offline_loopback_only() -> None:
    extras = resolve_egress_extra_hosts(
        profile="local-offline",
        endpoints=("http://127.0.0.1:11434", None),
        environ={},
    )
    assert extras == ()


def test_resolve_local_offline_openai_raises() -> None:
    with pytest.raises(ConfigError, match="local-offline"):
        resolve_egress_extra_hosts(
            profile="local-offline",
            endpoints=("http://127.0.0.1:11434",),
            environ={"ENGLISH_COACH_LLM_PROVIDER": "openai"},
        )


def test_resolve_local_offline_google_client_id_adds_googleapis() -> None:
    extras = resolve_egress_extra_hosts(
        profile="local-offline",
        endpoints=("http://127.0.0.1:11434",),
        environ={},
        google_client_id="my-client.apps.googleusercontent.com",
    )
    assert extras == ("www.googleapis.com",)


def test_resolve_local_offline_without_google_client_id_empty() -> None:
    extras = resolve_egress_extra_hosts(
        profile="local-offline",
        endpoints=("http://127.0.0.1:11434", None),
        environ={},
        google_client_id=None,
    )
    assert extras == ()


def test_resolve_local_offline_remote_endpoint_raises() -> None:
    with pytest.raises(ConfigError, match="local-offline"):
        resolve_egress_extra_hosts(
            profile="local-offline",
            endpoints=("https://api.example.com/v1",),
            environ={},
        )


def test_resolve_hosted_allows_configured_remote_host() -> None:
    extras = resolve_egress_extra_hosts(
        profile="hosted",
        endpoints=("https://api.example.com/v1", "http://127.0.0.1:11434"),
        environ={},
    )
    assert extras == ("api.example.com",)


def test_resolve_hosted_google_client_id_adds_googleapis() -> None:
    extras = resolve_egress_extra_hosts(
        profile="hosted",
        endpoints=("https://api.example.com/v1", "http://127.0.0.1:11434"),
        environ={},
        google_client_id="gid.apps.googleusercontent.com",
    )
    assert extras == ("api.example.com", "www.googleapis.com")


def test_hosted_guard_blocks_test_net_with_allow_list() -> None:
    install_offline_guard(
        extra_hosts=resolve_egress_extra_hosts(
            profile="hosted",
            endpoints=("https://api.example.com/v1",),
            environ={},
        )
    )
    try:
        assert destination_allowed(("api.example.com", 443))
        assert not destination_allowed(("203.0.113.1", 80))
        sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        try:
            with pytest.raises(OfflineViolation):
                sock.connect(("203.0.113.1", 80))
        finally:
            sock.close()
    finally:
        uninstall_offline_guard()
