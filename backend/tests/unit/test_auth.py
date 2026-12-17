from __future__ import annotations

import io
import json
import tempfile
import wave
from datetime import UTC, datetime, timedelta
from pathlib import Path
from unittest.mock import patch

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import func, select
from sqlalchemy.orm import Session as OrmSession
from starlette.websockets import WebSocketDisconnect

import backend.api.rest as rest_api
from backend.api.live_slot import acquire_live_slot_sync, release_live_slot_sync
from backend.auth.google import GoogleIdTokenVerifier, sign_test_google_id_token
from backend.auth.passwords import auth_subject_for_email
from backend.auth.rate_limit import RateLimiter
from backend.auth.tokens import WS_TICKET_LIFETIME_S, TokenService
from backend.core.clock import FixedClock
from backend.core.config import Settings, load_settings
from backend.main import create_app
from backend.storage.db import create_engine_for_settings, run_migrations
from backend.storage.models import Job, ProfileFact, Review, Turn, User
from backend.storage.models import Session as SessionRow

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


def _minimal_wav_bytes() -> bytes:
    buf = io.BytesIO()
    with wave.open(buf, "wb") as wf:
        wf.setnchannels(1)
        wf.setsampwidth(2)
        wf.setframerate(16_000)
        wf.writeframes(b"\x00\x00" * 160)
    return buf.getvalue()


def _seed_user_b_cross_user_rows(
    app: object,
) -> tuple[int, int, int, int, int, str]:
    """Returns B's session ids, job, turn, fact ids, and review JSON."""
    run_migrations(app.state.settings)  # type: ignore[attr-defined]
    engine = create_engine_for_settings(app.state.settings)  # type: ignore[attr-defined]
    review_json = json.dumps({"summary": "user-b-only"})
    with OrmSession(engine) as db:
        user_b = db.scalars(select(User).where(User.auth_subject == "user-b")).first()
        assert user_b is not None
        uid_b = int(user_b.id)
        session_analyzed = SessionRow(
            mode="conversation",
            status="analyzed",
            started_at="2026-06-01T12:00:00Z",
            ended_at="2026-06-01T12:05:00Z",
            user_id=uid_b,
        )
        session_active = SessionRow(
            mode="conversation",
            status="active",
            started_at="2026-06-01T12:20:00Z",
            user_id=uid_b,
        )
        db.add_all([session_analyzed, session_active])
        db.flush()
        sid_analyzed = int(session_analyzed.id)
        sid_active = int(session_active.id)
        db.add(
            Review(
                user_id=uid_b,
                session_id=sid_analyzed,
                content_json=review_json,
                generated_at="2026-06-01T12:06:00Z",
            )
        )
        db.add(
            Job(
                user_id=uid_b,
                type="analyze_session",
                payload_json=json.dumps(
                    {"session_id": sid_analyzed, "stages": {}, "progress": 1.0}
                ),
                status="done",
                attempts=1,
                created_at="2026-06-01T12:05:00Z",
            )
        )
        db.add(
            Turn(
                session_id=sid_analyzed,
                idx=0,
                speaker="learner",
                audio_path=f"audio/{uid_b}/{sid_analyzed}/0.wav",
            )
        )
        db.add(
            ProfileFact(
                user_id=uid_b,
                key="only-b",
                value="secret",
                deleted=0,
                updated_at="2026-06-01T12:00:00Z",
            )
        )
        db.flush()
        job_id = int(
            db.scalars(select(Job.id).where(Job.user_id == uid_b)).one()
        )
        turn_id = int(
            db.scalars(select(Turn.id).where(Turn.session_id == sid_analyzed)).one()
        )
        fact_id = int(
            db.scalars(
                select(ProfileFact.id).where(
                    ProfileFact.user_id == uid_b,
                    ProfileFact.key == "only-b",
                )
            ).one()
        )
        db.commit()
    return sid_analyzed, sid_active, job_id, turn_id, fact_id, review_json


