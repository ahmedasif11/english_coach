from __future__ import annotations

from datetime import UTC, datetime, timedelta

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.orm import Session as OrmSession
from starlette.websockets import WebSocketDisconnect

from backend.auth.google import GoogleIdTokenVerifier, sign_test_google_id_token
from backend.auth.rate_limit import RateLimiter
from backend.auth.tokens import WS_TICKET_LIFETIME_S, TokenService
from backend.core.clock import FixedClock
from backend.core.config import Settings, load_settings
from backend.main import create_app
from backend.storage.db import create_engine_for_settings, run_migrations
from backend.storage.models import Session as SessionRow
from backend.storage.models import User

_API_BASE = "http://127.0.0.1:8765"
_ORIGIN = "http://127.0.0.1:8765"
_TEST_HMAC = b"test-google-hmac-key"
_CLIENT_ID = "test-google-client-id"
_AUTH_SECRET = "hosted-auth-secret-at-least-16"


def _hosted_settings(**updates: object) -> Settings:
    base = load_settings().model_copy(
        update={
            "profile": "hosted",
            "host": "127.0.0.1",
            "offline_guard": False,
            "auth_secret": _AUTH_SECRET,
            "google_client_id": _CLIENT_ID,
            "cors_origins": (_ORIGIN,),
        }
    )
    return base.model_copy(update=updates)


def _hosted_client(
    clock: FixedClock | None = None,
    *,
    rate_limit: int | None = None,
    **settings_updates: object,
) -> tuple[TestClient, object]:
    fixed = clock or FixedClock(datetime(2026, 6, 1, 12, 0, 0, tzinfo=UTC))
    settings = _hosted_settings(**settings_updates)
    run_migrations(settings)
    app = create_app(settings)
    app.state.clock = fixed
    app.state.token_service = TokenService(_AUTH_SECRET, fixed)
    app.state.google_id_token_verifier = GoogleIdTokenVerifier(
        client_id=_CLIENT_ID,
        hmac_key=_TEST_HMAC,
        clock=fixed,
    )
    if rate_limit is not None:
        app.state.rate_limiter = RateLimiter(sign_in_limit=rate_limit, user_limit=rate_limit)
    return TestClient(app, base_url=_API_BASE), app


def _bearer(access: str) -> dict[str, str]:
    return {"Authorization": f"Bearer {access}", "Origin": _ORIGIN}


def _google_id(clock: FixedClock, sub: str = "google-sub-1", **kwargs: object) -> str:
    exp = int((clock.now() + timedelta(hours=1)).timestamp())
    return sign_test_google_id_token(
        hmac_key=_TEST_HMAC,
        client_id=_CLIENT_ID,
        sub=sub,
        exp=exp,
        **kwargs,  # type: ignore[arg-type]
    )


def _ws_headers() -> dict[str, str]:
    return {"Host": "127.0.0.1:8765", "Origin": _ORIGIN}


def test_bad_google_signature_401() -> None:
    clock = FixedClock(datetime(2026, 6, 1, 12, 0, 0, tzinfo=UTC))
    with _hosted_client(clock)[0] as client:
        token = sign_test_google_id_token(
            hmac_key=_TEST_HMAC,
            client_id=_CLIENT_ID,
            sub="x",
            bad_signature=True,
        )
        resp = client.post(
            "/api/auth/google",
            json={"id_token": token},
            headers={"Origin": _ORIGIN},
        )
        assert resp.status_code == 401


def test_refresh_rotation_and_reuse_401() -> None:
    clock = FixedClock(datetime(2026, 6, 1, 12, 0, 0, tzinfo=UTC))
    client, app = _hosted_client(clock)
    with client:
        first = client.post(
            "/api/auth/google",
            json={"id_token": _google_id(clock)},
            headers={"Origin": _ORIGIN},
        ).json()
        old_refresh = first["refresh_token"]
        rotated = client.post(
            "/api/auth/refresh",
            json={"refresh_token": old_refresh},
            headers={"Origin": _ORIGIN},
        )
        assert rotated.status_code == 200
        new_refresh = rotated.json()["refresh_token"]
        assert new_refresh != old_refresh
        reuse = client.post(
            "/api/auth/refresh",
            json={"refresh_token": old_refresh},
            headers={"Origin": _ORIGIN},
        )
        assert reuse.status_code == 401


