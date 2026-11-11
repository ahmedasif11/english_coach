from __future__ import annotations

import pytest
from sqlalchemy import inspect, select, text
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session as OrmSession
from sqlalchemy.orm import sessionmaker

from backend.app.core.config import Settings, load_settings
from backend.app.storage.db import create_engine_for_path, database_path, run_migrations
from backend.app.storage.models import Base, Concept, Observation, Turn
from backend.app.storage.models import Session as SessionRow


@pytest.fixture
def storage_settings() -> Settings:
    return load_settings()


@pytest.fixture
def migrated_engine(storage_settings: Settings):
    run_migrations(storage_settings)
    engine = create_engine_for_path(database_path(storage_settings))
    yield engine
    engine.dispose()


def test_sqlite_pragmas_wal_and_foreign_keys(migrated_engine) -> None:
    with migrated_engine.connect() as conn:
        journal = conn.execute(text("PRAGMA journal_mode")).scalar()
        foreign_keys = conn.execute(text("PRAGMA foreign_keys")).scalar()
    assert str(journal).lower() == "wal"
    assert foreign_keys == 1


def test_orm_metadata_matches_migrated_schema(migrated_engine) -> None:
    inspector = inspect(migrated_engine)
    for table_name in Base.metadata.tables:
        assert inspector.has_table(table_name)
        db_columns = {col["name"] for col in inspector.get_columns(table_name)}
        model_columns = {col.name for col in Base.metadata.tables[table_name].columns}
        assert db_columns == model_columns


def test_session_turn_round_trip(migrated_engine) -> None:
    factory = sessionmaker(bind=migrated_engine, autoflush=False)
    with factory() as db:
        row = SessionRow(mode="conversation", status="active", started_at="2026-01-01T00:00:00Z")
        db.add(row)
        db.flush()
        turn = Turn(
            session_id=row.id,
            idx=0,
            speaker="learner",
            text_display="Hello there",
        )
        db.add(turn)
        db.commit()
        session_id = row.id

    with factory() as db:
        loaded = db.get(SessionRow, session_id)
        assert loaded is not None
        assert loaded.status == "active"
        turns = db.scalars(select(Turn).where(Turn.session_id == session_id)).all()
        assert len(turns) == 1
        assert turns[0].text_display == "Hello there"


def test_observation_rejects_unknown_concept(migrated_engine) -> None:
    factory = sessionmaker(bind=migrated_engine, autoflush=False)
    with factory() as db, pytest.raises(IntegrityError):
        db.add(
            Observation(
                concept_id="missing-concept",
                kind="error",
                context="conversation",
                scaffold="S2",
                status="suspected",
            )
        )
        db.commit()


def test_turn_cascade_delete(migrated_engine) -> None:
    factory = sessionmaker(bind=migrated_engine, autoflush=False)
    with factory() as db:
        row = SessionRow(mode="conversation", status="active")
        db.add(row)
        db.flush()
        db.add(Turn(session_id=row.id, idx=0, speaker="coach", text_display="Hi"))
        db.commit()
        session_id = row.id

    with factory() as db:
        db.delete(db.get(SessionRow, session_id))
        db.commit()
        turns_left = db.scalars(select(Turn).where(Turn.session_id == session_id)).all()
        assert turns_left == []


def _fts5_available(conn) -> bool:
    rows = conn.execute(text("PRAGMA compile_options")).fetchall()
    return any("ENABLE_FTS5" in row[0] for row in rows)


def test_turn_fts_created_when_available(migrated_engine) -> None:
    with migrated_engine.connect() as conn:
        if not _fts5_available(conn):
            pytest.skip("SQLite without FTS5")
        assert inspect(migrated_engine).has_table("turn_fts")


def test_concept_observation_round_trip(migrated_engine) -> None:
    factory: sessionmaker[OrmSession] = sessionmaker(bind=migrated_engine, autoflush=False)
    with factory() as db:
        db.add(Concept(id="art-001", title="Articles", domain="grammar"))
        db.flush()
        db.add(
            Observation(
                concept_id="art-001",
                kind="correct_use",
                context="conversation",
                scaffold="S1",
                status="confirmed",
                confidence=0.9,
            )
        )
        db.commit()

    with factory() as db:
        obs = db.scalars(select(Observation).where(Observation.concept_id == "art-001")).one()
        assert obs.kind == "correct_use"
        assert obs.status == "confirmed"
