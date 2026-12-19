from __future__ import annotations

import json
import zipfile
from datetime import UTC, datetime, timedelta
from pathlib import Path

import pytest
from alembic import command
from alembic.config import Config
from sqlalchemy import func, inspect, select
from sqlalchemy.orm import Session, sessionmaker

from backend.core.clock import FixedClock
from backend.core.config import Settings, load_settings
from backend.learner.concepts import load_concepts, sync_concepts
from backend.learner.schemas import LexiconCandidate, ScenarioResultInput, TimedTalkInput
from backend.learner.service import LearnerService
from backend.learner.vocab_schedule import VocabRating
from backend.storage.db import alembic_sqlalchemy_url, create_engine_for_settings, run_migrations
from backend.storage.export import build_export_zip
from backend.storage.models import (
    LexiconEvent,
    LexiconItem,
    MasteryState,
    ScenarioResult,
    User,
)
from backend.storage.models import Session as SessionRow
from backend.tests.conftest import schema_database_url

_REPO_ROOT = Path(__file__).resolve().parents[3]
_CLOCK = FixedClock(datetime(2026, 6, 1, 12, 0, 0, tzinfo=UTC))


@pytest.fixture
def learner_stack(tmp_path, monkeypatch):
    data = tmp_path / "data"
    data.mkdir()
    monkeypatch.setenv("ENGLISH_COACH_DATA_DIR", str(data))
    settings = load_settings()
    run_migrations(settings)
    engine = create_engine_for_settings(settings)
    factory = sessionmaker(bind=engine, autoflush=False)
    with factory() as db:
        sync_concepts(db, load_concepts())
    service = LearnerService(factory, _CLOCK)
    yield service, factory, settings
    engine.dispose()


def _insert_user(db: Session, *, ts: str) -> int:
    row = User(created_at=ts)
    db.add(row)
    db.flush()
    return int(row.id)


def _candidate(lemma: str) -> LexiconCandidate:
    return LexiconCandidate(lemma=lemma, source="gap")


def test_migration_010_upgrade_downgrade(_isolated_postgres_schema: str) -> None:
    url = schema_database_url(_isolated_postgres_schema)
    cfg = Config(str(_REPO_ROOT / "alembic.ini"))
    cfg.set_main_option("sqlalchemy.url", alembic_sqlalchemy_url(url))
    cfg.set_main_option("script_location", str(_REPO_ROOT / "backend/storage/migrations"))

    command.upgrade(cfg, "head")
    engine = create_engine_for_settings(Settings(database_url=url, offline_guard=False))
    with engine.connect() as conn:
        tables = set(inspect(conn).get_table_names())
    assert "lexicon_item" in tables
    assert "weekly_summary" in tables

    command.downgrade(cfg, "009")
    with engine.connect() as conn:
        after = set(inspect(conn).get_table_names())
    assert "lexicon_item" not in after

    command.upgrade(cfg, "010")
    with engine.connect() as conn:
        ins = inspect(conn)
        cols = {c["name"] for c in ins.get_columns("session")}
        assert "scenario_id" in cols
    engine.dispose()


def test_propose_writes_at_most_eight(learner_stack) -> None:
    service, factory, _ = learner_stack
    with factory() as db:
        user_id = _insert_user(db, ts="2026-06-01T12:00:00Z")
        db.commit()
    lemmas = [f"lemma-{i}" for i in range(12)]
    ids = service.propose_lexicon(user_id, [_candidate(lemma) for lemma in lemmas])
    assert len(ids) == 8
    with factory() as db:
        count = db.scalar(
            select(func.count()).select_from(LexiconItem).where(LexiconItem.user_id == user_id),
        )
        assert count == 8


def test_third_skip_blocks_repropose(learner_stack) -> None:
    service, factory, _ = learner_stack
    with factory() as db:
        user_id = _insert_user(db, ts="2026-06-01T12:00:00Z")
        db.commit()
    ids = service.propose_lexicon(user_id, [_candidate("collocate")])
    item_id = ids[0]
    for _ in range(3):
        service.skip_lexicon(user_id, item_id)
    second = service.propose_lexicon(user_id, [_candidate("collocate")])
    assert second == []
    with factory() as db:
        row = db.get(LexiconItem, item_id)
        assert row is not None
        assert row.status == "skipped"
        assert int(row.skip_count) == 3


def test_keep_idempotent_when_not_proposed(learner_stack) -> None:
    service, factory, _ = learner_stack
    with factory() as db:
        user_id = _insert_user(db, ts="2026-06-01T12:00:00Z")
        db.commit()
    item_id = service.propose_lexicon(user_id, [_candidate("endeavor")])[0]
    kept = service.keep_lexicon(user_id, item_id)
    again = service.keep_lexicon(user_id, item_id)
    assert again.id == kept.id
    assert again.status == "learning"


def test_keep_schedules_fsrs(learner_stack) -> None:
    service, factory, _ = learner_stack
    with factory() as db:
        user_id = _insert_user(db, ts="2026-06-01T12:00:00Z")
        db.commit()
    item_id = service.propose_lexicon(user_id, [_candidate("leverage")])[0]
    kept = service.keep_lexicon(user_id, item_id)
    assert kept.status == "learning"
    assert kept.fsrs_due is not None
    assert kept.fsrs_state is not None