def test_ws_ticket_expired_rejected() -> None:
    clock = FixedClock(datetime(2026, 6, 1, 12, 0, 0, tzinfo=UTC))
    client, app = _hosted_client(clock)
    with client:
        tokens = client.post(
            "/api/auth/google",
            json={"id_token": _google_id(clock)},
            headers={"Origin": _ORIGIN},
        ).json()
        ticket_resp = client.post(
            "/api/auth/ws-ticket",
            headers=_bearer(tokens["access_token"]),
        )
        assert ticket_resp.status_code == 200
        ticket = ticket_resp.json()["ticket"]

        run_migrations(app.state.settings)
        engine = create_engine_for_settings(app.state.settings)
        with OrmSession(engine) as db:
            row = SessionRow(
                mode="conversation",
                status="active",
                started_at="2026-06-01T12:00:00Z",
                user_id=int(
                    db.scalars(select(User).where(User.auth_subject == "google-sub-1")).first().id  # type: ignore[union-attr]
                ),
            )
            db.add(row)
            db.commit()
            db.refresh(row)
            session_id = int(row.id)

        expired_clock = FixedClock(
            clock.now() + timedelta(seconds=WS_TICKET_LIFETIME_S + 1),
        )
        app.state.clock = expired_clock
        app.state.token_service = TokenService(_AUTH_SECRET, expired_clock)

        with (
            pytest.raises(WebSocketDisconnect) as exc_info,
            client.websocket_connect(
                f"/ws/session/{session_id}",
                subprotocols=["coach.v1", f"coach.token.{ticket}"],
                headers=_ws_headers(),
            ),
        ):
            pass
        assert exc_info.value.code == 1008


def test_user_a_cannot_delete_user_b_session() -> None:
    clock = FixedClock(datetime(2026, 6, 1, 12, 0, 0, tzinfo=UTC))
    client, app = _hosted_client(clock)
    with client:
        a = client.post(
            "/api/auth/google",
            json={"id_token": _google_id(clock, sub="user-a")},
            headers={"Origin": _ORIGIN},
        ).json()
        client.post(
            "/api/auth/google",
            json={"id_token": _google_id(clock, sub="user-b")},
            headers={"Origin": _ORIGIN},
        )

        run_migrations(app.state.settings)
        engine = create_engine_for_settings(app.state.settings)
        with OrmSession(engine) as db:
            user_b = db.scalars(select(User).where(User.auth_subject == "user-b")).first()
            assert user_b is not None
            row = SessionRow(
                mode="conversation",
                status="analyzed",
                started_at="2026-06-01T12:00:00Z",
                ended_at="2026-06-01T12:05:00Z",
                user_id=int(user_b.id),
            )
            db.add(row)
            db.commit()
            db.refresh(row)
            session_id = int(row.id)

        denied = client.delete(
            f"/api/sessions/{session_id}",
            headers=_bearer(a["access_token"]),
        )
        assert denied.status_code == 404


def test_local_offline_launch_token_and_forbidden_host() -> None:
    settings = load_settings().model_copy(update={"offline_guard": False})
    app = create_app(settings)
    token = app.state.api_token
    with TestClient(app, base_url=_API_BASE) as client:
        ok = client.get(
            "/api/profile",
            headers={"X-Coach-Token": token, "Origin": _ORIGIN},
        )
        assert ok.status_code == 200
        google = client.post("/api/auth/google", json={"id_token": "x"})
        assert google.status_code == 404
    with TestClient(app, base_url="http://evil.test:8765") as client:
        resp = client.get("/api/health", headers={"Host": "evil.test"})
        assert resp.status_code == 403


def test_rate_limit_sign_in_counts_bad_tokens() -> None:
    clock = FixedClock(datetime(2026, 6, 1, 12, 0, 0, tzinfo=UTC))
    bad = sign_test_google_id_token(
        hmac_key=_TEST_HMAC,
        client_id=_CLIENT_ID,
        sub="x",
        bad_signature=True,
    )
    with _hosted_client(clock, rate_limit=2)[0] as client:
        h = {"Origin": _ORIGIN}
        first = client.post("/api/auth/google", json={"id_token": bad}, headers=h)
        second = client.post("/api/auth/google", json={"id_token": _google_id(clock)}, headers=h)
        third = client.post("/api/auth/google", json={"id_token": bad}, headers=h)
        assert first.status_code == 401
        assert second.status_code == 200
        assert third.status_code == 429


def test_rate_limit_authenticated_one_slot_per_request() -> None:
    clock = FixedClock(datetime(2026, 6, 1, 12, 0, 0, tzinfo=UTC))
    with _hosted_client(clock, rate_limit=2)[0] as client:
        tokens = client.post(
            "/api/auth/google",
            json={"id_token": _google_id(clock)},
            headers={"Origin": _ORIGIN},
        ).json()
        bearer = _bearer(tokens["access_token"])
        assert client.get("/api/profile", headers=bearer).status_code == 200
        assert client.get("/api/profile", headers=bearer).status_code == 200
        assert client.get("/api/profile", headers=bearer).status_code == 429


def test_local_offline_ws_rejects_launch_token_as_hosted_ticket() -> None:
    """Hosted ticket verifier is not used in local-offline profile."""
    settings = load_settings().model_copy(update={"offline_guard": False})
    app = create_app(settings)
    with TestClient(app, base_url=_API_BASE) as client:
        assert client.post("/api/auth/ws-ticket").status_code == 404