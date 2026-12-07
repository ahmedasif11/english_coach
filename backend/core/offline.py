from __future__ import annotations

import ipaddress
import socket
from collections.abc import Callable
from typing import Any

from backend.core.errors import OfflineViolation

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
