from __future__ import annotations

import io
import shutil
import wave
from datetime import UTC, datetime
from pathlib import Path

import httpx
import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session, sessionmaker

from backend.auth.google import GoogleIdTokenVerifier
from backend.auth.tokens import TokenService
from backend.core.clock import FixedClock
from backend.main import create_app
from backend.storage.db import create_engine_for_settings, run_migrations
from backend.storage.models import Session as SessionRow
from backend.storage.models import Turn, User
from backend.storage.s3blob import S3BlobStore
from backend.tests.unit.test_api_rest import _API_BASE, _auth_headers, _test_settings
from backend.tests.unit.test_auth import (
    _AUTH_SECRET,
    _CLIENT_ID,
    _ORIGIN,
    _TEST_HMAC,
    _bearer,
    _google_id,
    _hosted_client,
    _hosted_settings,
)

_MAX_UPLOAD = 8 * 1024 * 1024


def _wav_bytes(
    *,
    channels: int = 1,
    rate: int = 16_000,
    frames: int = 160,
) -> bytes:
    buf = io.BytesIO()
    with wave.open(buf, "wb") as wf:
        wf.setnchannels(channels)
        wf.setsampwidth(2)
        wf.setframerate(rate)
        wf.writeframes(b"\x00\x00" * frames * channels)
    return buf.getvalue()


@pytest.fixture
def upload_client(tmp_path: Path) -> tuple[TestClient, str, sessionmaker[Session]]:
    settings = _test_settings(data_dir=tmp_path, offline_guard=False)
    run_migrations(settings)
    engine = create_engine_for_settings(settings)
    factory = sessionmaker(bind=engine, autoflush=False, autocommit=False)
    app = create_app(settings)
    token = app.state.api_token
    with TestClient(app, base_url=_API_BASE) as client:
        yield client, token, factory
    engine.dispose()


def _active_session(client: TestClient, token: str) -> int:
    resp = client.post(
        "/api/v1/sessions",
        headers=_auth_headers(token),
        json={"mode": "conversation"},
    )
    assert resp.status_code == 201
    return int(resp.json()["id"])


def _upload(
    client: TestClient,
    token: str,
    session_id: int,
    data: bytes,
    content_type: str = "audio/wav",
) -> object:
    return client.post(
        f"/api/v1/sessions/{session_id}/turns",
        headers=_auth_headers(token),
        files={"file": ("clip.wav", data, content_type)},
    )


def test_upload_16k_mono_wav_stores_turn(upload_client) -> None:
    client, token, factory = upload_client
    session_id = _active_session(client, token)
    wav = _wav_bytes()
    resp = _upload(client, token, session_id, wav)
    assert resp.status_code == 201
    body = resp.json()
    assert body["idx"] == 0
    assert body["duration_ms"] == 10
    assert body["audio_path"] == f"audio/{session_id}/0.wav"
    with factory() as db:
        turn = db.get(Turn, body["id"])
        assert turn is not None
        assert turn.speaker == "learner"
        assert turn.text_display is None
    stored = client.app.state.settings.data_dir / body["audio_path"]
    assert stored.is_file()
    assert is_target_wav(stored.read_bytes())


def is_target_wav(data: bytes) -> bool:
    with wave.open(io.BytesIO(data), "rb") as wf:
        return (
            wf.getnchannels() == 1
            and wf.getsampwidth() == 2
            and wf.getframerate() == 16_000
        )


def test_upload_decodes_with_ffmpeg_when_present(upload_client) -> None:
    if shutil.which("ffmpeg") is None:
        pytest.skip("ffmpeg not on PATH")
    client, token, _factory = upload_client
    session_id = _active_session(client, token)
    stereo = _wav_bytes(channels=2, rate=48_000, frames=480)
    resp = _upload(client, token, session_id, stereo)
    assert resp.status_code == 201
    path = client.app.state.settings.data_dir / resp.json()["audio_path"]
    assert is_target_wav(path.read_bytes())


def test_upload_rejects_long_and_oversize(upload_client) -> None:
    client, token, factory = upload_client
    session_id = _active_session(client, token)
    long_wav = _wav_bytes(frames=16_000 * 31)
    too_long = _upload(client, token, session_id, long_wav)
    assert too_long.status_code == 422
    assert too_long.json()["error"]["code"] == "AUDIO_TOO_LONG"
    with factory() as db:
        assert select_turns(db, session_id) == []

    huge = b"\x00" * (_MAX_UPLOAD + 1)
    too_big = _upload(client, token, session_id, huge)
    assert too_big.status_code == 413
    assert too_big.json()["error"]["code"] == "PAYLOAD_TOO_LARGE"


def select_turns(db: Session, session_id: int) -> list[Turn]:
    from sqlalchemy import select

    return list(db.scalars(select(Turn).where(Turn.session_id == session_id)).all())


def test_upload_validation_and_auth(upload_client) -> None:
    client, token, factory = upload_client
    session_id = _active_session(client, token)
    bad_type = _upload(client, token, session_id, b"not-audio", content_type="audio/mpeg")
    assert bad_type.status_code == 415

    unversioned = client.post(
        f"/api/sessions/{session_id}/turns",
        headers=_auth_headers(token),
        files={"file": ("clip.wav", _wav_bytes(), "audio/wav")},
    )
    assert unversioned.status_code == 404

    with factory() as db:
        row = db.get(SessionRow, session_id)
        assert row is not None
        row.status = "ended"
        other = User(created_at="2026-01-01T00:00:00Z")
        db.add(other)
        db.flush()
        foreign = SessionRow(user_id=other.id, mode="conversation", status="active")
        db.add(foreign)
        db.commit()
        foreign_id = foreign.id

    ended = _upload(client, token, session_id, _wav_bytes())
    assert ended.status_code == 409

    foreign_upload = _upload(client, token, foreign_id, _wav_bytes())
    assert foreign_upload.status_code == 404


