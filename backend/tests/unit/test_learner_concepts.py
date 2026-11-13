from __future__ import annotations

from pathlib import Path

import pytest
from sqlalchemy import func, select
from sqlalchemy.orm import sessionmaker

from backend.app.core.config import load_settings
from backend.app.core.errors import ConfigError
from backend.app.learner.concepts import load_concepts, sync_concepts
from backend.app.storage.db import create_engine_for_path, database_path, run_migrations
from backend.app.storage.models import Concept


@pytest.fixture
def concepts_db(tmp_path, monkeypatch):
    data = tmp_path / "data"
    data.mkdir()
    monkeypatch.setenv("ENGLISH_COACH_DATA_DIR", str(data))
    settings = load_settings()
    run_migrations(settings)
    engine = create_engine_for_path(database_path(settings))
    factory = sessionmaker(bind=engine, autoflush=False)
    yield factory
    engine.dispose()


def test_load_concepts_validates_and_counts() -> None:
    entries = load_concepts()
    assert len(entries) == 30
    assert entries[0].id.startswith("gram.")


def test_load_concepts_rejects_bad_file(tmp_path: Path) -> None:
    bad = tmp_path / "bad.yaml"
    bad.write_text("- id: bad\n  domain: gram\n  title: X\n", encoding="utf-8")
    with pytest.raises(ConfigError, match="concept id invalid"):
        load_concepts(bad)


def test_sync_concepts_idempotent(concepts_db) -> None:
    entries = load_concepts()
    with concepts_db() as db:
        written_first = sync_concepts(db, entries)
        count_after_first = db.scalar(select(func.count()).select_from(Concept)) or 0
        written_second = sync_concepts(db, entries)
        count_after_second = db.scalar(select(func.count()).select_from(Concept)) or 0
    assert count_after_first == 30
    assert count_after_second == 30
    assert written_first == 30
    assert written_second == 0


def test_sync_concepts_updates_title(concepts_db) -> None:
    entries = load_concepts()
    with concepts_db() as db:
        sync_concepts(db, entries)
    mutated = [e.model_copy() for e in entries]
    mutated[0] = entries[0].model_copy(update={"title": "Past simple (updated)"})
    with concepts_db() as db:
        written = sync_concepts(db, mutated)
        row = db.get(Concept, mutated[0].id)
    assert written == 1
    assert row is not None
    assert row.title == "Past simple (updated)"
