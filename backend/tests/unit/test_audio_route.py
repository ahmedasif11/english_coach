from __future__ import annotations

from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.orm import Session, sessionmaker

from backend.core.config import load_settings
from backend.main import create_app
from backend.storage.db import create_engine_for_settings, run_migrations
from backend.storage.models import Session as SessionRow
from backend.storage.models import Turn
from backend.storage.temp_audio import learner_temp_audio_relpath
from backend.tests.unit.test_api_rest import _auth_headers


@pytest.fixture
def voice_client(tmp_path: Path) -> tuple[TestClient, str, sessionmaker[Session]]:
    settings = load_settings().model_copy(
        update={"data_dir": tmp_path, "offline_guard": False}
    )
    run_migrations(settings)
    engine = create_engine_for_settings(settings)
    factory = sessionmaker(bind=engine, autoflush=False, autocommit=False)
    app = create_app(settings)
    token = app.state.api_token
    with TestClient(app, base_url="http://127.0.0.1:8765") as client:
        yield client, token, factory
    engine.dispose()


def test_audio_route_audio_not_retained(voice_client) -> None:
    client, token, factory = voice_client
    settings = client.app.state.settings
    rel = learner_temp_audio_relpath(1, 0)
    abs_path = settings.data_dir / rel
    abs_path.parent.mkdir(parents=True, exist_ok=True)
    abs_path.write_bytes(b"RIFF")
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

    resp = client.get(f"/api/audio/{learner_id}", headers=_auth_headers(token))
    assert resp.status_code == 404
    assert resp.json()["error"]["code"] == "AUDIO_NOT_RETAINED"
    bad_coach = client.get(f"/api/audio/{coach_id}", headers=_auth_headers(token))
    assert bad_coach.status_code == 404
    assert bad_coach.json()["error"]["code"] in ("NOT_FOUND", "AUDIO_NOT_RETAINED")
    no_auth = client.get(f"/api/audio/{learner_id}")
    assert no_auth.status_code == 401