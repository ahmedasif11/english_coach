"""Stage 10b: Review focus practise link and personal-item guard."""

from __future__ import annotations

import asyncio
import json
from datetime import UTC, datetime, timedelta
from typing import Any

import pytest
from sqlalchemy import select
from sqlalchemy.orm import Session, sessionmaker

from backend.analysis.review import load_review_categories, load_review_prompts, run_review_stage
from backend.core.clock import FixedClock
from backend.core.config import load_settings
from backend.learner.concepts import default_concepts_path, load_concepts, sync_concepts
from backend.storage.db import create_engine_for_settings, run_migrations
from backend.storage.models import Job, Observation, Review, Turn
from backend.storage.models import Session as SessionRow
from backend.tests.unit.test_divergence_gate import _manager_no_asr_b

_CORRECTED = "Yesterday I went to the store."


@pytest.fixture
def session_factory() -> sessionmaker[Session]:
    settings = load_settings()
    run_migrations(settings)
    engine = create_engine_for_settings(settings)
    factory = sessionmaker(bind=engine, autoflush=False, autocommit=False)
    with factory() as db:
        sync_concepts(db, load_concepts(default_concepts_path()))
    yield factory
    engine.dispose()


class FakeCorrector:
    def __init__(self, *, mutate: bool = False) -> None:
        self.mutate = mutate
        self.calls: list[str] = []

    async def __call__(self, text: str) -> str:
        self.calls.append(text)
        if self.mutate:
            return "Yesterday I go to the store."
        return text


class _Ctx:
    def __init__(self, job_id: int | None = None) -> None:
        self.job_id = job_id

    def is_cancelled(self) -> bool:
        return False

    def is_stopping(self) -> bool:
        return False


def _run_review(ctx: _Ctx, corrector: FakeCorrector | None, **kwargs: Any) -> dict[str, Any]:
    fn = corrector.__call__ if corrector is not None else None
    return asyncio.run(
        run_review_stage(
            ctx,
            correct_sentence=fn,
            **kwargs,
        )
    )


def _add_confirmed_obs(
    db: Session,
    *,
    session_id: int,
    category_id: str,
    concept_id: str,
    turn_idx: int,
    corrected_text: str | None = _CORRECTED,
) -> int:
    turn = Turn(
        session_id=session_id,
        speaker="learner",
        idx=turn_idx,
        text_display="I go store yesterday.",
    )
    db.add(turn)
    db.flush()
    obs = Observation(
        concept_id=concept_id,
        kind="error",
        status="confirmed",
        context="conversation",
        scaffold="S0",
        session_id=session_id,
        turn_id=turn.id,
        confidence=0.9,
        original_text="I go store yesterday.",
        corrected_text=corrected_text,
        detail_json=json.dumps({"category_id": category_id}),
    )
    db.add(obs)
    db.flush()
    return int(obs.id)


def _base_review_kwargs(
    session_factory: sessionmaker[Session],
    sid: int,
    clock: FixedClock,
) -> dict[str, Any]:
    settings = load_settings()
    return dict(
        session_factory=session_factory,
        model_manager=_manager_no_asr_b(),
        settings=settings,
        categories=load_review_categories(),
        prompts=load_review_prompts(),
        session_id=sid,
        stage1={"turns": [{"turn_id": 1, "idx": 0, "tokens": ["hi"], "filler_count": 0}]},
        stage3={"turns": []},
        stage4={"gec": "ok", "sentences": []},
        stage6={"findings": []},
        stage7={"metrics": {"words": 3, "learner_turns": 1}, "version": "flu.v1"},
        stage8={"distinct_words": 3, "new_words": [], "version": "voc.v1"},
        clock=clock,
    )


def _review_content(session_factory: sessionmaker[Session], sid: int) -> dict[str, Any]:
    with session_factory() as db:
        review = db.scalars(select(Review).where(Review.session_id == sid)).one()
        return json.loads(review.content_json or "{}")


def test_stage_10b_zero_edits_personal_item_true(session_factory: sessionmaker[Session]) -> None:
    clock = FixedClock(datetime(2026, 6, 10, 12, tzinfo=UTC))
    corrector = FakeCorrector()
    with session_factory() as db:
        s = SessionRow(
            mode="conversation",
            status="analyzing",
            started_at="2026-06-10T12:00:00Z",
            ended_at="2026-06-10T12:10:00Z",
        )
        db.add(s)
        db.flush()
        obs_id = _add_confirmed_obs(
            db,
            session_id=s.id,
            category_id="R:VERB:TENSE",
            concept_id="gram.verb.past_simple",
            turn_idx=0,
        )
        db.commit()
        sid = s.id
    _run_review(_Ctx(), corrector, **_base_review_kwargs(session_factory, sid, clock))
    content = _review_content(session_factory, sid)
    focus0 = content["focus"][0]
    assert focus0["personal_item"] is True
    assert focus0["practise"] == {
        "concept_id": "gram.verb.past_simple",
        "observation_id": obs_id,
    }
    assert len(corrector.calls) == 1
    assert corrector.calls[0] == _CORRECTED


