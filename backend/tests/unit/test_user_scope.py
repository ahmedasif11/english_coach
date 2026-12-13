from __future__ import annotations

import json
import zipfile
from datetime import UTC, datetime, timedelta
from pathlib import Path

from alembic import command
from alembic.config import Config
from sqlalchemy import select, text
from sqlalchemy.orm import Session, sessionmaker

from backend.api.rest import _delete_session_sync
from backend.core.clock import FixedClock
from backend.core.config import Settings, load_settings
from backend.learner.concepts import load_concepts, sync_concepts
from backend.learner.service import LearnerService
from backend.storage.blobs import MemoryBlobStore
from backend.storage.db import alembic_sqlalchemy_url, create_engine_for_settings, run_migrations
from backend.storage.export import build_export_zip
from backend.storage.models import Observation, Profile, ProfileFact, Turn, User
from backend.storage.models import Session as SessionRow
from backend.storage.retention import sweep_audio
from backend.tests.conftest import schema_database_url

_REPO_ROOT = Path(__file__).resolve().parents[3]


def _factory(settings: Settings) -> sessionmaker[Session]:
    run_migrations(settings)
    engine = create_engine_for_settings(settings)
    factory = sessionmaker(bind=engine, autoflush=False)
    with factory() as db:
        sync_concepts(db, load_concepts())
    return factory


def _insert_user(db: Session, *, ts: str) -> int:
    row = User(created_at=ts)
    db.add(row)
    db.flush()
    return int(row.id)


def _analyzed_session(
    db: Session,
    *,
    user_id: int,
    started_at: str,
    ended_at: str,
) -> int:
    row = SessionRow(
        user_id=user_id,
        mode="conversation",
        status="analyzed",
        started_at=started_at,
        ended_at=ended_at,
    )
    db.add(row)
    db.flush()
    return int(row.id)


def test_migration_002_profile_survives_003(_isolated_postgres_schema: str) -> None:
    """DB at revision 002 keeps the legacy profile row after 003, owned by the migration user."""
    url = schema_database_url(_isolated_postgres_schema)
    cfg = Config(str(_REPO_ROOT / "alembic.ini"))
    cfg.set_main_option("sqlalchemy.url", alembic_sqlalchemy_url(url))
    command.upgrade(cfg, "002")

    legacy_name = "Legacy Learner"
    engine = create_engine_for_settings(Settings(database_url=url, data_dir=Path("/tmp")))
    factory = sessionmaker(bind=engine, autoflush=False)
    with factory() as db:
        db.execute(
            text(
                "INSERT INTO profile (id, display_name, created_at) "
                "VALUES (1, :name, '2020-01-01T00:00:00Z')"
            ),
            {"name": legacy_name},
        )
        db.commit()

    command.upgrade(cfg, "003")

    with factory() as db:
        profile = db.get(Profile, 1)
        assert profile is not None
        assert profile.display_name == legacy_name
        assert profile.user_id is not None
        owner_id = db.scalar(select(User.id).where(User.id == profile.user_id))
        assert owner_id is not None
    engine.dispose()


def test_recurrence_promotion_ignores_other_user(
    _isolated_postgres_schema: str, tmp_path: Path
) -> None:
    settings = load_settings().model_copy(update={"data_dir": tmp_path / "data"})
    factory = _factory(settings)
    clock = FixedClock(datetime(2026, 6, 1, tzinfo=UTC))
    learner = LearnerService(factory, clock)

    with factory() as db:
        user_a = _insert_user(db, ts="2026-01-01T00:00:00Z")
        user_b = _insert_user(db, ts="2026-01-02T00:00:00Z")
        older_b = _analyzed_session(
            db,
            user_id=user_b,
            started_at="2026-01-01T00:00:00Z",
            ended_at="2026-01-01T01:00:00Z",
        )
        cur_a = SessionRow(
            user_id=user_a,
            status="analyzing",
            started_at="2026-02-01T00:00:00Z",
        )
        db.add(cur_a)
        db.flush()
        db.add(Turn(session_id=older_b, idx=0, speaker="learner", text_display="b1"))
        db.add(Turn(session_id=older_b, idx=1, speaker="learner", text_display="b2"))
        db.add(Turn(session_id=cur_a.id, idx=0, speaker="learner", text_display="a1"))
        db.flush()
        turns_b = {
            t.idx: t.id
            for t in db.scalars(select(Turn).where(Turn.session_id == older_b)).all()
        }
        turn_a = db.scalars(select(Turn).where(Turn.session_id == cur_a.id)).one()
        detail = json.dumps(
            {"demoted_by": ["votes"], "category_id": "R:VERB:TENSE", "history": []}
        )
        for tid in (turns_b[0], turns_b[1]):
            db.add(
                Observation(
                    user_id=user_b,
                    concept_id="gram.verb.tense",
                    kind="error",
                    context="conversation",
                    scaffold="S0",
                    status="suspected",
                    session_id=older_b,
                    turn_id=tid,
                    detail_json=detail,
                    detector="gec.corrector_vote",
                )
            )
        db.add(
            Observation(
                user_id=user_a,
                concept_id="gram.verb.tense",
                kind="error",
                context="conversation",
                scaffold="S0",
                status="suspected",
                session_id=cur_a.id,
                turn_id=turn_a.id,
                detail_json=detail,
                detector="gec.corrector_vote",
            )
        )
        db.commit()
        sid_a = cur_a.id

    result = learner.promote_or_demote(sid_a)
    assert result.promoted_ids == []


