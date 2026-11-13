from __future__ import annotations

import pytest
from sqlalchemy import select
from sqlalchemy.orm import Session, sessionmaker

from backend.app.analysis.persist import run_persist_stage
from backend.app.core.clock import FixedClock
from backend.app.core.config import load_settings
from backend.app.learner.concepts import default_concepts_path, load_concepts, sync_concepts
from backend.app.learner.service import LearnerService
from backend.app.storage.db import create_engine_for_path, database_path, run_migrations
from backend.app.storage.models import Observation
from backend.app.storage.models import Session as SessionRow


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


def _finding(*, tier: str = "suspected") -> dict:
    return {
        "turn_id": 1,
        "sent_idx": 0,
        "start": 10,
        "end": 12,
        "original": "go",
        "replacement": "went",
        "op": "R",
        "type": "VERB:TENSE",
        "category_id": "R:VERB:TENSE",
        "concept_id": "gram.verb.tense",
        "tier": tier,
        "confirmed_by": ["samples_2of3"] if tier == "confirmed" else [],
        "demoted_by": [],
        "votes": 2,
        "confidence": 0.67,
    }


def test_persist_inserts_and_idempotent(session_factory: sessionmaker[Session]) -> None:
    settings = load_settings()
    from datetime import UTC, datetime

    clock = FixedClock(datetime(2026, 6, 1, 12, tzinfo=UTC))
    learner = LearnerService(session_factory, clock)
    with session_factory() as db:
        s = SessionRow(mode="baseline", status="analyzing")
        db.add(s)
        db.commit()
        sid = s.id
    stage4 = {
        "sentences": [{"turn_id": 1, "sent_idx": 0, "text": "Yesterday I go home."}],
        "prompt_version": "gec.v1",
        "model": "fake-llm",
    }
    stage5 = {
        "edits": [
            {
                "turn_id": 1,
                "sent_idx": 0,
                "start": 12,
                "end": 14,
                "original": "go",
                "replacement": "went",
                "op": "R",
            }
        ]
    }
    stage6 = {"findings": [_finding()]}
    first = run_persist_stage(
        session_factory=session_factory,
        learner=learner,
        session_id=sid,
        stage4=stage4,
        stage5=stage5,
        stage6=stage6,
        grammar=settings.grammar,
        gmap_version="gmap.v1",
    )
    assert first["inserted"] is True
    second = run_persist_stage(
        session_factory=session_factory,
        learner=learner,
        session_id=sid,
        stage4=stage4,
        stage5=stage5,
        stage6=stage6,
        grammar=settings.grammar,
        gmap_version="gmap.v1",
    )
    assert second["inserted"] is False
    assert first["observation_ids"] == second["observation_ids"]
    with session_factory() as db:
        obs = db.scalars(select(Observation)).one()
        assert obs.context == "baseline"
        assert obs.corrected_text == "Yesterday I went home."


def test_suspected_finding_demoted_by_detail(session_factory: sessionmaker[Session]) -> None:
    import json as js
    from datetime import UTC, datetime

    settings = load_settings()
    clock = FixedClock(datetime(2026, 6, 1, 12, tzinfo=UTC))
    learner = LearnerService(session_factory, clock)
    with session_factory() as db:
        s = SessionRow(mode="conversation", status="analyzing")
        db.add(s)
        db.commit()
        sid = s.id
    f = _finding(tier="suspected")
    f["demoted_by"] = ["votes", "classifier_invalid"]
    stage4 = {
        "sentences": [
            {
                "turn_id": 1,
                "sent_idx": 0,
                "text": "Yesterday I go home.",
                "edits": [],
            }
        ],
        "prompt_version": "gec.v1",
        "model": "fake-llm",
    }
    stage5 = {
        "edits": [
            {
                "turn_id": 1,
                "sent_idx": 0,
                "start": 12,
                "end": 14,
                "original": "go",
                "replacement": "went",
                "op": "R",
            }
        ]
    }
    run_persist_stage(
        session_factory=session_factory,
        learner=learner,
        session_id=sid,
        stage4=stage4,
        stage5=stage5,
        stage6={"findings": [f]},
        grammar=settings.grammar,
        gmap_version="gmap.v1",
    )
    with session_factory() as db:
        obs = db.scalars(select(Observation)).one()
        assert obs.status == "suspected"
        detail = js.loads(obs.detail_json or "{}")
        assert detail.get("demoted_by") == ["votes", "classifier_invalid"]


def test_corrected_none_without_matching_edit(session_factory: sessionmaker[Session]) -> None:
    from datetime import UTC, datetime

    settings = load_settings()
    clock = FixedClock(datetime(2026, 6, 1, 12, tzinfo=UTC))
    learner = LearnerService(session_factory, clock)
    with session_factory() as db:
        s = SessionRow(mode="conversation", status="analyzing")
        db.add(s)
        db.commit()
        sid = s.id
    stage4 = {
        "sentences": [{"turn_id": 1, "sent_idx": 0, "text": "Yesterday I go home.", "edits": []}],
        "prompt_version": "gec.v1",
        "model": "fake-llm",
    }
    finding = _finding()
    finding["original"] = "go"
    finding["replacement"] = "went"
    finding["op"] = "R"
    run_persist_stage(
        session_factory=session_factory,
        learner=learner,
        session_id=sid,
        stage4=stage4,
        stage5={"edits": []},
        stage6={"findings": [finding]},
        grammar=settings.grammar,
        gmap_version="gmap.v1",
    )
    with session_factory() as db:
        obs = db.scalars(select(Observation)).one()
        assert obs.corrected_text is None