def test_user_a_cross_user_review_jobs_audio_turns_facts() -> None:
    clock = FixedClock(datetime(2026, 6, 1, 12, 0, 0, tzinfo=UTC))
    client, app = _hosted_client(clock)
    with client:
        tokens_a = client.post(
            "/api/auth/google",
            json={"id_token": _google_id(clock, sub="user-a")},
            headers={"Origin": _ORIGIN},
        ).json()
        tokens_b = client.post(
            "/api/auth/google",
            json={"id_token": _google_id(clock, sub="user-b")},
            headers={"Origin": _ORIGIN},
        ).json()
        bearer_a = _bearer(tokens_a["access_token"])
        bearer_b = _bearer(tokens_b["access_token"])
        sid_analyzed, sid_active, job_id, turn_id, fact_id, review_json = (
            _seed_user_b_cross_user_rows(app)
        )

        review_denied = client.get(
            f"/api/sessions/{sid_analyzed}/review",
            headers=bearer_a,
        )
        assert review_denied.status_code == 404

        job_denied = client.get(f"/api/jobs/{job_id}", headers=bearer_a)
        assert job_denied.status_code == 404

        audio_denied = client.get(f"/api/audio/{turn_id}", headers=bearer_a)
        assert audio_denied.status_code == 404
        assert "url" not in audio_denied.text.lower()

        turn_before = client.post(
            f"/api/v1/sessions/{sid_active}/turns",
            headers={**bearer_a, "Content-Type": "audio/wav"},
            content=_minimal_wav_bytes(),
        )
        assert turn_before.status_code == 404

        listed = client.get("/api/profile/facts", headers=bearer_a).json()
        assert all(f.get("key") != "only-b" for f in listed.get("facts", []))

        patch_denied = client.patch(
            f"/api/profile/facts/{fact_id}",
            headers=bearer_a,
            json={"value": "hacked"},
        )
        assert patch_denied.status_code == 404

        delete_denied = client.delete(f"/api/profile/facts/{fact_id}", headers=bearer_a)
        assert delete_denied.status_code == 404

        job_ok = client.get(f"/api/jobs/{job_id}", headers=bearer_b)
        assert job_ok.status_code == 200
        assert job_ok.json()["id"] == job_id

        fact_ok = client.get("/api/profile/facts", headers=bearer_b).json()
        assert any(f["id"] == fact_id and f["value"] == "secret" for f in fact_ok["facts"])

        engine = create_engine_for_settings(app.state.settings)
        with OrmSession(engine) as db:
            review = db.scalars(
                select(Review).where(Review.session_id == sid_analyzed)
            ).one()
            assert review.content_json == review_json
            job = db.get(Job, job_id)
            assert job is not None
            assert job.status == "done"
            fact = db.get(ProfileFact, fact_id)
            assert fact is not None
            assert fact.value == "secret"
            assert fact.deleted == 0
            turn_count = db.scalar(
                select(func.count()).select_from(Turn).where(Turn.session_id == sid_active)
            )
            assert turn_count == 0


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
        assert google.status_code == 401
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


def test_local_offline_ws_ticket_and_launch_token_ws(tmp_path: Path) -> None:
    from backend.tests.unit.test_api_ws import (
        _install_fake_factory,
        _recv_json,
        _voice_settings,
        _ws_headers,
        _ws_subprotocols,
    )

    settings = _voice_settings(tmp_path)
    app = create_app(settings)
    launch = app.state.api_token
    with TestClient(app, base_url=_API_BASE) as client:
        _install_fake_factory(client.app, tmp_path=tmp_path)
        assert client.post("/api/auth/google", json={"id_token": "x"}).status_code == 401
        no_bearer = client.post("/api/auth/ws-ticket", headers={"Origin": _ORIGIN})
        assert no_bearer.status_code == 401
        assert no_bearer.json()["error"]["code"] == "UNAUTHORIZED"

        reg = client.post(
            "/api/v1/auth/register",
            json=_password_body(email="ws-ticket@example.com"),
            headers={"Origin": _ORIGIN},
        )
        assert reg.status_code == 201
        access = reg.json()["access_token"]
        bearer = _bearer(access)
        ticket_resp = client.post("/api/v1/auth/ws-ticket", headers=bearer)
        assert ticket_resp.status_code == 200
        body = ticket_resp.json()
        assert body["expires_in"] == WS_TICKET_LIFETIME_S
        ticket = body["ticket"]

        sid = int(
            client.post(
                "/api/v1/sessions",
                headers={**bearer, "Idempotency-Key": "ws-ticket-session"},
                json={"mode": "conversation"},
            ).json()["id"]
        )
        with client.websocket_connect(
            f"/ws/v1/session/{sid}",
            headers=_ws_headers(),
            subprotocols=["coach.v1", f"coach.token.{ticket}"],
        ) as ws:
            ws.send_json(
                {
                    "t": "hello",
                    "v": 1,
                    "audio_in": "pcm16_16k",
                    "audio_out": ["pcm16_24k"],
                    "resume_after": None,
                }
            )
            msg = _recv_json(ws)
            assert msg.get("t") == "hello_ok"

        launch_sid = int(
            client.post(
                "/api/sessions",
                headers={"X-Coach-Token": launch, "Origin": _ORIGIN},
                json={"mode": "conversation"},
            ).json()["id"]
        )
        with client.websocket_connect(
            f"/ws/session/{launch_sid}",
            headers=_ws_headers(origin=None),
            subprotocols=_ws_subprotocols(launch),
        ) as ws:
            assert ws.accepted_subprotocol == "coach.v1"


