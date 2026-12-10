from __future__ import annotations

import io
import json
import re
import zipfile
from datetime import UTC, datetime, timedelta
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import func, select
from sqlalchemy.orm import Session as OrmSession
from sqlalchemy.orm import sessionmaker

from backend.api.live_slot import acquire_live_slot_sync, release_live_slot_sync
from backend.api.rest import _delete_session_sync
from backend.core.clock import FixedClock
from backend.core.config import Settings, load_settings
from backend.learner.concepts import load_concepts, sync_concepts
from backend.learner.schemas import AddFactInput
from backend.learner.service import LearnerService
from backend.main import create_app
from backend.storage.blobs import MemoryBlobStore
from backend.storage.db import create_engine_for_settings, run_migrations
from backend.storage.models import (
    Concept,
    Dispute,
    Job,
    Observation,
    Profile,
    ProfileFact,
    Review,
    Session,
    Turn,
    User,
)
from backend.storage.retention import sweep_audio

_REPO_ROOT = Path(__file__).resolve().parents[3]
_BACKEND_ROOT = _REPO_ROOT / "backend"
_API_BASE = "http://127.0.0.1:8765"

_FORBIDDEN_PATTERNS = (
    re.compile(r"\bObservation\s*\("),
    re.compile(r"\bDispute\s*\("),
    re.compile(r"\bProfileFact\s*\("),
    re.compile(r"\bupdate\s*\(\s*Observation\b"),
    re.compile(r"\bupdate\s*\(\s*ProfileFact\b"),
    re.compile(r"\bdelete\s*\(\s*Observation\b"),
    re.compile(r"\bdelete\s*\(\s*Dispute\b"),
    re.compile(r"\bdelete\s*\(\s*ProfileFact\b"),
)

_ALLOWED_PREFIXES = (
    _BACKEND_ROOT / "learner",
    _BACKEND_ROOT / "storage",
)
_TESTS_DIR = _BACKEND_ROOT / "tests"


def _test_settings(**updates: object) -> Settings:
    base = load_settings()
    return base.model_copy(update=updates)


def _auth_headers(token: str) -> dict[str, str]:
    return {"X-Coach-Token": token, "Origin": "http://127.0.0.1:8765"}


def _app(**settings_updates: object) -> tuple[object, str, Settings]:
    settings = _test_settings(offline_guard=False, **settings_updates)
    app = create_app(settings)
    token = app.state.api_token
    return app, token, settings


def _session_factory(settings: Settings) -> sessionmaker:
    run_migrations(settings)
    engine = create_engine_for_settings(settings)
    factory = sessionmaker(bind=engine, autoflush=False)
    with factory() as db:
        sync_concepts(db, load_concepts())
    return factory


def _learner_for_factory(factory: sessionmaker) -> LearnerService:
    clock = FixedClock(datetime(2026, 6, 1, 12, 0, 0, tzinfo=UTC))
    return LearnerService(factory, clock)


def _seed_session(
    factory: sessionmaker,
    *,
    status: str = "analyzed",
    ended_at: str = "2026-06-01T12:00:00Z",
) -> int:
    with factory() as db:
        row = Session(
            mode="conversation",
            status=status,
            started_at="2026-06-01T11:00:00Z",
            ended_at=ended_at,
        )
        db.add(row)
        db.commit()
        db.refresh(row)
        return int(row.id)


def _seed_turn(
    factory: sessionmaker,
    session_id: int,
    *,
    idx: int = 0,
    speaker: str = "learner",
    audio_path: str | None = None,
) -> int:
    with factory() as db:
        row = Turn(
            session_id=session_id,
            idx=idx,
            speaker=speaker,
            text_display="hello",
            audio_path=audio_path,
        )
        db.add(row)
        db.commit()
        db.refresh(row)
        return int(row.id)


def _seed_observation(factory: sessionmaker, session_id: int, turn_id: int) -> int:
    with factory() as db:
        row = Observation(
            concept_id="gram.verb.past_simple",
            kind="error",
            context="conversation",
            scaffold="S0",
            status="suspected",
            confidence=0.9,
            session_id=session_id,
            turn_id=turn_id,
            detector="gec",
            detail_json='{"x":1}',
        )
        db.add(row)
        db.commit()
        db.refresh(row)
        obs_id = int(row.id)
        db.add(Dispute(observation_id=obs_id, reason="other", ts="2026-06-01T12:00:00Z"))
        db.commit()
        return obs_id


