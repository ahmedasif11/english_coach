from __future__ import annotations

import ipaddress
import socket
from collections.abc import Callable, Iterable
from typing import Any
from urllib.parse import urlparse

from backend.core.config import DeploymentProfile
from backend.core.errors import ConfigError, OfflineViolation
from backend.providers.llm_select import llm_egress_hosts, llm_provider_name, openai_base_url

_installed = False
_extra_hosts: frozenset[str] = frozenset()
_orig_connect: Callable[..., Any] | None = None
_orig_connect_ex: Callable[..., Any] | None = None
_orig_create_connection: Callable[..., Any] | None = None


def _host_from_address(address: object) -> str | None:
    if isinstance(address, tuple) and address:
        host = address[0]
        return host if isinstance(host, str) else None
    if isinstance(address, str):
        return address
    return None


def _is_allowed_destination(address: object) -> bool:
    host = _host_from_address(address)
    if host is None:
        return False
    if host in _extra_hosts:
        return True
    if host in ("localhost", "::1"):
        return True
    try:
        return ipaddress.ip_address(host).is_loopback
    except ValueError:
        return False


def destination_allowed(address: object) -> bool:
    """Whether the offline guard would permit a TCP connect to this address."""
    return _is_allowed_destination(address)


def hostname_is_loopback(host: str) -> bool:
    if host in ("localhost", "::1"):
        return True
    try:
        return ipaddress.ip_address(host).is_loopback
    except ValueError:
        return False


_hostname_is_loopback = hostname_is_loopback


def hostname_from_endpoint(endpoint: str | None) -> str | None:
    if endpoint is None or not str(endpoint).strip():
        return None
    return urlparse(str(endpoint)).hostname


_hostname_from_endpoint = hostname_from_endpoint


def endpoint_is_non_loopback(endpoint: str | None) -> bool:
    host = hostname_from_endpoint(endpoint)
    return bool(host and not hostname_is_loopback(host))


def _non_loopback_endpoint_hosts(endpoints: Iterable[str | None]) -> frozenset[str]:
    hosts: set[str] = set()
    for endpoint in endpoints:
        host = _hostname_from_endpoint(endpoint)
        if host and not _hostname_is_loopback(host):
            hosts.add(host)
    return frozenset(hosts)


def resolve_egress_extra_hosts(
    *,
    profile: DeploymentProfile,
    endpoints: Iterable[str | None],
    environ: dict[str, str] | None = None,
    blob_endpoint: str | None = None,
    google_client_id: str | None = None,
) -> tuple[str, ...]:
    """Extra allow-list hostnames for the socket guard (non-loopback only)."""
    remote = set(_non_loopback_endpoint_hosts(endpoints))
    if blob_endpoint:
        blob_host = _hostname_from_endpoint(blob_endpoint)
        if blob_host and not _hostname_is_loopback(blob_host):
            remote.add(blob_host)
    if profile == "local-offline":
        if llm_provider_name(environ) == "openai":
            parsed = urlparse(openai_base_url(environ))
            if parsed.hostname:
                remote.add(parsed.hostname)
        if remote:
            raise ConfigError(
                "profile local-offline does not allow non-loopback network endpoints; "
                f"found: {sorted(remote)!r}"
            )
        if google_client_id:
            return ("www.googleapis.com",)
        return ()
    extras = set(remote)
    for host in llm_egress_hosts(environ):
        if host and not _hostname_is_loopback(host):
            extras.add(host)
    if google_client_id:
        extras.add("www.googleapis.com")
    return tuple(sorted(extras))


def _expand_extra_hosts(hosts: tuple[str, ...]) -> frozenset[str]:
    expanded: set[str] = set(hosts)
    for host in hosts:
        try:
            infos = socket.getaddrinfo(host, None, type=socket.SOCK_STREAM)
        except OSError:
            continue
        for info in infos:
            sockaddr = info[4]
            if sockaddr and isinstance(sockaddr[0], str):
                expanded.add(sockaddr[0])
    return frozenset(expanded)


def _reject_if_not_loopback(address: object) -> None:
    if not _is_allowed_destination(address):
        host = _host_from_address(address)
        raise OfflineViolation(f"outbound network blocked (destination {host!r})")


def _guarded_connect(self: socket.socket, address: object) -> None:
    if self.family == socket.AF_UNIX:
        assert _orig_connect is not None
        _orig_connect(self, address)
        return
    _reject_if_not_loopback(address)
    assert _orig_connect is not None
    _orig_connect(self, address)


def _guarded_connect_ex(self: socket.socket, address: object) -> int:
    if self.family == socket.AF_UNIX:
        assert _orig_connect_ex is not None
        return _orig_connect_ex(self, address)
    _reject_if_not_loopback(address)
    assert _orig_connect_ex is not None
    return _orig_connect_ex(self, address)


def _guarded_create_connection(address: object, *args: object, **kwargs: object) -> socket.socket:
    _reject_if_not_loopback(address)
    assert _orig_create_connection is not None
    return _orig_create_connection(address, *args, **kwargs)  # type: ignore[arg-type]


def offline_guard_active() -> bool:
    return _installed


def install_offline_guard(extra_hosts: tuple[str, ...] = ()) -> None:
    global _installed, _extra_hosts, _orig_connect, _orig_connect_ex, _orig_create_connection
    if _installed:
        return
    _extra_hosts = _expand_extra_hosts(extra_hosts)
    _orig_connect = socket.socket.connect
    _orig_connect_ex = socket.socket.connect_ex
    _orig_create_connection = socket.create_connection
    socket.socket.connect = _guarded_connect  # type: ignore[method-assign]
    socket.socket.connect_ex = _guarded_connect_ex  # type: ignore[method-assign]
    socket.create_connection = _guarded_create_connection  # type: ignore[assignment]
    _installed = True


def uninstall_offline_guard() -> None:
    global _installed, _extra_hosts, _orig_connect, _orig_connect_ex, _orig_create_connection
    if not _installed:
        return
    _extra_hosts = frozenset()
    assert _orig_connect is not None
    assert _orig_connect_ex is not None
    assert _orig_create_connection is not None
    socket.socket.connect = _orig_connect  # type: ignore[method-assign]
    socket.socket.connect_ex = _orig_connect_ex  # type: ignore[method-assign]
    socket.create_connection = _orig_create_connection  # type: ignore[assignment]
    _orig_connect = None
    _orig_connect_ex = None
    _orig_create_connection = None
    _installed = False
