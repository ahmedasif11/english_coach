from __future__ import annotations

import secrets
from typing import TYPE_CHECKING

from starlette.middleware.base import BaseHTTPMiddleware, RequestResponseEndpoint
from starlette.requests import Request
from starlette.responses import JSONResponse, Response

from backend.core.config import DeploymentProfile
from backend.core.errors import CoachError, NotFound
from backend.core.errors import Conflict as Conflict  # noqa: F401 — re-export

if TYPE_CHECKING:
    from fastapi import FastAPI

_LOCAL_HOST_NAMES = frozenset({"127.0.0.1", "localhost", "[::1]"})

_AUTH_PUBLIC_PATHS = frozenset(
    {
        "/api/auth/google",
        "/api/auth/register",
        "/api/auth/login",
        "/api/auth/refresh",
        "/api/auth/logout",
    }
)

_AUTH_LOCAL_PASSWORD_PATHS = frozenset(
    {
        "/api/auth/google",
        "/api/auth/register",
        "/api/auth/login",
        "/api/auth/refresh",
        "/api/auth/logout",
    }
)

_AUTH_LOCAL_BEARER_PATHS = frozenset(
    {
        "/api/auth/ws-ticket",
        "/api/auth/password",
    }
)

_SIGN_IN_RATE_LIMIT_PATHS = frozenset(
    {
        "/api/auth/google",
        "/api/auth/register",
        "/api/auth/login",
    }
)


def api_path_without_version(path: str) -> str:
    """Map /api/v1/... to /api/... for auth and open-route classification."""
    if path == "/api/v1":
        return "/api"
    if path.startswith("/api/v1/"):
        return "/api/" + path[len("/api/v1/") :]
    return path


def is_signed_audio_file_route(path: str) -> bool:
    """True for GET /api(/v1)/audio/{turn_id}/file (signed hosted playback)."""
    logical = api_path_without_version(path)
    if not logical.startswith("/api/audio/"):
        return False
    suffix = logical[len("/api/audio/") :]
    parts = suffix.split("/")
    return len(parts) == 2 and parts[0].isdigit() and parts[1] == "file"


class Unauthorized(CoachError):
    code = "UNAUTHORIZED"
    http_status = 401


class ForbiddenHost(CoachError):
    code = "FORBIDDEN_HOST"
    http_status = 403


class ForbiddenOrigin(CoachError):
    code = "FORBIDDEN_ORIGIN"
    http_status = 403


class TooManyRequests(CoachError):
    code = "RATE_LIMITED"
    http_status = 429


class NotImplementedYet(CoachError):
    code = "NOT_IMPLEMENTED"
    http_status = 501
    retryable = False


def _coach_error_response(exc: CoachError) -> JSONResponse:
    content: dict[str, object] = {
        "error": {
            "code": exc.code,
            "message": exc.message,
            "retryable": exc.retryable,
        }
    }
    if exc.api_extras:
        content.update(exc.api_extras)
    return JSONResponse(status_code=exc.http_status, content=content)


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


def _local_host_allowed(
    host_name: str | None,
    port: int | None,
    settings_host: str,
    settings_port: int,
) -> bool:
    if host_name is None:
        return False
    allowed_names = _LOCAL_HOST_NAMES | {settings_host}
    if host_name not in allowed_names:
        return False
    return port is None or port == settings_port


def _hosted_host_allowed(
    host_name: str | None,
    port: int | None,
    settings_host: str,
    settings_port: int,
    extra_hosts: tuple[str, ...],
) -> bool:
    if host_name is None:
        return False
    allowed_names = {settings_host, *extra_hosts}
    if host_name not in allowed_names:
        return False
    return port is None or port == settings_port


_LOCAL_FLUTTER_WEB_PORT = 8080


def _local_origin_allowed(origin: str, settings_port: int) -> bool:
    labels = ("127.0.0.1", "localhost")
    ports = (settings_port, _LOCAL_FLUTTER_WEB_PORT)
    return any(origin == f"http://{label}:{port}" for label in labels for port in ports)


def check_host_header(
    host_header: str | None,
    settings_host: str,
    settings_port: int,
    *,
    profile: DeploymentProfile = "local-offline",
    extra_hosts: tuple[str, ...] = (),
) -> ForbiddenHost | None:
    host_name, port = _parse_host_header(host_header)
    if profile == "hosted":
        allowed = _hosted_host_allowed(host_name, port, settings_host, settings_port, extra_hosts)
    else:
        allowed = _local_host_allowed(host_name, port, settings_host, settings_port)
    if not allowed:
        return ForbiddenHost("host not allowed")
    return None