def _seed_review(factory: sessionmaker, session_id: int) -> None:
    with factory() as db:
        db.add(
            Review(
                session_id=session_id,
                content_json='{"summary":"ok"}',
                generated_at="2026-06-01T12:05:00Z",
            )
        )
        db.commit()


def _wav_bytes() -> bytes:
    # minimal non-empty payload for export byte equality
    return b"RIFF....WAVEfmt "


def test_single_writer_scan_includes_delete_mutations() -> None:
    violations: list[str] = []
    for py_file in _BACKEND_ROOT.rglob("*.py"):
        try:
            py_file.relative_to(_TESTS_DIR)
            continue
        except ValueError:
            pass
        allowed = False
        for prefix in _ALLOWED_PREFIXES:
            try:
                py_file.relative_to(prefix)
                allowed = True
                break
            except ValueError:
                continue
        if allowed:
            continue
        text = py_file.read_text(encoding="utf-8")
        for pattern in _FORBIDDEN_PATTERNS:
            if pattern.search(text):
                rel = py_file.relative_to(_REPO_ROOT)
                violations.append(f"{rel}: {pattern.pattern}")
    assert violations == []


def test_export_zip_contents_and_prunes_old() -> None:
    app, token, settings = _app()
    factory = _session_factory(settings)
    sid = _seed_session(factory)
    rel_audio = f"tmp/audio/{sid}/0.wav"
    audio_file = settings.data_dir / rel_audio
    audio_file.parent.mkdir(parents=True, exist_ok=True)
    audio_file.write_bytes(_wav_bytes())
    tid = _seed_turn(factory, sid, audio_path=rel_audio)
    _seed_observation(factory, sid, tid)
    _seed_review(factory, sid)

    learner = _learner_for_factory(factory)
    live = learner.add_fact(AddFactInput(key="city", value="London", pinned=False))
    learner.delete_fact(live.id)
    tomb = learner.add_fact(AddFactInput(key="kept", value="yes", pinned=True))
    assert tomb.id

    missing_sid = _seed_session(factory, status="analyzed", ended_at="2026-06-02T12:00:00Z")
    _seed_turn(factory, missing_sid, idx=0, audio_path=f"tmp/audio/{missing_sid}/ghost.wav")

    exports = settings.data_dir / "exports"
    exports.mkdir(parents=True, exist_ok=True)
    stale = exports / "english_coach_export_20260101T000000Z.zip"
    stale.write_bytes(b"old")

    h = _auth_headers(token)
    with TestClient(app, base_url=_API_BASE) as client:
        resp = client.get("/api/export", headers=h)
        assert resp.status_code == 200
        assert resp.headers["content-type"].startswith("application/zip")
        zips = list(exports.glob("english_coach_export_*.zip"))
        assert len(zips) == 1
        assert not stale.exists()

        data = json.loads(zipfile.ZipFile(io.BytesIO(resp.content)).read("data.json"))
        assert data["format"] == "english_coach.export.v1"
        assert "audio_files_missing" not in data
        assert any(f["key"] == "kept" for f in data["profile_facts"])
        assert not any(f.get("key") == "city" for f in data["profile_facts"])
        exported = next(s for s in data["sessions"] if s["id"] == sid)
        assert exported["turns"][0]["audio_path"] == rel_audio
        assert exported["review"]["content"]["summary"] == "ok"
        assert zipfile.ZipFile(io.BytesIO(resp.content)).namelist() == ["data.json"]


