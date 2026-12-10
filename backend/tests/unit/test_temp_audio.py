from __future__ import annotations

import asyncio
import json
import zipfile
from datetime import UTC, datetime, timedelta
from pathlib import Path

from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.orm import Session, sessionmaker

from backend.core.clock import FixedClock
from backend.core.config import Settings, load_settings
from backend.jobs.runner import JobRunner
from backend.main import create_app
from backend.storage.db import create_engine_for_settings, run_migrations
from backend.storage.export import build_export_zip
from backend.storage.local_user import ensure_local_user_and_profile
from backend.storage.models import Job, Turn
from backend.storage.models import Session as SessionRow
from backend.storage.temp_audio import (
    delete_session_temp_audio,
    learner_temp_audio_relpath,
    sweep_temp_audio,
)
from backend.tests.unit.test_api_rest import _auth_headers

_REPO_API = "http://127.0.0.1:8765"


def _wav_bytes() -> bytes:
    return b"RIFF" + b"\x00" * 40


def _settings(tmp_path: Path) -> Settings:
    return load_settings().model_copy(update={"data_dir": tmp_path, "offline_guard": False})


def _factory(settings: Settings) -> sessionmaker[Session]:
    run_migrations(settings)
    engine = create_engine_for_settings(settings)
    return sessionmaker(bind=engine, autoflush=False)


def _seed_session(factory: sessionmaker[Session], *, status: str = "analyzing") -> int:
    with factory() as db:
        row = SessionRow(mode="conversation", status=status)
        db.add(row)
        db.commit()
        return int(row.id)


def _seed_turn(
    factory: sessionmaker[Session],
    session_id: int,
    *,
    audio_path: str | None,
    idx: int = 0,
) -> int:
    with factory() as db:
        turn = Turn(
            session_id=session_id,
            idx=idx,
            speaker="learner",
            audio_path=audio_path,
            text_display="hello",
        )
        db.add(turn)
        db.commit()
        db.refresh(turn)
        return int(turn.id)


def test_delete_session_temp_audio_nulls_paths(tmp_path: Path) -> None:
    settings = _settings(tmp_path)
    factory = _factory(settings)
    sid = _seed_session(factory)
    rel = learner_temp_audio_relpath(sid, 0)
    path = tmp_path / rel
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(_wav_bytes())
    _seed_turn(factory, sid, audio_path=rel)

    removed = delete_session_temp_audio(factory, tmp_path, sid)
    assert removed == 1
    assert not path.is_file()
    with factory() as db:
        turn = db.scalars(select(Turn).where(Turn.session_id == sid)).one()
        assert turn.audio_path is None


def test_sweep_ttl_and_legacy_archives(tmp_path: Path) -> None:
    settings = _settings(tmp_path)
    factory = _factory(settings)
    clock = FixedClock(datetime(2026, 6, 15, 12, 0, 0, tzinfo=UTC))
    now = clock.now()

    old_sid = _seed_session(factory, status="analyzed")
    legacy_rel = f"audio/{old_sid}/0.wav"
    legacy_path = tmp_path / legacy_rel
    legacy_path.parent.mkdir(parents=True, exist_ok=True)
    legacy_path.write_bytes(_wav_bytes())
    _seed_turn(factory, old_sid, audio_path=legacy_rel)

    recent_sid = _seed_session(factory, status="analyzed")
    tmp_rel = learner_temp_audio_relpath(recent_sid, 0)
    tmp_path_file = tmp_path / tmp_rel
    tmp_path_file.parent.mkdir(parents=True, exist_ok=True)
    tmp_path_file.write_bytes(_wav_bytes())
    _seed_turn(factory, recent_sid, audio_path=tmp_rel)

    old_mtime = (now - timedelta(days=2)).timestamp()
    import os

    os.utime(tmp_path_file, (old_mtime, old_mtime))

    removed = sweep_temp_audio(factory, tmp_path, 86400, now)
    assert removed >= 2
    assert not legacy_path.is_file()
    assert not tmp_path_file.is_file()


def test_sweep_skips_session_with_running_job(tmp_path: Path) -> None:
    settings = _settings(tmp_path)
    factory = _factory(settings)
    clock = FixedClock(datetime(2026, 6, 15, 12, 0, 0, tzinfo=UTC))
    now = clock.now()
    sid = _seed_session(factory)
    rel = learner_temp_audio_relpath(sid, 0)
    path = tmp_path / rel
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(_wav_bytes())
    _seed_turn(factory, sid, audio_path=rel)

    with factory() as db:
        db.add(
            Job(
                type="analyze_session",
                payload_json=json.dumps({"session_id": sid}),
                status="running",
                attempts=1,
                created_at=now.isoformat().replace("+00:00", "Z"),
            )
        )
        db.commit()

    import os

    old_mtime = (now - timedelta(days=2)).timestamp()
    os.utime(path, (old_mtime, old_mtime))

    removed = sweep_temp_audio(factory, tmp_path, 86400, now)
    assert removed == 0
    assert path.is_file()


