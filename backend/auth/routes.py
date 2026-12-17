from __future__ import annotations

import asyncio
import logging

from fastapi import APIRouter, Request, Response

from backend.api.security import Unauthorized
from backend.auth.context import request_user_id
from backend.auth.refresh_store import (
    load_valid_refresh,
    revoke_refresh,
    rotate_refresh,
    store_refresh,
)
from backend.auth.schemas import (
    ChangePasswordRequest,
    EmailPasswordRequest,
    GoogleSignInRequest,
    LogoutRequest,
    RefreshRequest,
    TokenResponse,
    WsTicketResponse,
)
from backend.auth.users import (
    WrongPasswordError,
    authenticate_password_user,
    change_user_password,
    find_or_create_google_user,
    register_password_user,
)
from backend.core.errors import Conflict

_LOG = logging.getLogger(__name__)

router = APIRouter(tags=["auth"])


def _unauthorized() -> Unauthorized:
    return Unauthorized("invalid credentials")


async def _issue_token_response(request: Request, user_id: int) -> TokenResponse:
    tokens = request.app.state.token_service
    access, expires_in = tokens.issue_access(user_id)
    raw_refresh = tokens.new_refresh_raw()
    session_factory = request.app.state.db
    await asyncio.to_thread(
        store_refresh,
        session_factory,
        tokens,
        user_id=user_id,
        raw_refresh=raw_refresh,
    )
    return TokenResponse(
        access_token=access,
        refresh_token=raw_refresh,
        expires_in=expires_in,
    )


@router.post("/google", response_model=TokenResponse)
async def google_sign_in(request: Request, body: GoogleSignInRequest) -> TokenResponse:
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

    response = await _issue_token_response(request, user_id)
    _LOG.info("POST /api/auth/google status=200 user_id=%s", user_id)
    return response


@router.post("/register", response_model=TokenResponse, status_code=201)
async def register_account(request: Request, body: EmailPasswordRequest) -> TokenResponse:
    session_factory = request.app.state.db
    clock = request.app.state.clock
    try:
        user_id = await asyncio.to_thread(
            register_password_user,
            session_factory,
            clock,
            email=body.email,
            password=body.password,
        )
    except Conflict:
        raise
    response = await _issue_token_response(request, user_id)
    _LOG.info("POST /api/auth/register status=201 user_id=%s", user_id)
    return response


@router.post("/login", response_model=TokenResponse)
async def login_account(request: Request, body: EmailPasswordRequest) -> TokenResponse:
    session_factory = request.app.state.db
    user_id = await asyncio.to_thread(
        authenticate_password_user,
        session_factory,
        email=body.email,
        password=body.password,
    )
    if user_id is None:
        raise _unauthorized()
    response = await _issue_token_response(request, user_id)
    _LOG.info("POST /api/auth/login status=200 user_id=%s", user_id)
    return response


@router.post("/refresh", response_model=TokenResponse)
async def refresh_tokens(request: Request, body: RefreshRequest) -> TokenResponse:
    session_factory = request.app.state.db
    clock = request.app.state.clock
    loaded = await asyncio.to_thread(load_valid_refresh, session_factory, body.refresh_token, clock)
    if loaded is None:
        raise _unauthorized()
    old_row_id, user_id = loaded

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
    session_factory = request.app.state.db
    clock = request.app.state.clock
    await asyncio.to_thread(revoke_refresh, session_factory, body.refresh_token, clock)
    _LOG.info("POST /api/auth/logout status=204")
    return Response(status_code=204)


@router.post("/password", status_code=204, response_class=Response)
async def change_password(request: Request, body: ChangePasswordRequest) -> Response:
    user_id = request_user_id(request)
    session_factory = request.app.state.db
    try:
        await asyncio.to_thread(
            change_user_password,
            session_factory,
            user_id,
            current_password=body.current_password,
            new_password=body.new_password,
        )
    except WrongPasswordError:
        raise _unauthorized() from None
    _LOG.info("POST /api/auth/password status=204 user_id=%s", user_id)
    return Response(status_code=204)


@router.post("/ws-ticket", response_model=WsTicketResponse)
async def ws_ticket(request: Request) -> WsTicketResponse:
    user_id = request_user_id(request)
    tokens = request.app.state.token_service
    ticket, expires_in = tokens.issue_ws_ticket(user_id)
    return WsTicketResponse(ticket=ticket, expires_in=expires_in)