def check_origin_header(
    origin: str | None,
    settings_port: int,
    *,
    profile: DeploymentProfile = "local-offline",
    cors_origins: tuple[str, ...] = (),
) -> ForbiddenOrigin | None:
    if origin is None:
        return None
    if profile == "hosted":
        if origin not in cors_origins:
            return ForbiddenOrigin("origin not allowed")
        return None
    if not _local_origin_allowed(origin, settings_port):
        return ForbiddenOrigin("origin not allowed")
    return None


def check_api_token_header(token_header: str, expected: str) -> Unauthorized | None:
    if not expected or not secrets.compare_digest(token_header, expected):
        return Unauthorized("missing or invalid token")
    return None


def _bearer_token(authorization: str | None) -> str | None:
    if not authorization:
        return None
    scheme, _, rest = authorization.partition(" ")
    if scheme.lower() != "bearer" or not rest:
        return None
    return rest.strip()


_WS_PROTO_V1 = "coach.v1"
_WS_TOKEN_PREFIX = "coach.token."


def negotiate_ws_subprotocol(
    offered: list[str] | None,
    expected_token: str,
) -> str | None:
    """Return ``coach.v1`` when ``coach.v1`` and one valid launch token subprotocol are offered."""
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


def negotiate_ws_subprotocol_ticket(
    offered: list[str] | None,
    verify_ticket: object,
) -> tuple[str | None, int | None]:
    """Hosted WebSocket: validate a WS ticket subprotocol; return subprotocol and user id."""
    if not offered:
        return None, None
    has_v1 = False
    tickets: list[str] = []
    for proto in offered:
        if proto == _WS_PROTO_V1:
            has_v1 = True
        elif proto.startswith(_WS_TOKEN_PREFIX):
            tickets.append(proto[len(_WS_TOKEN_PREFIX) :])
    if not has_v1 or len(tickets) != 1:
        return None, None
    ticket = tickets[0]
    user_id = verify_ticket(ticket)  # type: ignore[operator]
    if user_id is None:
        return None, None
    return _WS_PROTO_V1, int(user_id)


def _cors_headers(origin: str) -> dict[str, str]:
    return {
        "Access-Control-Allow-Origin": origin,
        "Access-Control-Allow-Methods": "GET, POST, PUT, PATCH, DELETE, OPTIONS",
        "Access-Control-Allow-Headers": (
            "Authorization, Content-Type, X-Coach-Token, Idempotency-Key"
        ),
        "Vary": "Origin",
    }


def _client_ip(request: Request) -> str:
    forwarded = request.headers.get("x-forwarded-for")
    if forwarded:
        return forwarded.split(",", 1)[0].strip()
    if request.client is not None:
        return request.client.host
    return "unknown"