def _seed_two_user_sessions(
    app: object,
    *,
    sub_a: str = "user-a",
    sub_b: str = "user-b",
) -> tuple[int, int, int, int]:
    run_migrations(app.state.settings)  # type: ignore[attr-defined]
    engine = create_engine_for_settings(app.state.settings)  # type: ignore[attr-defined]
    with OrmSession(engine) as db:
        user_a = db.scalars(select(User).where(User.auth_subject == sub_a)).first()
        user_b = db.scalars(select(User).where(User.auth_subject == sub_b)).first()
        assert user_a is not None and user_b is not None
        uid_a = int(user_a.id)
        uid_b = int(user_b.id)
        row_a = SessionRow(
            mode="conversation",
            status="analyzed",
            started_at="2026-06-01T12:00:00Z",
            ended_at="2026-06-01T12:05:00Z",
            user_id=uid_a,
        )
        row_b = SessionRow(
            mode="conversation",
            status="analyzed",
            started_at="2026-06-01T12:10:00Z",
            ended_at="2026-06-01T12:15:00Z",
            user_id=uid_b,
        )
        db.add_all([row_a, row_b])
        db.flush()
        db.add(ProfileFact(user_id=uid_a, key="only-a", value="x", deleted=0))
        db.commit()
        return uid_a, uid_b, int(row_a.id), int(row_b.id)


@pytest.mark.parametrize("delete_path", ["/api/me", "/api/v1/me"])
def test_hosted_delete_me_wipes_personal_rows_and_revokes_refresh(delete_path: str) -> None:
    clock = FixedClock(datetime(2026, 6, 1, 12, 0, 0, tzinfo=UTC))
    client, app = _hosted_client(clock)
    with client:
        tokens_a = client.post(
            "/api/auth/google",
            json={"id_token": _google_id(clock, sub="user-a")},
            headers={"Origin": _ORIGIN},
        ).json()
        client.post(
            "/api/auth/google",
            json={"id_token": _google_id(clock, sub="user-b")},
            headers={"Origin": _ORIGIN},
        )
        uid_a, uid_b, _sid_a, sid_b = _seed_two_user_sessions(app)
        bearer_a = _bearer(tokens_a["access_token"])

        vacuum_forbidden = AssertionError("VACUUM must not run")
        with patch.object(rest_api, "_vacuum_sync", side_effect=vacuum_forbidden):
            deleted = client.delete(delete_path, headers=bearer_a)
        assert deleted.status_code == 204

        engine = create_engine_for_settings(app.state.settings)
        with OrmSession(engine) as db:
            user_a = db.get(User, uid_a)
            assert user_a is not None
            assert user_a.deleted_at is not None
            assert (
                db.scalar(
                    select(func.count())
                    .select_from(SessionRow)
                    .where(SessionRow.user_id == uid_a)
                )
                == 0
            )
            assert (
                db.scalar(
                    select(func.count())
                    .select_from(ProfileFact)
                    .where(ProfileFact.user_id == uid_a)
                )
                == 0
            )
            assert db.get(SessionRow, sid_b) is not None

        refresh = client.post(
            "/api/auth/refresh",
            json={"refresh_token": tokens_a["refresh_token"]},
            headers={"Origin": _ORIGIN},
        )
        assert refresh.status_code == 401
        assert client.get("/api/profile", headers=bearer_a).status_code == 200


