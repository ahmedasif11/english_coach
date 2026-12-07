from __future__ import annotations

import asyncio
import logging

from fastapi import APIRouter, Request, Response

from backend.api.security import TooManyRequests, Unauthorized
from backend.auth.context import request_user_id
from backend.auth.refresh_store import (
    load_valid_refresh,
    revoke_refresh,
    rotate_refresh,
    store_refresh,
)
from backend.auth.schemas import (
    GoogleSignInRequest,
    LogoutRequest,
    RefreshRequest,
    TokenResponse,
    WsTicketResponse,
)
from backend.auth.users import find_or_create_google_user
from backend.core.errors import NotFound

_LOG = logging.getLogger(__name__)

router = APIRouter(prefix="/api/auth", tags=["auth"])


def _unauthorized() -> Unauthorized:
    return Unauthorized("invalid credentials")


@router.post("/google", response_model=TokenResponse)
async def google_sign_in(request: Request, body: GoogleSignInRequest) -> TokenResponse:
    if request.app.state.settings.profile != "hosted":
        raise NotFound("not found")

    verifier = request.app.state.google_id_token_verifier
    claims = verifier.verify(body.id_token)
    if claims is None:
        raise _unauthorized()

    session_factory = request.app.state.db
    clock = request.app.state.clock
    user_id = await asyncio.to_thread(
        find_or_create_google_user,
        session_factory,
        clock,
        claims,
    )

    tokens = request.app.state.token_service
    access, expires_in = tokens.issue_access(user_id)
    raw_refresh = tokens.new_refresh_raw()
    await asyncio.to_thread(
        store_refresh,
        session_factory,
        tokens,
        user_id=user_id,
        raw_refresh=raw_refresh,
    )
    _LOG.info("POST /api/auth/google status=200 user_id=%s", user_id)
    return TokenResponse(
        access_token=access,
        refresh_token=raw_refresh,
        expires_in=expires_in,
    )


@router.post("/refresh", response_model=TokenResponse)
async def refresh_tokens(request: Request, body: RefreshRequest) -> TokenResponse:
    if request.app.state.settings.profile != "hosted":
        raise NotFound("not found")

    session_factory = request.app.state.db
    clock = request.app.state.clock
    loaded = await asyncio.to_thread(load_valid_refresh, session_factory, body.refresh_token, clock)
    if loaded is None:
        raise _unauthorized()
    old_row_id, user_id = loaded

    limiter = request.app.state.rate_limiter
    if not limiter.allow_user(user_id):
        raise TooManyRequests("rate limit exceeded")

    tokens = request.app.state.token_service
    access, expires_in = tokens.issue_access(user_id)
    new_raw = tokens.new_refresh_raw()
    ok = await asyncio.to_thread(
        rotate_refresh,
        session_factory,
        tokens,
        old_row_id=old_row_id,
        new_raw=new_raw,
        clock=clock,
    )
    if not ok:
        raise _unauthorized()
    _LOG.info("POST /api/auth/refresh status=200 user_id=%s", user_id)
    return TokenResponse(
        access_token=access,
        refresh_token=new_raw,
        expires_in=expires_in,
    )


@router.post("/logout", status_code=204, response_class=Response)
async def logout(request: Request, body: LogoutRequest) -> Response:
    if request.app.state.settings.profile != "hosted":
        raise NotFound("not found")
    session_factory = request.app.state.db
    clock = request.app.state.clock
    await asyncio.to_thread(revoke_refresh, session_factory, body.refresh_token, clock)
    _LOG.info("POST /api/auth/logout status=204")
    return Response(status_code=204)


@router.post("/ws-ticket", response_model=WsTicketResponse)
async def ws_ticket(request: Request) -> WsTicketResponse:
    if request.app.state.settings.profile != "hosted":
        raise NotFound("not found")
    user_id = request_user_id(request)
    limiter = request.app.state.rate_limiter
    if not limiter.allow_user(user_id):
        raise TooManyRequests("rate limit exceeded")
    tokens = request.app.state.token_service
    ticket, expires_in = tokens.issue_ws_ticket(user_id)
    return WsTicketResponse(ticket=ticket, expires_in=expires_in)