class ApiSecurityMiddleware(BaseHTTPMiddleware):
    def __init__(self, app: FastAPI) -> None:
        super().__init__(app)

    async def dispatch(self, request: Request, call_next: RequestResponseEndpoint) -> Response:
        path = request.url.path
        if not path.startswith("/api"):
            return await call_next(request)

        logical_path = api_path_without_version(path)
        settings = request.app.state.settings
        profile = settings.profile
        host_err = check_host_header(
            request.headers.get("host"),
            settings.host,
            settings.port,
            profile=profile,
            extra_hosts=settings.allowed_hosts,
        )
        if host_err is not None:
            return _coach_error_response(host_err)

        origin = request.headers.get("origin")
        origin_err = check_origin_header(
            origin,
            settings.port,
            profile=profile,
            cors_origins=settings.cors_origins,
        )
        if origin_err is not None:
            return _coach_error_response(origin_err)

        if profile == "hosted" and request.method == "OPTIONS":
            if origin is not None and origin in settings.cors_origins:
                return Response(status_code=204, headers=_cors_headers(origin))
            return Response(status_code=204)

        if profile == "local-offline" and request.method == "OPTIONS":
            if origin is not None and _local_origin_allowed(origin, settings.port):
                return Response(status_code=204, headers=_cors_headers(origin))
            return Response(status_code=204)

        if profile == "local-offline":
            if logical_path.startswith("/api/me/"):
                return _coach_error_response(NotFound("not found"))
            if logical_path == "/api/me" and request.method == "DELETE":
                return _coach_error_response(NotFound("not found"))
            if logical_path.startswith("/api/auth/") and logical_path not in (
                _AUTH_LOCAL_PASSWORD_PATHS | _AUTH_LOCAL_BEARER_PATHS
            ):
                return _coach_error_response(NotFound("not found"))

        if request.method == "GET" and logical_path in (
            "/api/health",
            "/api/health/ready",
            "/api/meta",
        ):
            response = await call_next(request)
        elif profile == "hosted":
            response = await self._dispatch_hosted(request, call_next, logical_path, origin)
        elif logical_path in _AUTH_LOCAL_PASSWORD_PATHS:
            response = await self._dispatch_local_password_auth(
                request, call_next, logical_path
            )
        elif logical_path in _AUTH_LOCAL_BEARER_PATHS:
            response = await self._dispatch_local_bearer_required(request, call_next)
        else:
            response = await self._dispatch_local_offline(request, call_next)

        cors_origin: str | None = None
        if origin is not None:
            hosted_cors = profile == "hosted" and origin in settings.cors_origins
            local_cors = profile == "local-offline" and _local_origin_allowed(
                origin, settings.port
            )
            if hosted_cors or local_cors:
                cors_origin = origin
        if cors_origin is not None:
            for key, value in _cors_headers(cors_origin).items():
                response.headers.setdefault(key, value)
        return response

    async def _dispatch_local_password_auth(
        self,
        request: Request,
        call_next: RequestResponseEndpoint,
        path: str,
    ) -> Response:
        if path in _SIGN_IN_RATE_LIMIT_PATHS:
            limiter = request.app.state.rate_limiter
            if not limiter.allow_sign_in(_client_ip(request)):
                return _coach_error_response(TooManyRequests("rate limit exceeded"))
        return await call_next(request)

    async def _dispatch_local_bearer_required(
        self,
        request: Request,
        call_next: RequestResponseEndpoint,
    ) -> Response:
        bearer = _bearer_token(request.headers.get("authorization"))
        if not bearer:
            return _coach_error_response(Unauthorized("missing or invalid token"))
        token_service = request.app.state.token_service
        user_id = token_service.verify_access(bearer)
        if user_id is None:
            return _coach_error_response(Unauthorized("missing or invalid token"))
        limiter = request.app.state.rate_limiter
        if not limiter.allow_user(user_id):
            return _coach_error_response(TooManyRequests("rate limit exceeded"))
        request.state.user_id = user_id
        return await call_next(request)

    async def _dispatch_local_offline(
        self,
        request: Request,
        call_next: RequestResponseEndpoint,
    ) -> Response:
        bearer = _bearer_token(request.headers.get("authorization"))
        if bearer:
            token_service = request.app.state.token_service
            user_id = token_service.verify_access(bearer)
            if user_id is not None:
                limiter = request.app.state.rate_limiter
                if not limiter.allow_user(user_id):
                    return _coach_error_response(TooManyRequests("rate limit exceeded"))
                request.state.user_id = user_id
                return await call_next(request)

        expected = getattr(request.app.state, "api_token", "")
        token_err = check_api_token_header(request.headers.get("x-coach-token", ""), expected)
        if token_err is not None:
            return _coach_error_response(token_err)
        return await call_next(request)

    async def _dispatch_hosted(
        self,
        request: Request,
        call_next: RequestResponseEndpoint,
        path: str,
        origin: str | None,
    ) -> Response:
        if path in _AUTH_PUBLIC_PATHS:
            if path in _SIGN_IN_RATE_LIMIT_PATHS:
                limiter = request.app.state.rate_limiter
                if not limiter.allow_sign_in(_client_ip(request)):
                    return _coach_error_response(TooManyRequests("rate limit exceeded"))
            return await call_next(request)

        if request.method == "GET" and is_signed_audio_file_route(path):
            return await call_next(request)

        bearer = _bearer_token(request.headers.get("authorization"))
        if not bearer:
            return _coach_error_response(Unauthorized("missing or invalid token"))

        token_service = request.app.state.token_service
        user_id = token_service.verify_access(bearer)
        if user_id is None:
            return _coach_error_response(Unauthorized("missing or invalid token"))

        limiter = request.app.state.rate_limiter
        if not limiter.allow_user(user_id):
            return _coach_error_response(TooManyRequests("rate limit exceeded"))

        request.state.user_id = user_id
        return await call_next(request)