def test_hosted_delete_me_live_slot_returns_409_and_keeps_rows() -> None:
    clock = FixedClock(datetime(2026, 6, 1, 12, 0, 0, tzinfo=UTC))
    client, app = _hosted_client(clock)
    with client:
        tokens = client.post(
            "/api/auth/google",
            json={"id_token": _google_id(clock, sub="solo-user")},
            headers={"Origin": _ORIGIN},
        ).json()
        engine = create_engine_for_settings(app.state.settings)
        with OrmSession(engine) as db:
            user = db.scalars(select(User).where(User.auth_subject == "solo-user")).first()
            assert user is not None
            uid_a = int(user.id)
            row = SessionRow(
                mode="conversation",
                status="analyzed",
                started_at="2026-06-01T12:00:00Z",
                ended_at="2026-06-01T12:05:00Z",
                user_id=uid_a,
            )
            db.add(row)
            db.commit()
            db.refresh(row)
            sid_a = int(row.id)

        engine = create_engine_for_settings(app.state.settings)
        slot = acquire_live_slot_sync(
            engine,
            user_id=uid_a,
            session_id=sid_a,
            acquired_at="2026-06-01T12:00:00Z",
        )
        assert slot is not None
        try:
            blocked = client.delete("/api/me", headers=_bearer(tokens["access_token"]))
            assert blocked.status_code == 409
        finally:
            release_live_slot_sync(slot, user_id=uid_a)
            engine.dispose()

        with OrmSession(create_engine_for_settings(app.state.settings)) as db:
            assert db.get(SessionRow, sid_a) is not None
            user = db.get(User, uid_a)
            assert user is not None
            assert user.deleted_at is None


def test_hosted_delete_me_requires_bearer() -> None:
    clock = FixedClock(datetime(2026, 6, 1, 12, 0, 0, tzinfo=UTC))
    with _hosted_client(clock)[0] as client:
        client.post(
            "/api/auth/google",
            json={"id_token": _google_id(clock)},
            headers={"Origin": _ORIGIN},
        )
        no_auth = client.delete("/api/me", headers={"Origin": _ORIGIN})
        assert no_auth.status_code == 401
        bad = client.delete("/api/me", headers=_bearer("not-a-valid-access-token"))
        assert bad.status_code == 401


@pytest.mark.parametrize("delete_path", ["/api/me", "/api/v1/me"])
def test_local_offline_delete_me_not_found(delete_path: str) -> None:
    settings = load_settings().model_copy(update={"offline_guard": False})
    app = create_app(settings)
    launch = app.state.api_token
    headers = {"X-Coach-Token": launch, "Origin": _ORIGIN}
    with TestClient(app, base_url=_API_BASE) as client:
        assert client.delete(delete_path, headers=headers).status_code == 404


def _password_body(
    email: str = "learner@example.com",
    password: str = "password12",
) -> dict[str, str]:
    return {"email": email, "password": password}


def test_password_register_stores_hash_not_plaintext() -> None:
    clock = FixedClock(datetime(2026, 6, 1, 12, 0, 0, tzinfo=UTC))
    client, app = _hosted_client(clock)
    with client:
        resp = client.post(
            "/api/v1/auth/register",
            json=_password_body(),
            headers={"Origin": _ORIGIN},
        )
        assert resp.status_code == 201
        assert "access_token" in resp.json()

        engine = create_engine_for_settings(app.state.settings)
        with OrmSession(engine) as db:
            subject = auth_subject_for_email("learner@example.com")
            row = db.scalars(select(User).where(User.auth_subject == subject)).one()
            assert row.password_hash is not None
            assert row.password_hash != "password12"
            assert row.display_email == "learner@example.com"


def test_password_duplicate_email_409() -> None:
    clock = FixedClock(datetime(2026, 6, 1, 12, 0, 0, tzinfo=UTC))
    with _hosted_client(clock)[0] as client:
        h = {"Origin": _ORIGIN}
        first = client.post("/api/auth/register", json=_password_body(), headers=h)
        second = client.post("/api/auth/register", json=_password_body(), headers=h)
        assert first.status_code == 201
        assert second.status_code == 409


