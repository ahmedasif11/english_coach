from __future__ import annotations

import html
import logging
import mimetypes
from pathlib import Path

from fastapi import APIRouter, HTTPException, Request
from fastapi.responses import FileResponse, HTMLResponse, JSONResponse, Response
from fastapi.routing import APIRoute
from starlette.routing import Match
from starlette.types import Scope

from backend.api.security import ForbiddenHost, check_host_header
from backend.core.config import Settings

_LOG = logging.getLogger(__name__)


class StaticUIAPIRoute(APIRoute):
    """Skip /api and /ws paths so later FastAPI routes and default 404s still apply."""

    def matches(self, scope: Scope) -> tuple[Match, Scope]:
        match, child_scope = super().matches(scope)
        if match == Match.NONE:
            return match, child_scope
        rel = scope.get("path", "").lstrip("/")
        if _is_api_or_ws_path(rel):
            return Match.NONE, scope
        return match, child_scope


router = APIRouter(tags=["static-ui"], route_class=StaticUIAPIRoute)

_TOKEN_PLACEHOLDER = "__COACH_TOKEN__"
_UI_NOT_BUILT_HTML = (
    "UI not built: run `cd frontend && pnpm install &&"
    " pnpm build`"
)
_MISSING_BUILD_STATUS = 503

# Starlette's default guess for .js is often text/plain; export bundles are JS.
mimetypes.add_type("text/javascript", ".js")
mimetypes.add_type("text/css", ".css")
mimetypes.add_type("image/svg+xml", ".svg")
mimetypes.add_type("font/woff2", ".woff2")
mimetypes.add_type("application/json", ".json")


def _error_response(exc: ForbiddenHost) -> JSONResponse:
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


def _is_api_or_ws_path(path: str) -> bool:
    return (
        path == "api"
        or path.startswith("api/")
        or path == "ws"
        or path.startswith("ws/")
    )


def _safe_under_root(root: Path, candidate: Path) -> bool:
    try:
        candidate.resolve().relative_to(root.resolve())
    except ValueError:
        return False
    return True


def _resolve_static_file(frontend_dir: Path, url_path: str) -> tuple[Path | None, int]:
    if "\x00" in url_path:
        return None, 404

    root = frontend_dir.resolve()
    if not root.is_dir():
        return None, _MISSING_BUILD_STATUS

    rel = url_path.strip("/")
    rel_path = Path(rel)
    if rel_path.is_absolute() or ".." in rel_path.parts:
        return None, 404

    if rel == "":
        candidates: list[Path] = [root / "index.html"]
    elif rel.endswith("/"):
        candidates = [root / rel / "index.html"]
    else:
        direct = root / rel
        candidates = [
            direct,
            root / rel / "index.html",
            root / f"{rel}.html",
        ]

    for candidate in candidates:
        if candidate.is_file() and _safe_under_root(root, candidate):
            return candidate, 200

    not_found_page = root / "404.html"
    if not_found_page.is_file() and _safe_under_root(root, not_found_page):
        return not_found_page, 404

    return None, 404


def _html_security_headers(response: Response) -> None:
    response.headers["X-Content-Type-Options"] = "nosniff"
    response.headers["Referrer-Policy"] = "no-referrer"
    response.headers["X-Frame-Options"] = "DENY"


def _cache_control_for(url_path: str) -> str:
    normalized = f"/{url_path.strip('/')}"
    if normalized.startswith("/_next/static/"):
        return "public, max-age=31536000, immutable"
    return "no-cache"


async def _serve_static(request: Request, url_path: str) -> Response:
    settings: Settings = request.app.state.settings
    if settings.profile == "hosted":
        raise HTTPException(status_code=404, detail="Not Found")
    host_err = check_host_header(
        request.headers.get("host"),
        settings.host,
        settings.port,
    )
    if host_err is not None:
        return _error_response(host_err)

    frontend_dir: Path = settings.frontend_dir
    index_path = frontend_dir / "index.html"
    if not index_path.is_file():
        resp = HTMLResponse(_UI_NOT_BUILT_HTML, status_code=_MISSING_BUILD_STATUS)
        _html_security_headers(resp)
        resp.headers["Cache-Control"] = "no-store"
        return resp

    resolved, status = _resolve_static_file(frontend_dir, url_path)
    if resolved is None:
        if status == _MISSING_BUILD_STATUS:
            resp = HTMLResponse(_UI_NOT_BUILT_HTML, status_code=_MISSING_BUILD_STATUS)
            _html_security_headers(resp)
            resp.headers["Cache-Control"] = "no-store"
            return resp
        raise HTTPException(status_code=404, detail="Not Found")

    suffix = resolved.suffix.lower()
    if suffix == ".html":
        try:
            text = resolved.read_text(encoding="utf-8")
        except OSError:
            _LOG.warning("failed to read static html path=%s", resolved.name)
            raise HTTPException(status_code=404, detail="Not Found") from None
        token = getattr(request.app.state, "api_token", "")
        body = text.replace(_TOKEN_PLACEHOLDER, html.escape(token, quote=True))
        resp = HTMLResponse(body, status_code=status)
        _html_security_headers(resp)
        resp.headers["Cache-Control"] = "no-store"
        return resp

    media_type, _ = mimetypes.guess_type(str(resolved), strict=False)
    if media_type is None:
        media_type = "application/octet-stream"

    response = FileResponse(
        resolved,
        status_code=status,
        media_type=media_type,
    )
    response.headers["Cache-Control"] = _cache_control_for(url_path)
    return response


@router.get("/")
async def static_root(request: Request) -> Response:
    return await _serve_static(request, "")


@router.get("/{path:path}")
async def static_catch_all(request: Request, path: str) -> Response:
    return await _serve_static(request, path)