def test_qualifying_use_ignored_for_proposed_and_skipped(learner_stack) -> None:
    service, factory, _ = learner_stack
    with factory() as db:
        user_id = _insert_user(db, ts="2026-06-01T12:00:00Z")
        db.commit()
    proposed_id = service.propose_lexicon(user_id, [_candidate("alpha")])[0]
    service.record_qualifying_use(user_id, proposed_id)
    skipped_id = service.propose_lexicon(user_id, [_candidate("beta")])[0]
    for _ in range(3):
        service.skip_lexicon(user_id, skipped_id)
    service.record_qualifying_use(user_id, skipped_id)
    with factory() as db:
        for item_id, status in ((proposed_id, "proposed"), (skipped_id, "skipped")):
            row = db.get(LexiconItem, item_id)
            assert row is not None
            assert row.status == status
        events = db.scalar(
            select(func.count()).select_from(LexiconEvent).where(LexiconEvent.user_id == user_id),
        )
        assert events == 5  # 2 proposed + 3 skipped events only


def test_qualifying_use_established_not_mastery(learner_stack) -> None:
    service, factory, _ = learner_stack
    with factory() as db:
        user_id = _insert_user(db, ts="2026-06-01T12:00:00Z")
        db.commit()
    item_id = service.propose_lexicon(user_id, [_candidate("stakeholder")])[0]
    service.keep_lexicon(user_id, item_id)
    service.record_qualifying_use(
        user_id,
        item_id,
        ts="2026-06-01T12:00:00Z",
    )
    service.record_qualifying_use(
        user_id,
        item_id,
        ts="2026-06-10T12:00:00Z",
    )
    with factory() as db:
        row = db.get(LexiconItem, item_id)
        assert row is not None
        assert row.status == "established"
        assert row.established_at is not None
        ms_count = db.scalar(
            select(func.count()).select_from(MasteryState).where(MasteryState.user_id == user_id),
        )
        assert ms_count == 0


def test_record_lexicon_review_no_qualifying_use_event(learner_stack) -> None:
    service, factory, _ = learner_stack
    with factory() as db:
        user_id = _insert_user(db, ts="2026-06-01T12:00:00Z")
        db.commit()
    item_id = service.propose_lexicon(user_id, [_candidate("mitigate")])[0]
    service.keep_lexicon(user_id, item_id)
    future = _CLOCK.now() + timedelta(days=1)
    service.due_lexicon(user_id, future)
    service.record_lexicon_review(user_id, item_id, VocabRating.GOOD)
    with factory() as db:
        kinds = list(
            db.scalars(
                select(LexiconEvent.kind).where(LexiconEvent.lexicon_item_id == item_id),
            ).all(),
        )
        assert "qualifying_use" not in kinds
        assert kinds.count("review") == 1


def test_due_lexicon_excludes_proposed(learner_stack) -> None:
    service, factory, _ = learner_stack
    with factory() as db:
        user_id = _insert_user(db, ts="2026-06-01T12:00:00Z")
        db.commit()
    proposed_id = service.propose_lexicon(user_id, [_candidate("pending")])[0]
    kept_id = service.propose_lexicon(user_id, [_candidate("kept")])[0]
    service.keep_lexicon(user_id, kept_id)
    due = service.due_lexicon(user_id, _CLOCK.now() + timedelta(days=365))
    due_ids = {int(r.id) for r in due}
    assert kept_id in due_ids
    assert proposed_id not in due_ids


def test_two_user_isolation_service_export_delete(learner_stack) -> None:
    _, factory, settings = learner_stack
    clock = FixedClock(datetime(2026, 6, 5, 12, 0, 0, tzinfo=UTC))
    service = LearnerService(factory, clock)
    with factory() as db:
        user_a = _insert_user(db, ts="2026-06-01T12:00:00Z")
        user_b = _insert_user(db, ts="2026-06-02T12:00:00Z")
        db.commit()
    a_id = service.propose_lexicon(user_a, [_candidate("user-a-word")])[0]
    service.propose_lexicon(user_b, [_candidate("user-b-word")])

    with factory() as db:
        b_rows = db.scalars(select(LexiconItem).where(LexiconItem.user_id == user_b)).all()
        assert len(b_rows) == 1
        assert int(b_rows[0].id) != a_id

    zip_path, _, _ = build_export_zip(
        factory,
        settings.data_dir,
        user_id=user_a,
        now=clock.now(),
    )
    with zipfile.ZipFile(zip_path) as zf:
        payload = json.loads(zf.read("data.json"))
    lemmas = {row["lemma"] for row in payload["lexicon_item"]}
    assert lemmas == {"user-a-word"}

    with factory() as db:
        service.delete_all_personal(db, user_a)
        db.commit()
        assert (
            db.scalar(
                select(func.count()).select_from(LexiconItem).where(LexiconItem.user_id == user_a),
            )
            == 0
        )
        assert (
            db.scalar(
                select(func.count()).select_from(LexiconItem).where(LexiconItem.user_id == user_b),
            )
            == 1
        )


def test_scenario_timed_talk_weekly_helpers(learner_stack) -> None:
    service, factory, _ = learner_stack
    with factory() as db:
        user_id = _insert_user(db, ts="2026-06-01T12:00:00Z")
        sess = SessionRow(
            user_id=user_id,
            mode="timed_talk",
            scenario_id="scn.meeting",
            status="ended",
            started_at="2026-06-01T12:00:00Z",
        )
        db.add(sess)
        db.flush()
        session_id = int(sess.id)
        db.commit()

    service.replace_scenario_results(
        user_id,
        session_id,
        "scn.meeting",
        [ScenarioResultInput(goal_id="g1", met=1, quote="We shipped it.")],
    )
    talk = service.upsert_timed_talk(
        user_id,
        session_id,
        TimedTalkInput(prompt_id="p1", target_s=90, word_count=120),
    )
    summary = service.upsert_weekly_summary(
        user_id,
        "2026-06-02",
        {"sessions": 2},
        "Two sessions.",
        "template",
    )
    with factory() as db:
        assert db.scalar(select(func.count()).select_from(ScenarioResult)) == 1
        assert talk.prompt_id == "p1"
        assert summary.week_start == "2026-06-02"