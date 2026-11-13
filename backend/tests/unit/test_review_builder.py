from __future__ import annotations

import asyncio
import json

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
from backend.app.core.errors import ConfigError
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


def test_categories_loader_rejects_missing(tmp_path) -> None:
    bundle = load_review_categories()
    assert bundle.version == "rcat.v1"
    bad = tmp_path / "bad.yaml"
    data = bundle.model_dump()
    data["categories"].pop("R:VERB:TENSE")
    bad.write_text("---\n" + __import__("yaml").dump(data), encoding="utf-8")
    with pytest.raises(ConfigError):
        load_review_categories(bad)


def test_review_builds_and_upserts(session_factory: sessionmaker[Session]) -> None:
    settings = load_settings()
    from datetime import UTC, datetime

    clock = FixedClock(datetime(2026, 6, 1, tzinfo=UTC))
    with session_factory() as db:
        s = SessionRow(
            mode="conversation",
            status="analyzing",
            started_at="2026-06-01T10:00:00Z",
            ended_at="2026-06-01T10:10:00Z",
        )
        db.add(s)
        db.flush()
        detail = {
            "category_id": "R:VERB:TENSE",
            "confirmed_by": ["samples_2of3"],
        }
        db.add(
            Observation(
                concept_id="gram.verb.tense",
                kind="error",
                context="conversation",
                scaffold="S0",
                status="confirmed",
                session_id=s.id,
                confidence=0.9,
                detail_json=json.dumps(detail),
            )
        )
        db.commit()
        sid = s.id

    class _Ctx:
        def is_cancelled(self):
            return False

        def is_stopping(self):
            return False

    async def _run() -> dict:
        return await run_review_stage(
            _Ctx(),
            session_factory=session_factory,
            model_manager=_manager_no_asr_b(),
            settings=settings,
            categories=load_review_categories(),
            prompts=load_review_prompts(),
            session_id=sid,
            stage1={"turns": []},
            stage3={"turns": []},
            stage4={"gec": "ok", "sentences": []},
            stage6={"findings": []},
            stage7={"metrics": {"words": 0, "learner_turns": 0}, "version": "flu.v1"},
            stage8={"distinct_words": 0, "new_words": [], "version": "voc.v1"},
            clock=clock,
        )

    out = asyncio.run(_run())
    assert out["summary_source"] == "template"
    with session_factory() as db:
        sess = db.get(SessionRow, sid)
        assert sess is not None
        assert sess.status == "analyzed"
        review = db.scalars(select(Review).where(Review.session_id == sid)).first()
        assert review is not None