def test_session_delete_rolls_back_evidence_if_session_row_delete_fails(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    _app_settings = _app()
    _, _token, settings = _app_settings
    factory = _session_factory(settings)
    del_id = _seed_session(factory, status="analyzed")
    tid = _seed_turn(factory, del_id)
    _seed_observation(factory, del_id, tid)
    learner = _learner_for_factory(factory)

    original_delete = OrmSession.delete

    def _delete_fail_on_session_row(self: OrmSession, instance: object) -> None:
        if isinstance(instance, Session) and int(instance.id) == del_id:
            msg = "injected session row delete failure"
            raise RuntimeError(msg)
        original_delete(self, instance)

    monkeypatch.setattr(OrmSession, "delete", _delete_fail_on_session_row)

    with pytest.raises(RuntimeError, match="injected session row delete failure"):
        with factory() as db:
            uid = int(db.get(Session, del_id).user_id)
        _delete_session_sync(
            factory, learner, settings.data_dir, uid, del_id, blobs=MemoryBlobStore()
        )

    with factory() as db:
        assert db.get(Session, del_id) is not None
        assert db.scalars(select(Observation).where(Observation.session_id == del_id)).all()


def test_session_delete_cascade_and_conflict_rules() -> None:
    app, token, settings = _app()
    factory = _session_factory(settings)
    keep_id = _seed_session(factory, status="analyzed")
    _seed_turn(factory, keep_id, idx=0)

    del_id = _seed_session(factory, status="analyzed")
    rel = f"tmp/audio/{del_id}/0.wav"
    (settings.data_dir / rel).parent.mkdir(parents=True, exist_ok=True)
    (settings.data_dir / rel).write_bytes(_wav_bytes())
    tid = _seed_turn(factory, del_id, audio_path=rel)
    _seed_observation(factory, del_id, tid)
    _seed_review(factory, del_id)

    with factory() as db:
        db.add(
            Job(
                type="analyze_session",
                payload_json=json.dumps({"session_id": del_id}),
                status="failed",
                attempts=3,
            )
        )
        db.commit()

    active_id = _seed_session(factory, status="active")

    queued_sid = _seed_session(factory, status="analyzing")

    h = _auth_headers(token)
    with TestClient(app, base_url=_API_BASE) as client:
        with factory() as db:
            db.add(
                Job(
                    type="analyze_session",
                    payload_json=json.dumps({"session_id": queued_sid}),
                    status="running",
                    attempts=1,
                    created_at="2026-06-01T12:00:00Z",
                )
            )
            db.commit()

        assert client.delete("/api/sessions/99999", headers=h).status_code == 404
        assert client.delete(f"/api/sessions/{active_id}", headers=h).status_code == 409
        engine = create_engine_for_settings(settings)
        slot = acquire_live_slot_sync(
            engine,
            user_id=int(app.state.user_id),
            session_id=del_id,
            acquired_at="2026-06-01T12:00:00Z",
        )
        assert slot is not None
        try:
            assert client.delete(f"/api/sessions/{del_id}", headers=h).status_code == 409
        finally:
            release_live_slot_sync(slot, user_id=int(app.state.user_id))
            engine.dispose()
        assert client.delete(f"/api/sessions/{queued_sid}", headers=h).status_code == 409

        assert client.delete(f"/api/sessions/{del_id}", headers=h).status_code == 204

        with factory() as db:
            assert db.get(Session, del_id) is None
            assert db.scalars(select(Turn).where(Turn.session_id == del_id)).all() == []
            assert db.scalars(select(Review).where(Review.session_id == del_id)).all() == []
            assert db.scalar(select(func.count()).select_from(Observation)) == 0
            assert db.scalar(select(func.count()).select_from(Dispute)) == 0
            jobs_for_deleted = [
                j
                for j in db.scalars(select(Job).where(Job.type == "analyze_session")).all()
                if json.loads(j.payload_json or "{}").get("session_id") == del_id
            ]
            assert jobs_for_deleted == []
            assert db.get(Session, keep_id) is not None
        assert not (settings.data_dir / "tmp" / "audio" / str(del_id)).exists()

        stuck_id = _seed_session(factory, status="analyzing")
        with factory() as db:
            db.add(
                Job(
                    type="analyze_session",
                    payload_json=json.dumps({"session_id": stuck_id}),
                    status="failed",
                    attempts=3,
                )
            )
            db.commit()
        assert client.delete(f"/api/sessions/{stuck_id}", headers=h).status_code == 204


def test_delete_all_wipes_personal_and_runner_restarts() -> None:
    app, token, settings = _app()
    factory = _session_factory(settings)
    sid = _seed_session(factory)
    tid = _seed_turn(factory, sid, audio_path=None)
    _seed_observation(factory, sid, tid)
    learner = _learner_for_factory(factory)
    learner.add_fact(AddFactInput(key="k", value="v"))
    audio_dir = settings.data_dir / "tmp" / "audio" / str(sid)
    audio_dir.mkdir(parents=True)
    (audio_dir / "0.wav").write_bytes(_wav_bytes())
    exports = settings.data_dir / "exports"
    exports.mkdir(parents=True)
    (exports / "x.zip").write_bytes(b"z")

    concepts_before = 0
    with factory() as db:
        concepts_before = db.scalar(select(func.count()).select_from(Concept)) or 0

    h = _auth_headers(token)
    with TestClient(app, base_url=_API_BASE) as client:
        engine = create_engine_for_settings(settings)
        slot = acquire_live_slot_sync(
            engine,
            user_id=int(app.state.user_id),
            session_id=sid,
            acquired_at="2026-06-01T12:00:00Z",
        )
        assert slot is not None
        try:
            blocked = client.request("DELETE", "/api/data", headers=h, json={"confirm": "DELETE"})
            assert blocked.status_code == 409
        finally:
            release_live_slot_sync(slot, user_id=int(app.state.user_id))
            engine.dispose()

        resp = client.request("DELETE", "/api/data", headers=h, json={"confirm": "DELETE"})
        assert resp.status_code == 204

        with factory() as db:
            assert db.scalar(select(func.count()).select_from(Session)) == 0
            assert db.scalar(select(func.count()).select_from(ProfileFact)) == 0
            assert db.scalar(select(func.count()).select_from(Observation)) == 0
            assert db.scalar(select(func.count()).select_from(Profile)) == 1
            assert db.scalar(select(func.count()).select_from(User)) == 1
            concepts_after = db.scalar(select(func.count()).select_from(Concept)) or 0
            assert concepts_after == concepts_before
        assert not any((settings.data_dir / "tmp" / "audio").iterdir())
        assert list(exports.iterdir()) == []

        import time

        runner = app.state.job_runner
        job_id = runner.enqueue(
            "analyze_session",
            {"session_id": 99_999, "stages": {}, "progress": 0.0},
        )
        deadline = time.time() + 8.0
        status = "queued"
        while time.time() < deadline:
            view = client.get(f"/api/jobs/{job_id}", headers=h)
            status = view.json()["status"]
            if status in ("done", "failed"):
                break
            time.sleep(0.05)
        assert status in ("done", "failed")


def test_retention_sweep_rules(tmp_path: Path) -> None:
    settings = _test_settings(data_dir=tmp_path)
    run_migrations(settings)
    engine = create_engine_for_settings(settings)
    factory = sessionmaker(bind=engine, autoflush=False)
    clock = FixedClock(datetime(2026, 6, 15, 12, 0, 0, tzinfo=UTC))
    now = clock.now()

    legacy_sid = _seed_session(factory)
    legacy_rel = f"audio/{legacy_sid}/0.wav"
    legacy_path = settings.data_dir / legacy_rel
    legacy_path.parent.mkdir(parents=True, exist_ok=True)
    legacy_path.write_bytes(_wav_bytes())
    _seed_turn(factory, legacy_sid, audio_path=legacy_rel)

    fresh_sid = _seed_session(factory)
    fresh_rel = f"tmp/audio/{fresh_sid}/0.wav"
    fresh_path = settings.data_dir / fresh_rel
    fresh_path.parent.mkdir(parents=True, exist_ok=True)
    fresh_path.write_bytes(_wav_bytes())
    _seed_turn(factory, fresh_sid, audio_path=fresh_rel)

    removed_first = sweep_audio(factory, settings.data_dir, 86400, now)
    assert removed_first >= 1
    assert not legacy_path.is_file()

    import os

    old_mtime = (now - timedelta(days=2)).timestamp()
    os.utime(fresh_path, (old_mtime, old_mtime))
    removed_old = sweep_audio(factory, settings.data_dir, 86400, now)
    assert removed_old >= 1
    assert not fresh_path.is_file()
    engine.dispose()