def test_export_zip_has_no_audio_members(tmp_path: Path) -> None:
    settings = _settings(tmp_path)
    factory = _factory(settings)
    sid = _seed_session(factory, status="analyzed")
    rel = learner_temp_audio_relpath(sid, 0)
    (tmp_path / rel).parent.mkdir(parents=True, exist_ok=True)
    (tmp_path / rel).write_bytes(_wav_bytes())
    _seed_turn(factory, sid, audio_path=rel)

    clock = FixedClock(datetime(2026, 6, 1, 12, 0, 0, tzinfo=UTC))
    with factory() as db:
        user_id, _ = ensure_local_user_and_profile(db, clock)
        db.commit()
    zip_path, _, _ = build_export_zip(factory, tmp_path, user_id=user_id, now=clock.now())
    with zipfile.ZipFile(zip_path) as zf:
        names = zf.namelist()
    assert names == ["data.json"]
    payload = json.loads(zipfile.ZipFile(zip_path).read("data.json"))
    assert "audio_files_missing" not in payload


def test_audio_route_returns_audio_not_retained(tmp_path: Path) -> None:
    settings = _settings(tmp_path)
    run_migrations(settings)
    engine = create_engine_for_settings(settings)
    factory = sessionmaker(bind=engine, autoflush=False)
    app = create_app(settings)
    token = app.state.api_token
    sid = _seed_session(factory)
    rel = learner_temp_audio_relpath(sid, 0)
    (tmp_path / rel).parent.mkdir(parents=True, exist_ok=True)
    (tmp_path / rel).write_bytes(_wav_bytes())
    tid = _seed_turn(factory, sid, audio_path=rel)

    with TestClient(app, base_url=_REPO_API) as client:
        resp = client.get(f"/api/v1/audio/{tid}", headers=_auth_headers(token))
        assert resp.status_code == 404
        assert resp.json()["error"]["code"] == "AUDIO_NOT_RETAINED"
    engine.dispose()


def _session_with_audio(factory: sessionmaker[Session], data_dir: Path) -> tuple[int, Path]:
    sid = _seed_session(factory)
    rel = learner_temp_audio_relpath(sid, 0)
    path = data_dir / rel
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(_wav_bytes())
    _seed_turn(factory, sid, audio_path=rel)
    return sid, path


def test_job_done_deletes_session_audio(tmp_path: Path) -> None:
    settings = _settings(tmp_path)
    factory = _factory(settings)
    clock = FixedClock(datetime(2026, 6, 1, 12, 0, 0, tzinfo=UTC))
    sid, path = _session_with_audio(factory, tmp_path)

    async def _run() -> None:
        runner = JobRunner(factory, clock=clock)
        from backend.storage.temp_audio import make_session_audio_cleanup

        runner.set_session_audio_cleanup(make_session_audio_cleanup(factory, tmp_path))

        async def _noop(_ctx: object) -> None:
            return

        runner.register("analyze_session", _noop)
        await runner.start()
        job_id = runner.enqueue("analyze_session", {"session_id": sid})
        while runner.get(job_id).status != "done":
            await asyncio.sleep(0.02)
        await runner.stop()

    asyncio.run(_run())
    assert not path.is_file()


def test_job_cancelled_deletes_session_audio(tmp_path: Path) -> None:
    settings = _settings(tmp_path)
    factory = _factory(settings)
    clock = FixedClock(datetime(2026, 6, 1, 12, 0, 0, tzinfo=UTC))
    sid, path = _session_with_audio(factory, tmp_path)

    async def _run() -> None:
        runner = JobRunner(factory, clock=clock)
        from backend.storage.temp_audio import make_session_audio_cleanup

        runner.set_session_audio_cleanup(make_session_audio_cleanup(factory, tmp_path))

        async def _slow(_ctx: object) -> None:
            await asyncio.sleep(30)

        runner.register("analyze_session", _slow)
        await runner.start()
        job_id = runner.enqueue("analyze_session", {"session_id": sid})
        runner.cancel(job_id)
        while runner.get(job_id).status != "cancelled":
            await asyncio.sleep(0.02)
        await runner.stop()

    asyncio.run(_run())
    assert not path.is_file()


def test_job_failed_deletes_session_audio(tmp_path: Path) -> None:
    settings = _settings(tmp_path)
    factory = _factory(settings)
    clock = FixedClock(datetime(2026, 6, 1, 12, 0, 0, tzinfo=UTC))
    sid, path = _session_with_audio(factory, tmp_path)

    async def _run() -> None:
        runner = JobRunner(factory, clock=clock)
        from backend.storage.temp_audio import make_session_audio_cleanup

        runner.set_session_audio_cleanup(make_session_audio_cleanup(factory, tmp_path))

        async def _boom(_ctx: object) -> None:
            msg = "boom"
            raise RuntimeError(msg)

        runner.register("analyze_session", _boom)
        await runner.start()
        job_id = runner.enqueue("analyze_session", {"session_id": sid})
        while runner.get(job_id).status != "failed":
            await asyncio.sleep(0.05)
        await runner.stop()

    asyncio.run(_run())
    assert not path.is_file()