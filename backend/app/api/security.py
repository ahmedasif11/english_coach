from __future__ import annotations

import secrets
from typing import TYPE_CHECKING

from starlette.middleware.base import BaseHTTPMiddleware, RequestResponseEndpoint
from starlette.requests import Request
from starlette.responses import JSONResponse, Response

from backend.app.core.errors import CoachError
from backend.app.core.errors import Conflict as Conflict  # noqa: F401 — re-export

if TYPE_CHECKING:
    from fastapi import FastAPI

_ALLOWED_HOST_NAMES = frozenset({"127.0.0.1", "localhost", "[::1]"})


class Unauthorized(CoachError):
    code = "UNAUTHORIZED"
    http_status = 401


class ForbiddenHost(CoachError):
    code = "FORBIDDEN_HOST"
    http_status = 403


class ForbiddenOrigin(CoachError):
    code = "FORBIDDEN_ORIGIN"
    http_status = 403


class NotImplementedYet(CoachError):
    code = "NOT_IMPLEMENTED"
    http_status = 501
    retryable = False


def _coach_error_response(exc: CoachError) -> JSONResponse:
    return JSONResponse(
        status_code=exc.http_status,
        content={
            "error": {
                "code": exc.code,
                "message": exc.message,
                "retryable": exc.retryable,
            }
        },
    )


def _parse_host_header(host_header: str | None) -> tuple[str | None, int | None]:
    if not host_header:
        return None, None
    host = host_header.strip()
    if host.startswith("[") and "]" in host:
        end = host.index("]")
        name = host[: end + 1]
        rest = host[end + 1 :]
        if rest.startswith(":"):
            try:
                return name, int(rest[1:])
            except ValueError:
                return name, None
        return name, None
    if host.count(":") == 1:
        name, _, port_str = host.partition(":")
        try:
            return name, int(port_str)
        except ValueError:
            return name, None
    return host, None


def _host_allowed(
    host_name: str | None,
    port: int | None,
    settings_host: str,
    settings_port: int,
) -> bool:
    if host_name is None:
        return False
    allowed_names = _ALLOWED_HOST_NAMES | {settings_host}
    if host_name not in allowed_names:
        return False
    return port is None or port == settings_port


def _origin_allowed(origin: str, settings_port: int) -> bool:
    labels = ("127.0.0.1", "localhost")
    return any(origin == f"http://{label}:{settings_port}" for label in labels)


def check_host_header(
    host_header: str | None,
    settings_host: str,
    settings_port: int,
) -> ForbiddenHost | None:
    host_name, port = _parse_host_header(host_header)
    if not _host_allowed(host_name, port, settings_host, settings_port):
        return ForbiddenHost("host not allowed")
    return None


def check_origin_header(origin: str | None, settings_port: int) -> ForbiddenOrigin | None:
    if origin is not None and not _origin_allowed(origin, settings_port):
        return ForbiddenOrigin("origin not allowed")
    return None


def check_api_token_header(token_header: str, expected: str) -> Unauthorized | None:
    if not expected or not secrets.compare_digest(token_header, expected):
        return Unauthorized("missing or invalid token")
    return None


_WS_PROTO_V1 = "coach.v1"
_WS_TOKEN_PREFIX = "coach.token."


def negotiate_ws_subprotocol(
    offered: list[str] | None,
    expected_token: str,
) -> str | None:
    """Return ``coach.v1`` when ``coach.v1`` and one valid token subprotocol are offered."""
    if not offered:
        return None
    has_v1 = False
    tokens: list[str] = []
    for proto in offered:
        if proto == _WS_PROTO_V1:
            has_v1 = True
        elif proto.startswith(_WS_TOKEN_PREFIX):
            tokens.append(proto[len(_WS_TOKEN_PREFIX) :])
    if not has_v1 or len(tokens) != 1:
        return None
    token = tokens[0]
    if not expected_token or not secrets.compare_digest(token, expected_token):
        return None
    return _WS_PROTO_V1


class ApiSecurityMiddleware(BaseHTTPMiddleware):
    def __init__(self, app: FastAPI) -> None:
        super().__init__(app)

    async def dispatch(self, request: Request, call_next: RequestResponseEndpoint) -> Response:
        path = request.url.path
        if not path.startswith("/api"):
            return await call_next(request)

        settings = request.app.state.settings
        host_err = check_host_header(request.headers.get("host"), settings.host, settings.port)
        if host_err is not None:
            return _coach_error_response(host_err)

        origin_err = check_origin_header(request.headers.get("origin"), settings.port)
        if origin_err is not None:
            return _coach_error_response(origin_err)

        if request.method == "GET" and path == "/api/health":
            return await call_next(request)

        expected = getattr(request.app.state, "api_token", "")
        token_err = check_api_token_header(request.headers.get("x-coach-token", ""), expected)
        if token_err is not None:
            return _coach_error_response(token_err)

        return await call_next(request)