def test_stage_10b_edit_personal_item_false(session_factory: sessionmaker[Session]) -> None:
    clock = FixedClock(datetime(2026, 6, 10, 12, tzinfo=UTC))
    corrector = FakeCorrector(mutate=True)
    with session_factory() as db:
        s = SessionRow(
            mode="conversation",
            status="analyzing",
            started_at="2026-06-10T12:00:00Z",
            ended_at="2026-06-10T12:10:00Z",
        )
        db.add(s)
        db.flush()
        obs_id = _add_confirmed_obs(
            db,
            session_id=s.id,
            category_id="R:VERB:TENSE",
            concept_id="gram.verb.past_simple",
            turn_idx=0,
        )
        db.commit()
        sid = s.id
    _run_review(_Ctx(), corrector, **_base_review_kwargs(session_factory, sid, clock))
    focus0 = _review_content(session_factory, sid)["focus"][0]
    assert focus0["personal_item"] is False
    assert focus0["practise"] == {
        "concept_id": "gram.verb.past_simple",
        "observation_id": obs_id,
    }


def test_stage_10b_no_card_practise_null_no_corrector(
    session_factory: sessionmaker[Session],
) -> None:
    clock = FixedClock(datetime(2026, 6, 10, 12, tzinfo=UTC))
    corrector = FakeCorrector()
    with session_factory() as db:
        s = SessionRow(
            mode="conversation",
            status="analyzing",
            started_at="2026-06-10T12:00:00Z",
            ended_at="2026-06-10T12:10:00Z",
        )
        db.add(s)
        db.flush()
        _add_confirmed_obs(
            db,
            session_id=s.id,
            category_id="R:VERB:TENSE",
            concept_id="gram.other.general",
            turn_idx=0,
        )
        db.commit()
        sid = s.id
    _run_review(_Ctx(), corrector, **_base_review_kwargs(session_factory, sid, clock))
    focus0 = _review_content(session_factory, sid)["focus"][0]
    assert focus0["practise"] is None
    assert focus0["personal_item"] is False
    assert corrector.calls == []


def test_stage_10b_time_skip_zero_corrector_calls(session_factory: sessionmaker[Session]) -> None:
    now = datetime(2026, 6, 10, 12, 10, 0, tzinfo=UTC)
    clock = FixedClock(now)
    started = (now - timedelta(seconds=600)).isoformat().replace("+00:00", "Z")
    corrector = FakeCorrector()
    with session_factory() as db:
        job = Job(
            type="analyze_session",
            payload_json="{}",
            status="running",
            started_at=started,
        )
        db.add(job)
        db.flush()
        job_id = job.id
        s = SessionRow(
            mode="conversation",
            status="analyzing",
            started_at="2026-06-10T12:00:00Z",
            ended_at="2026-06-10T12:10:00Z",
        )
        db.add(s)
        db.flush()
        obs_id = _add_confirmed_obs(
            db,
            session_id=s.id,
            category_id="R:VERB:TENSE",
            concept_id="gram.verb.past_simple",
            turn_idx=0,
        )
        db.commit()
        sid = s.id
    _run_review(
        _Ctx(job_id=job_id),
        corrector,
        **_base_review_kwargs(session_factory, sid, clock),
    )
    focus0 = _review_content(session_factory, sid)["focus"][0]
    assert corrector.calls == []
    assert focus0["personal_item"] is False
    assert focus0["practise"] == {
        "concept_id": "gram.verb.past_simple",
        "observation_id": obs_id,
    }


def test_stage_10b_at_most_three_corrector_calls(session_factory: sessionmaker[Session]) -> None:
    clock = FixedClock(datetime(2026, 6, 10, 12, tzinfo=UTC))
    corrector = FakeCorrector()
    cats = (
        ("R:VERB:TENSE", "gram.verb.past_simple"),
        ("R:PREP", "gram.prep.dependent"),
        ("M:DET", "gram.noun.articles"),
        ("R:WO", "gram.order.questions"),
    )
    with session_factory() as db:
        s = SessionRow(
            mode="conversation",
            status="analyzing",
            started_at="2026-06-10T12:00:00Z",
            ended_at="2026-06-10T12:10:00Z",
        )
        db.add(s)
        db.flush()
        for i, (cat, cid) in enumerate(cats):
            _add_confirmed_obs(
                db,
                session_id=s.id,
                category_id=cat,
                concept_id=cid,
                turn_idx=i,
            )
        db.commit()
        sid = s.id
    _run_review(_Ctx(), corrector, **_base_review_kwargs(session_factory, sid, clock))
    content = _review_content(session_factory, sid)
    assert len(content["focus"]) == 3
    assert len(corrector.calls) == 3
    for fp in content["focus"]:
        assert fp["practise"] is not None
        assert "personal_item" in fp
    assert "practise" not in content.get("also_noticed", [{}])[0]


def test_review_v1_top_level_keys_preserved(session_factory: sessionmaker[Session]) -> None:
    clock = FixedClock(datetime(2026, 6, 10, 12, tzinfo=UTC))
    with session_factory() as db:
        s = SessionRow(
            mode="conversation",
            status="analyzing",
            started_at="2026-06-10T12:00:00Z",
            ended_at="2026-06-10T12:10:00Z",
        )
        db.add(s)
        db.flush()
        _add_confirmed_obs(
            db,
            session_id=s.id,
            category_id="R:VERB:TENSE",
            concept_id="gram.verb.past_simple",
            turn_idx=0,
        )
        db.commit()
        sid = s.id
    _run_review(_Ctx(), FakeCorrector(), **_base_review_kwargs(session_factory, sid, clock))
    content = _review_content(session_factory, sid)
    assert content["version"] == "review.v1"
    assert isinstance(content["focus"], list) and content["focus"]
    assert "text" in content["summary"]
    assert isinstance(content["positives"], list)