def test_hosted_s3_upload_and_presigned_get(tmp_path: Path) -> None:
    clock = FixedClock(datetime(2026, 6, 1, 12, 0, 0, tzinfo=UTC))
    storage: dict[str, bytes] = {}

    def handler(request: httpx.Request) -> httpx.Response:
        if request.method == "PUT":
            key = request.url.path.removeprefix("/coach-audio/")
            storage[key] = request.content
            return httpx.Response(200)
        return httpx.Response(404)

    client_http = httpx.Client(
        transport=httpx.MockTransport(handler),
        follow_redirects=False,
    )
    settings = _hosted_settings(data_dir=tmp_path).model_copy(
        update={
            "blob_endpoint": "https://blob.test.local",
            "blob_bucket": "coach-audio",
            "blob_region": "us-east-1",
            "blob_access_key_id": "AKIDTEST",
            "blob_secret_access_key": "secret-for-signing",
        }
    )
    run_migrations(settings)
    app = create_app(settings)
    app.state.clock = clock
    app.state.token_service = TokenService(_AUTH_SECRET, clock)
    app.state.google_id_token_verifier = GoogleIdTokenVerifier(
        client_id=_CLIENT_ID,
        hmac_key=_TEST_HMAC,
        clock=clock,
    )
    with TestClient(app, base_url=_API_BASE) as client:
        client.app.state.blobs = S3BlobStore(
            settings.blob_endpoint or "",
            settings.blob_bucket or "",
            settings.blob_region,
            settings.blob_access_key_id or "",
            settings.blob_secret_access_key or "",
            client=client_http,
        )
        sign_in = client.post(
            "/api/auth/google",
            json={"id_token": _google_id(clock)},
            headers={"Origin": _ORIGIN},
        )
        assert sign_in.status_code == 200
        access = sign_in.json()["access_token"]
        created = client.post(
            "/api/v1/sessions",
            headers=_bearer(access),
            json={"mode": "conversation"},
        )
        assert created.status_code == 201
        session_id = int(created.json()["id"])
        uploaded = client.post(
            f"/api/v1/sessions/{session_id}/turns",
            headers=_bearer(access),
            files={"file": ("clip.wav", _wav_bytes(), "audio/wav")},
        )
        assert uploaded.status_code == 201
        body = uploaded.json()
        user_id = int(body["audio_path"].split("/")[1])
        assert body["audio_path"] == f"audio/{user_id}/{session_id}/0.wav"
        assert f"audio/{user_id}/{session_id}/0.wav" in storage
        turn_id = int(body["id"])
        signed = client.get(f"/api/v1/audio/{turn_id}", headers=_bearer(access))
        assert signed.status_code == 200
        signed_body = signed.json()
        assert signed_body["expires_in"] == 120
        url = signed_body["url"]
        assert f"audio/{user_id}/{session_id}/0.wav" in url
        assert "secret-for-signing" not in url
        assert "X-Amz-Expires=120" in url


def test_hosted_signed_audio_url(tmp_path: Path) -> None:
    clock = FixedClock(datetime(2026, 6, 1, 12, 0, 0, tzinfo=UTC))
    client, _app = _hosted_client(clock, data_dir=tmp_path)
    with client:
        sign_in = client.post(
            "/api/auth/google",
            json={"id_token": _google_id(clock)},
            headers={"Origin": _ORIGIN},
        )
        assert sign_in.status_code == 200
        access = sign_in.json()["access_token"]
        created = client.post(
            "/api/v1/sessions",
            headers=_bearer(access),
            json={"mode": "conversation"},
        )
        assert created.status_code == 201
        session_id = int(created.json()["id"])
        uploaded = client.post(
            f"/api/v1/sessions/{session_id}/turns",
            headers=_bearer(access),
            files={"file": ("clip.wav", _wav_bytes(), "audio/wav")},
        )
        assert uploaded.status_code == 201
        turn_id = int(uploaded.json()["id"])
        signed = client.get(f"/api/v1/audio/{turn_id}", headers=_bearer(access))
        assert signed.status_code == 200
        body = signed.json()
        assert body["expires_in"] == 120
        url = body["url"]
        file_resp = client.get(url, headers={"Origin": _ORIGIN})
        assert file_resp.status_code == 200
        assert file_resp.headers["content-type"].startswith("audio/wav")

        client.app.state.clock = FixedClock(datetime(2026, 6, 1, 12, 2, 1, tzinfo=UTC))
        expired = client.get(url, headers={"Origin": _ORIGIN})
        assert expired.status_code == 401


def test_local_audio_file_route_404(upload_client) -> None:
    client, token, _factory = upload_client
    session_id = _active_session(client, token)
    resp = _upload(client, token, session_id, _wav_bytes())
    turn_id = int(resp.json()["id"])
    missing = client.get(
        f"/api/v1/audio/{turn_id}/file?exp=1&sig=abc",
        headers=_auth_headers(token),
    )
    assert missing.status_code == 404
