from __future__ import annotations

import pytest
from sqlalchemy import inspect, select, text
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session as OrmSession
from sqlalchemy.orm import sessionmaker

from backend.app.core.config import Settings, load_settings
from backend.app.storage.db import create_engine_for_settings, run_migrations
from backend.app.storage.models import Base, Concept, Observation, Turn
from backend.app.storage.models import Session as SessionRow
from backend.app.storage.search import search_turn_ids


@pytest.fixture
def storage_settings() -> Settings:
    return load_settings()


@pytest.fixture
def migrated_engine(storage_settings: Settings):
    run_migrations(storage_settings)
    engine = create_engine_for_settings(storage_settings)
    yield engine
    engine.dispose()


def test_postgres_foreign_keys_enforced(migrated_engine) -> None:
    factory = sessionmaker(bind=migrated_engine, autoflush=False)
    with factory() as db, pytest.raises(IntegrityError):
        db.add(Turn(session_id=999_999, idx=0, speaker="learner", text_display="orphan"))
        db.commit()


_MIGRATION_ONLY_DB_COLUMNS: dict[str, set[str]] = {
    "turn": {"text_search"},
}


def test_orm_metadata_matches_migrated_schema(migrated_engine) -> None:
    inspector = inspect(migrated_engine)
    for table_name in Base.metadata.tables:
        assert inspector.has_table(table_name)
        db_columns = {col["name"] for col in inspector.get_columns(table_name)}
        db_columns -= _MIGRATION_ONLY_DB_COLUMNS.get(table_name, set())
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


def test_turn_text_search_tsvector(migrated_engine) -> None:
    factory = sessionmaker(bind=migrated_engine, autoflush=False)
    with factory() as db:
        row = SessionRow(mode="conversation", status="active")
        db.add(row)
        db.flush()
        db.add(
            Turn(session_id=row.id, idx=0, speaker="learner", text_display="PostgreSQL full text")
        )
        db.add(
            Turn(session_id=row.id, idx=1, speaker="learner", text_display="unrelated greeting")
        )
        db.commit()

    with factory() as db:
        hits = search_turn_ids(db, "postgresql")
        assert len(hits) == 1
        col = db.execute(
            text(
                "SELECT column_name FROM information_schema.columns "
                "WHERE table_schema = current_schema() AND table_name = 'turn' "
                "AND column_name = 'text_search'"
            )
        ).scalar_one_or_none()
        assert col == "text_search"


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
