from __future__ import annotations

import json
from datetime import UTC, datetime
from pathlib import Path

import pytest
from alembic import command
from alembic.config import Config
from sqlalchemy import func, select
from sqlalchemy.orm import Session, sessionmaker

from backend.core.clock import FixedClock
from backend.core.config import load_settings
from backend.learner.concepts import load_concepts, sync_concepts
from backend.learner.schemas import (
    DetectorUseInput,
    NewObservation,
    ObservationDetail,
    PracticeItemRef,
)
from backend.learner.service import LearnerService
from backend.storage.db import alembic_sqlalchemy_url, create_engine_for_settings, run_migrations
from backend.storage.models import Attempt, MasteryState, Observation, PracticeRun, User
from backend.storage.models import Session as SessionRow

_REPO_ROOT = Path(__file__).resolve().parents[3]
_CONCEPT = "gram.verb.past_simple"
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


def _session_and_run(factory: sessionmaker, user_id: int) -> tuple[int, int]:
    with factory() as db:
        sess = SessionRow(
            user_id=user_id,
            mode="practice",
            status="active",
            started_at="2026-06-01T12:00:00Z",
            concept_id=_CONCEPT,
        )
        db.add(sess)
        db.flush()
        run = PracticeRun(
            user_id=user_id,
            session_id=sess.id,
            concept_id=_CONCEPT,
            card_version="1",
            stage="controlled",
            started_at="2026-06-01T12:00:00Z",
        )
        db.add(run)
        db.commit()
        return int(sess.id), int(run.id)


def test_record_item_outcome_rung_mapping(learner_stack) -> None:
    service, factory, _ = learner_stack
    with factory() as db:
        user_id = _insert_user(db, ts="2026-06-01T12:00:00Z")
        db.commit()
    _, run_id = _session_and_run(factory, user_id)

    item = PracticeItemRef(item_id=42)
    obs_id = service.record_item_outcome(
        user_id,
        run_id,
        item,
        final_rung=2,
        outcome="correct",
        scaffold="S3",
        card_version=1,
        quote="I went home.",
    )
    with factory() as db:
        obs = db.get(Observation, obs_id)
        assert obs is not None
        assert obs.kind == "correct_use"
        assert obs.context == "exercise"
        detail = json.loads(obs.detail_json or "{}")
        assert detail["ladder_rung"] == 2
        assert detail["practice_run_id"] == run_id
        attempt = db.scalars(select(Attempt).where(Attempt.observation_id == obs_id)).first()
        assert attempt is not None
        assert attempt.credit == 0.6

    obs_err = service.record_item_outcome(
        user_id,
        run_id,
        PracticeItemRef(item_id=43),
        final_rung=3,
        outcome="incorrect",
        scaffold="S2",
        card_version=1,
        quote="I goed home.",
    )
    with factory() as db:
        err = db.get(Observation, obs_err)
        assert err is not None
        assert err.kind == "error"


def test_recompute_persists_mastery_state(learner_stack) -> None:
    service, factory, _ = learner_stack
    with factory() as db:
        user_id = _insert_user(db, ts="2026-06-01T12:00:00Z")
        db.commit()
    sess_id, _ = _session_and_run(factory, user_id)
    service.add_observations(
        [
            NewObservation(
                concept_id=_CONCEPT,
                kind="error",
                context="conversation",
                scaffold="S0",
                status="confirmed",
                confidence=0.9,
                session_id=sess_id,
                detail=ObservationDetail(confirmed_by=["samples_2of3"]),
            )
            for _ in range(4)
        ],
    )
    changes = service.recompute(user_id)
    assert len(changes) >= 1
    with factory() as db:
        row = db.get(MasteryState, {"user_id": user_id, "concept_id": _CONCEPT})
        assert row is not None
        assert row.state in ("needs_practice", "unassessed", "improving")
        assert row.n_eff is not None


def test_mastery_map_isolated_per_user(learner_stack) -> None:
    service, factory, _ = learner_stack
    with factory() as db:
        user_a = _insert_user(db, ts="2026-06-01T12:00:00Z")
        user_b = _insert_user(db, ts="2026-06-01T12:01:00Z")
        db.commit()
    sess_id, _ = _session_and_run(factory, user_a)
    service.add_observations(
        [
            NewObservation(
                concept_id=_CONCEPT,
                kind="error",
                context="conversation",
                scaffold="S0",
                status="confirmed",
                confidence=0.9,
                session_id=sess_id,
                detail=ObservationDetail(confirmed_by=["samples_2of3"]),
            )
            for _ in range(5)
        ],
    )
    service.recompute(user_a)
    map_a = service.mastery_map(user_a)
    map_b = service.mastery_map(user_b)
    assert len(map_a) >= 1
    assert map_b == []
    with factory() as db:
        count_b = db.scalar(
            select(func.count())
            .select_from(MasteryState)
            .where(MasteryState.user_id == user_b),
        )
        assert count_b == 0


def test_rebuild_mastery_after_migration_down_up(learner_stack) -> None:
    service, factory, settings = learner_stack
    with factory() as db:
        user_id = _insert_user(db, ts="2026-06-01T12:00:00Z")
        db.commit()
    sess_id, _ = _session_and_run(factory, user_id)
    service.add_observations(
        [
            NewObservation(
                concept_id=_CONCEPT,
                kind="error",
                context="conversation",
                scaffold="S0",
                status="confirmed",
                confidence=0.9,
                session_id=sess_id,
                ts=f"2026-06-01T12:{i:02d}:00Z",
                detail=ObservationDetail(confirmed_by=["samples_2of3"]),
            )
            for i in range(4)
        ],
    )
    service.recompute(user_id)
    before = service.mastery_map(user_id)

    cfg = Config(str(_REPO_ROOT / "alembic.ini"))
    cfg.set_main_option("sqlalchemy.url", alembic_sqlalchemy_url(settings.database_url))
    cfg.set_main_option("script_location", str(_REPO_ROOT / "backend/storage/migrations"))
    command.downgrade(cfg, "008")
    command.upgrade(cfg, "009")

    rebuilt = service.rebuild_mastery(user_id)
    assert isinstance(rebuilt, list)
    after = service.mastery_map(user_id)
    assert len(after) == len(before)
    assert after[0].state == before[0].state
    assert after[0].p_mean == before[0].p_mean


def test_insert_detector_uses(learner_stack) -> None:
    service, factory, _ = learner_stack
    with factory() as db:
        user_id = _insert_user(db, ts="2026-06-01T12:00:00Z")
        sess = SessionRow(
            user_id=user_id,
            mode="conversation",
            status="analyzed",
            started_at="2026-06-01T12:00:00Z",
        )
        db.add(sess)
        db.commit()
        session_id = int(sess.id)

    ids = service.insert_detector_uses(
        user_id,
        session_id,
        [
            DetectorUseInput(
                concept_id=_CONCEPT,
                turn_id=1,
                status="confirmed",
                opportunity_rule="past_time_context",
                card_version=1,
                span_agree=True,
                votes_unchanged=True,
                original_text="I went yesterday.",
            ),
        ],
    )
    assert len(ids) == 1
    with factory() as db:
        obs = db.get(Observation, ids[0])
        assert obs is not None
        assert obs.detector == "card.correct_use"
        assert int(obs.user_id) == user_id