def test_password_wrong_password_401() -> None:
    clock = FixedClock(datetime(2026, 6, 1, 12, 0, 0, tzinfo=UTC))
    with _hosted_client(clock)[0] as client:
        h = {"Origin": _ORIGIN}
        client.post("/api/auth/register", json=_password_body(), headers=h)
        bad = client.post(
            "/api/auth/login",
            json=_password_body(password="wrongpass1"),
            headers=h,
        )
        assert bad.status_code == 401
        assert bad.json()["error"]["message"] == "invalid credentials"
        missing = client.post(
            "/api/auth/login",
            json=_password_body(email="nobody@example.com"),
            headers=h,
        )
        assert missing.status_code == 401
        assert missing.json()["error"]["message"] == "invalid credentials"


def test_local_offline_google_hmac_success() -> None:
    clock = FixedClock(datetime(2026, 6, 1, 12, 0, 0, tzinfo=UTC))
    with tempfile.TemporaryDirectory() as tmp:
        settings = load_settings().model_copy(
            update={
                "offline_guard": False,
                "data_dir": Path(tmp),
                "google_client_id": _CLIENT_ID,
            },
        )
        run_migrations(settings)
        app = create_app(settings)
        app.state.clock = clock
        app.state.google_id_token_verifier = GoogleIdTokenVerifier(
            client_id=_CLIENT_ID,
            hmac_key=_TEST_HMAC,
            clock=clock,
        )
        with TestClient(app, base_url=_API_BASE) as client:
            resp = client.post(
                "/api/auth/google",
                json={"id_token": _google_id(clock)},
                headers={"Origin": _ORIGIN},
            )
            assert resp.status_code == 200
            assert "access_token" in resp.json()


def test_local_offline_password_register_and_bearer() -> None:
    with tempfile.TemporaryDirectory() as tmp:
        settings = load_settings().model_copy(
            update={"offline_guard": False, "data_dir": Path(tmp)},
        )
        run_migrations(settings)
        app = create_app(settings)
        launch = app.state.api_token
        with TestClient(app, base_url=_API_BASE) as client:
            reg = client.post(
                "/api/v1/auth/register",
                json=_password_body(email="local@example.com"),
                headers={"Origin": _ORIGIN},
            )
            assert reg.status_code == 201
            tokens = reg.json()
            bearer = _bearer(tokens["access_token"])
            profile = client.get("/api/profile", headers=bearer)
            assert profile.status_code == 200
            assert client.post("/api/auth/google", json={"id_token": "x"}).status_code == 401
            still_launch = client.get(
                "/api/profile",
                headers={"X-Coach-Token": launch, "Origin": _ORIGIN},
            )
            assert still_launch.status_code == 200


def test_password_register_blocked_for_existing_google_email() -> None:
    clock = FixedClock(datetime(2026, 6, 1, 12, 0, 0, tzinfo=UTC))
    with _hosted_client(clock)[0] as client:
        h = {"Origin": _ORIGIN}
        client.post(
            "/api/auth/google",
            json={
                "id_token": sign_test_google_id_token(
                    hmac_key=_TEST_HMAC,
                    client_id=_CLIENT_ID,
                    sub="google-only",
                    exp=int((clock.now() + timedelta(hours=1)).timestamp()),
                    email="shared@example.com",
                )
            },
            headers=h,
        )
        blocked = client.post(
            "/api/auth/register",
            json=_password_body(email="shared@example.com"),
            headers=h,
        )
        assert blocked.status_code == 409


_FLUTTER_WEB_ORIGIN = "http://127.0.0.1:8080"


def test_local_offline_options_login_preflight_8080() -> None:
    settings = load_settings().model_copy(update={"offline_guard": False})
    app = create_app(settings)
    with TestClient(app, base_url=_API_BASE) as client:
        preflight = client.options(
            "/api/v1/auth/login",
            headers={
                "Origin": _FLUTTER_WEB_ORIGIN,
                "Access-Control-Request-Method": "POST",
                "Access-Control-Request-Headers": "content-type",
            },
        )
        assert preflight.status_code == 204
        assert preflight.headers.get("access-control-allow-origin") == _FLUTTER_WEB_ORIGIN

        denied = client.options(
            "/api/v1/auth/login",
            headers={"Origin": "http://evil.test:8080"},
        )
        assert denied.status_code == 403

        reg = client.post(
            "/api/v1/auth/register",
            json=_password_body(email="preflight@example.com"),
            headers={"Origin": _FLUTTER_WEB_ORIGIN},
        )
        assert reg.status_code == 201