def test_export_and_delete_scoped_by_user(_isolated_postgres_schema: str, tmp_path: Path) -> None:
    settings = load_settings().model_copy(update={"data_dir": tmp_path / "data"})
    settings.data_dir.mkdir(parents=True, exist_ok=True)
    factory = _factory(settings)
    clock = FixedClock(datetime(2026, 6, 1, tzinfo=UTC))

    with factory() as db:
        user_a = _insert_user(db, ts="2026-01-01T00:00:00Z")
        user_b = _insert_user(db, ts="2026-01-02T00:00:00Z")
        sess_a = SessionRow(
            user_id=user_a,
            mode="conversation",
            status="analyzed",
            started_at="2026-03-01T00:00:00Z",
        )
        sess_b = SessionRow(
            user_id=user_b,
            mode="conversation",
            status="analyzed",
            started_at="2026-03-02T00:00:00Z",
        )
        db.add_all([sess_a, sess_b])
        db.flush()
        db.add(ProfileFact(user_id=user_a, key="a", value="only-a", deleted=0))
        db.add(ProfileFact(user_id=user_b, key="b", value="only-b", deleted=0))
        db.commit()
        sid_a = int(sess_a.id)
        sid_b = int(sess_b.id)

    zip_path, count, _size = build_export_zip(
        factory,
        settings.data_dir,
        user_id=user_a,
        now=clock.now(),
    )
    assert count == 1
    with zipfile.ZipFile(zip_path) as zf:
        payload = json.loads(zf.read("data.json"))
    session_ids = {s["id"] for s in payload["sessions"]}
    assert sid_a in session_ids
    assert sid_b not in session_ids
    assert all(f["key"] != "b" for f in payload["profile_facts"])

    learner_a = LearnerService(factory, clock, user_id=user_a)
    _delete_session_sync(
        factory, learner_a, settings.data_dir, user_a, sid_a, blobs=MemoryBlobStore()
    )

    with factory() as db:
        assert db.get(SessionRow, sid_a) is None
        assert db.get(SessionRow, sid_b) is not None


def test_retention_sweep_scoped_by_user(_isolated_postgres_schema: str, tmp_path: Path) -> None:
    settings = load_settings().model_copy(update={"data_dir": tmp_path / "data"})
    settings.data_dir.mkdir(parents=True, exist_ok=True)
    factory = _factory(settings)
    clock = FixedClock(datetime(2026, 6, 15, 12, 0, 0, tzinfo=UTC))
    now = clock.now()
    old_ended = (now - timedelta(days=120)).isoformat().replace("+00:00", "Z")

    with factory() as db:
        user_a = _insert_user(db, ts="2026-01-01T00:00:00Z")
        user_b = _insert_user(db, ts="2026-01-02T00:00:00Z")
        sid_a = _analyzed_session(
            db,
            user_id=user_a,
            started_at="2026-01-01T00:00:00Z",
            ended_at=old_ended,
        )
        sid_b = _analyzed_session(
            db,
            user_id=user_b,
            started_at="2026-01-02T00:00:00Z",
            ended_at=old_ended,
        )
        db.commit()

    for sid in (sid_a, sid_b):
        rel = f"tmp/audio/{sid}/0.wav"
        path = settings.data_dir / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(b"RIFF")
        with factory() as db:
            db.add(
                Turn(
                    session_id=sid,
                    idx=0,
                    speaker="learner",
                    text_display="x",
                    audio_path=rel,
                )
            )
            db.commit()

    import os

    for sid in (sid_a, sid_b):
        path = settings.data_dir / f"tmp/audio/{sid}/0.wav"
        old_mtime = (now - timedelta(days=2)).timestamp()
        os.utime(path, (old_mtime, old_mtime))

    removed = sweep_audio(factory, settings.data_dir, 86400, now, user_id=user_a)
    assert removed == 1
    assert not (settings.data_dir / f"tmp/audio/{sid_a}/0.wav").exists()
    assert (settings.data_dir / f"tmp/audio/{sid_b}/0.wav").exists()