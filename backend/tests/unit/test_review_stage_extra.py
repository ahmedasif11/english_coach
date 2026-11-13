from __future__ import annotations

import asyncio
import json
from datetime import UTC, datetime

import pytest
from sqlalchemy import select
from sqlalchemy.orm import Session, sessionmaker

from backend.app.analysis.review import (
    load_review_categories,
    load_review_prompts,
    run_review_stage,
)
from backend.app.core.clock import FixedClock
from backend.app.core.config import load_settings
from backend.app.learner.concepts import default_concepts_path, load_concepts, sync_concepts
from backend.app.storage.db import create_engine_for_path, database_path, run_migrations
from backend.app.storage.models import Observation, Review
from backend.app.storage.models import Session as SessionRow
from backend.tests.unit.test_divergence_gate import _manager_no_asr_b


@pytest.fixture
def session_factory() -> sessionmaker[Session]:
    settings = load_settings()
    run_migrations(settings)
    engine = create_engine_for_path(database_path(settings))
    factory = sessionmaker(bind=engine, autoflush=False, autocommit=False)
    with factory() as db:
        sync_concepts(db, load_concepts(default_concepts_path()))
    yield factory
    engine.dispose()


class _Ctx:
    def is_cancelled(self):
        return False

    def is_stopping(self):
        return False


def _run(**kwargs):
    return asyncio.run(run_review_stage(_Ctx(), **kwargs))


def test_review_notices_and_baseline_median(session_factory: sessionmaker[Session]) -> None:
    settings = load_settings()
    clock = FixedClock(datetime(2026, 6, 10, 12, tzinfo=UTC))
    with session_factory() as db:
        for i, rate in enumerate((100.0, 120.0, 140.0)):
            db.add(
                SessionRow(
                    status="analyzed",
                    started_at=f"2026-06-0{i + 1}T12:00:00Z",
                    metrics_json=json.dumps({"fluency": {"speech_rate_wpm": rate}}),
                )
            )
        cur = SessionRow(
            mode="conversation",
            status="analyzing",
            started_at="2026-06-10T12:00:00Z",
            ended_at="2026-06-10T12:10:00Z",
        )
        db.add(cur)
        db.commit()
        sid = cur.id
    _run(
        session_factory=session_factory,
        model_manager=_manager_no_asr_b(),
        settings=settings,
        categories=load_review_categories(),
        prompts=load_review_prompts(),
        session_id=sid,
        stage1={"turns": []},
        stage3={"turns": [{"reduced_confidence": True}]},
        stage4={"gec": "partial"},
        stage6={"findings": []},
        stage7={
            "metrics": {"words": 0, "learner_turns": 0, "speech_rate_wpm": 130.0},
            "version": "flu.v1",
        },
        stage8={"distinct_words": 0, "new_words": [], "version": "voc.v1"},
        clock=clock,
    )
    with session_factory() as db:
        content = json.loads(
            db.scalars(select(Review).where(Review.session_id == sid)).one().content_json or "{}"
        )
    assert "grammar_partial" in content["notices"]
    assert "reduced_precision" in content["notices"]
    assert "no_learner_speech" in content["notices"]
    assert content["fluency"]["baseline"]["speech_rate_wpm"] == 120.0


def test_review_top_three_also_noticed_suspected(session_factory: sessionmaker[Session]) -> None:
    settings = load_settings()
    clock = FixedClock(datetime(2026, 6, 10, 12, tzinfo=UTC))
    cats = ["R:VERB:TENSE", "R:PREP", "M:DET", "R:WO"]
    with session_factory() as db:
        s = SessionRow(
            mode="conversation",
            status="analyzing",
            started_at="2026-06-10T12:00:00Z",
            ended_at="2026-06-10T12:10:00Z",
        )
        db.add(s)
        db.flush()
        for cat in cats:
            db.add(
                Observation(
                    concept_id="gram.other.general",
                    kind="error",
                    status="confirmed",
                    context="conversation",
                    scaffold="S0",
                    session_id=s.id,
                    confidence=0.8,
                    detail_json=json.dumps({"category_id": cat}),
                )
            )
        db.add(
            Observation(
                concept_id="gram.other.general",
                kind="error",
                status="suspected",
                context="conversation",
                scaffold="S0",
                session_id=s.id,
                confidence=0.4,
                detail_json=json.dumps({"category_id": "R:OTHER"}),
            )
        )
        db.commit()
        sid = s.id
    _run(
        session_factory=session_factory,
        model_manager=_manager_no_asr_b(),
        settings=settings,
        categories=load_review_categories(),
        prompts=load_review_prompts(),
        session_id=sid,
        stage1={"turns": [{"turn_id": 1, "idx": 0, "tokens": ["x"], "filler_count": 0}]},
        stage3={"turns": []},
        stage4={"gec": "ok", "sentences": []},
        stage6={"findings": []},
        stage7={"metrics": {"words": 1, "learner_turns": 1}, "version": "flu.v1"},
        stage8={"distinct_words": 1, "new_words": [], "version": "voc.v1"},
        clock=clock,
    )
    with session_factory() as db:
        content = json.loads(
            db.scalars(select(Review).where(Review.session_id == sid)).one().content_json or "{}"
        )
    assert len(content["focus"]) == 3
    assert len(content["also_noticed"]) == 1
    assert content["suspected_count"] == 1
    focus_ids = {f["category_id"] for f in content["focus"]}
    assert "R:OTHER" not in focus_ids