def _register_and_bearer(client: TestClient, email: str) -> dict[str, str]:
    reg = client.post(
        "/api/v1/auth/register",
        json=_password_body(email=email),
        headers={"Origin": _ORIGIN},
    )
    assert reg.status_code == 201
    return _bearer(reg.json()["access_token"])


@pytest.mark.parametrize("me_path", ["/api/me", "/api/v1/me"])
def test_get_me_password_account_hosted(me_path: str) -> None:
    clock = FixedClock(datetime(2026, 6, 1, 12, 0, 0, tzinfo=UTC))
    with _hosted_client(clock)[0] as client:
        bearer = _register_and_bearer(client, "me-user@example.com")
        resp = client.get(me_path, headers=bearer)
        assert resp.status_code == 200
        body = resp.json()
        assert body["display_email"] == "me-user@example.com"
        assert body["auth_kind"] == "password"
        assert body["created_at"]


def test_get_me_google_account_hosted() -> None:
    clock = FixedClock(datetime(2026, 6, 1, 12, 0, 0, tzinfo=UTC))
    with _hosted_client(clock)[0] as client:
        tokens = client.post(
            "/api/auth/google",
            json={
                "id_token": sign_test_google_id_token(
                    hmac_key=_TEST_HMAC,
                    client_id=_CLIENT_ID,
                    sub="google-me",
                    exp=int((clock.now() + timedelta(hours=1)).timestamp()),
                    email="google-me@example.com",
                )
            },
            headers={"Origin": _ORIGIN},
        ).json()
        resp = client.get("/api/v1/me", headers=_bearer(tokens["access_token"]))
        assert resp.status_code == 200
        body = resp.json()
        assert body["display_email"] == "google-me@example.com"
        assert body["auth_kind"] == "google"


def test_get_me_requires_bearer_hosted() -> None:
    clock = FixedClock(datetime(2026, 6, 1, 12, 0, 0, tzinfo=UTC))
    with _hosted_client(clock)[0] as client:
        assert client.get("/api/v1/me", headers={"Origin": _ORIGIN}).status_code == 401


def test_get_me_scoped_to_bearer_user() -> None:
    clock = FixedClock(datetime(2026, 6, 1, 12, 0, 0, tzinfo=UTC))
    with _hosted_client(clock)[0] as client:
        bearer_a = _register_and_bearer(client, "user-a-me@example.com")
        bearer_b = _register_and_bearer(client, "user-b-me@example.com")
        me_a = client.get("/api/v1/me", headers=bearer_a).json()
        me_b = client.get("/api/v1/me", headers=bearer_b).json()
        assert me_a["display_email"] == "user-a-me@example.com"
        assert me_b["display_email"] == "user-b-me@example.com"


def test_patch_me_updates_email_and_login() -> None:
    clock = FixedClock(datetime(2026, 6, 1, 12, 0, 0, tzinfo=UTC))
    client, app = _hosted_client(clock)
    with client:
        bearer = _register_and_bearer(client, "old-email@example.com")
        patched = client.patch(
            "/api/v1/me",
            json={"display_email": "new-email@example.com", "current_password": "password12"},
            headers=bearer,
        )
        assert patched.status_code == 200
        assert patched.json()["display_email"] == "new-email@example.com"

        engine = create_engine_for_settings(app.state.settings)
        with OrmSession(engine) as db:
            subject = auth_subject_for_email("new-email@example.com")
            row = db.scalars(select(User).where(User.auth_subject == subject)).one()
            assert row.display_email == "new-email@example.com"

        login_new = client.post(
            "/api/auth/login",
            json=_password_body(email="new-email@example.com"),
            headers={"Origin": _ORIGIN},
        )
        assert login_new.status_code == 200
        login_old = client.post(
            "/api/auth/login",
            json=_password_body(email="old-email@example.com"),
            headers={"Origin": _ORIGIN},
        )
        assert login_old.status_code == 401


def test_patch_me_duplicate_email_409() -> None:
    clock = FixedClock(datetime(2026, 6, 1, 12, 0, 0, tzinfo=UTC))
    with _hosted_client(clock)[0] as client:
        _register_and_bearer(client, "taken@example.com")
        bearer = _register_and_bearer(client, "owner@example.com")
        resp = client.patch(
            "/api/v1/me",
            json={"display_email": "taken@example.com", "current_password": "password12"},
            headers=bearer,
        )
        assert resp.status_code == 409


