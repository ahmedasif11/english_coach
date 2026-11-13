from __future__ import annotations

import wave
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.orm import Session, sessionmaker

from backend.app.core.config import load_settings
from backend.app.main import create_app
from backend.app.storage.db import create_engine_for_path, database_path, run_migrations
from backend.app.storage.models import Session as SessionRow
from backend.app.storage.models import Turn
from backend.tests.unit.test_api_rest import _auth_headers


@pytest.fixture
def voice_client(tmp_path: Path) -> tuple[TestClient, str, sessionmaker[Session]]:
    settings = load_settings().model_copy(
        update={"data_dir": tmp_path, "offline_guard": False}
    )
    run_migrations(settings)
    engine = create_engine_for_path(database_path(settings))
    factory = sessionmaker(bind=engine, autoflush=False, autocommit=False)
    app = create_app(settings)
    token = app.state.api_token
    with TestClient(app, base_url="http://127.0.0.1:8765") as client:
        yield client, token, factory
    engine.dispose()


def _write_wav(path: Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with wave.open(str(path), "wb") as wf:
        wf.setnchannels(1)
        wf.setsampwidth(2)
        wf.setframerate(16_000)
        wf.writeframes(b"\x00\x00" * 160)


def test_audio_route_happy_and_404(voice_client) -> None:
    client, token, factory = voice_client
    settings = client.app.state.settings
    rel = "audio/turn1.wav"
    abs_path = settings.data_dir / rel
    _write_wav(abs_path)
    with factory() as db:
        sess = SessionRow(mode="conversation", status="active")
        db.add(sess)
        db.flush()
        db.add(Turn(session_id=sess.id, idx=0, speaker="learner", audio_path=rel))
        db.add(Turn(session_id=sess.id, idx=1, speaker="coach", audio_path=rel))
        db.flush()
        coach_id = db.scalars(select(Turn).where(Turn.speaker == "coach")).one().id
        learner_id = db.scalars(select(Turn).where(Turn.speaker == "learner")).one().id
        db.commit()

    ok = client.get(f"/api/audio/{learner_id}", headers=_auth_headers(token))
    assert ok.status_code == 200
    assert ok.headers["content-type"].startswith("audio/wav")
    bad_coach = client.get(f"/api/audio/{coach_id}", headers=_auth_headers(token))
    assert bad_coach.status_code == 404
    no_auth = client.get(f"/api/audio/{learner_id}")
    assert no_auth.status_code == 401

    ranged = client.get(
        f"/api/audio/{learner_id}",
        headers={**_auth_headers(token), "Range": "bytes=0-10"},
    )
    assert ranged.status_code == 206
    assert "content-range" in ranged.headers

    with factory() as db:
        t = db.get(Turn, learner_id)
        assert t is not None
        t.audio_path = "../app.sqlite"
        db.commit()
    assert client.get(f"/api/audio/{learner_id}", headers=_auth_headers(token)).status_code == 404

    with factory() as db:
        t = db.get(Turn, learner_id)
        assert t is not None
        t.audio_path = "audio/missing.wav"
        db.commit()
    assert client.get(f"/api/audio/{learner_id}", headers=_auth_headers(token)).status_code == 404