def test_patch_me_wrong_password_401_same_as_login() -> None:
    clock = FixedClock(datetime(2026, 6, 1, 12, 0, 0, tzinfo=UTC))
    with _hosted_client(clock)[0] as client:
        bearer = _register_and_bearer(client, "patch-pw@example.com")
        resp = client.patch(
            "/api/v1/me",
            json={"display_email": "other@example.com", "current_password": "wrongpass1"},
            headers=bearer,
        )
        assert resp.status_code == 401
        assert resp.json()["error"]["message"] == "invalid credentials"


def test_google_user_cannot_patch_email_or_change_password() -> None:
    clock = FixedClock(datetime(2026, 6, 1, 12, 0, 0, tzinfo=UTC))
    with _hosted_client(clock)[0] as client:
        tokens = client.post(
            "/api/auth/google",
            json={"id_token": _google_id(clock, sub="google-no-patch", email="g@example.com")},
            headers={"Origin": _ORIGIN},
        ).json()
        bearer = _bearer(tokens["access_token"])
        patch = client.patch(
            "/api/v1/me",
            json={"display_email": "new@example.com", "current_password": "password12"},
            headers=bearer,
        )
        assert patch.status_code == 409
        assert patch.json()["error"]["code"] == "AUTH_KIND"
        pwd = client.post(
            "/api/v1/auth/password",
            json={"current_password": "password12", "new_password": "newpassw0rd"},
            headers=bearer,
        )
        assert pwd.status_code == 409
        assert pwd.json()["error"]["code"] == "AUTH_KIND"


def test_change_password_then_login() -> None:
    clock = FixedClock(datetime(2026, 6, 1, 12, 0, 0, tzinfo=UTC))
    with _hosted_client(clock)[0] as client:
        bearer = _register_and_bearer(client, "chpw@example.com")
        changed = client.post(
            "/api/auth/password",
            json={"current_password": "password12", "new_password": "newpassw0rd"},
            headers=bearer,
        )
        assert changed.status_code == 204
        assert (
            client.post(
                "/api/auth/login",
                json=_password_body(email="chpw@example.com", password="newpassw0rd"),
                headers={"Origin": _ORIGIN},
            ).status_code
            == 200
        )
        assert (
            client.post(
                "/api/auth/login",
                json=_password_body(email="chpw@example.com", password="password12"),
                headers={"Origin": _ORIGIN},
            ).status_code
            == 401
        )


def test_local_offline_get_patch_me_allowed_usage_and_delete_404() -> None:
    with tempfile.TemporaryDirectory() as tmp:
        settings = load_settings().model_copy(
            update={"offline_guard": False, "data_dir": Path(tmp)},
        )
        run_migrations(settings)
        app = create_app(settings)
        launch = app.state.api_token
        launch_headers = {"X-Coach-Token": launch, "Origin": _ORIGIN}
        with TestClient(app, base_url=_API_BASE) as client:
            reg = client.post(
                "/api/v1/auth/register",
                json=_password_body(email="local-me@example.com"),
                headers={"Origin": _ORIGIN},
            )
            bearer = _bearer(reg.json()["access_token"])
            assert client.get("/api/me", headers=bearer).status_code == 200
            assert client.get("/api/v1/me", headers=bearer).status_code == 200
            assert (
                client.patch(
                    "/api/me",
                    json={
                        "display_email": "local-new@example.com",
                        "current_password": "password12",
                    },
                    headers=bearer,
                ).status_code
                == 200
            )
            assert client.get("/api/me/usage", headers=bearer).status_code == 404
            assert client.delete("/api/me", headers=bearer).status_code == 404
            auto_me = client.get("/api/me", headers=launch_headers)
            assert auto_me.status_code == 200
            assert auto_me.json()["auth_kind"] == "google"
            patch_auto = client.patch(
                "/api/me",
                json={"display_email": "x@example.com", "current_password": "password12"},
                headers=launch_headers,
            )
            assert patch_auto.status_code == 409
            assert patch_auto.json()["error"]["code"] == "AUTH_KIND"