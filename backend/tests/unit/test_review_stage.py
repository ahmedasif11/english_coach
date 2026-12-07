"""Focused tests for analysis/review.py stage-11 behaviour."""

from __future__ import annotations

import asyncio
import json
from datetime import UTC, datetime
from typing import Any

import pytest
from sqlalchemy import func, select
from sqlalchemy.orm import Session, sessionmaker

from backend.analysis.review import (
    _build_positives,
    _summary_valid,
    load_review_categories,
    load_review_prompts,
    run_review_stage,
)
from backend.core.clock import FixedClock
from backend.core.config import load_settings
from backend.core.errors import ModelUnavailable, ProviderTimeout
from backend.learner.concepts import default_concepts_path, load_concepts, sync_concepts
from backend.providers.fakes import FakeLLM
from backend.storage.db import create_engine_for_settings, run_migrations
from backend.storage.models import Observation, Review
from backend.storage.models import Session as SessionRow
from backend.tests.unit.test_divergence_gate import _manager_no_asr_b
from backend.tests.unit.test_grammar_stages import _manager_with_gec_llm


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


class ReviewLLM(FakeLLM):
    def __init__(self, *, reply: str = "", fail_profile: bool = False, timeout: bool = False):
        super().__init__()
        self.reply = reply
        self.fail_profile = fail_profile
        self.timeout = timeout

    async def chat(self, messages, *, schema=None, stream=False, options=None):
        if self.timeout:
            raise ProviderTimeout("slow")
        return json.dumps({"summary": self.reply})


class _Ctx:
    def is_cancelled(self):
        return False

    def is_stopping(self):
        return False


def _run_review(**kwargs: Any) -> dict[str, Any]:
    return asyncio.run(run_review_stage(_Ctx(), **kwargs))


def test_summary_valid_rejects_substring_digits() -> None:
    facts = json.dumps({"words": 120, "minutes": 5.0})
    assert _summary_valid("You spoke 12 words today.", facts) is False
    assert _summary_valid("You spoke 120 words today.", facts) is True


def test_positives_never_empty_zero_words(session_factory: sessionmaker[Session]) -> None:
    pos = _build_positives(
        stage4={"gec": "skipped"},
        stage6={"findings": []},
        stage7={"metrics": {"words": 0, "longest_run": 0}},
        stage8={"new_words": []},
        fluency_baseline=None,
        session_factory=session_factory,
        session_id=1,
        words=0,
    )
    assert pos and pos[0]["kind"] == "words"
    assert pos[0]["text"] == "You spoke 0 words in this session."


def test_review_priority_tense_over_prep(session_factory: sessionmaker[Session]) -> None:
    settings = load_settings()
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
        for cat in ("R:VERB:TENSE", "R:PREP"):
            db.add(
                Observation(
                    concept_id="gram.verb.tense" if cat == "R:VERB:TENSE" else "gram.prep.general",
                    kind="error",
                    status="confirmed",
                    context="conversation",
                    scaffold="S0",
                    session_id=s.id,
                    confidence=0.9,
                    detail_json=json.dumps({"category_id": cat}),
                )
            )
        db.commit()
        sid = s.id
    _run_review(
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
        stage7={"metrics": {"words": 1, "learner_turns": 1}, "version": "flu.v1"},
        stage8={"distinct_words": 1, "new_words": [], "version": "voc.v1"},
        clock=clock,
    )
    with session_factory() as db:
        review = db.scalars(select(Review).where(Review.session_id == sid)).one()
        content = json.loads(review.content_json or "{}")
    assert content["focus"]
    assert content["focus"][0]["category_id"] == "R:VERB:TENSE"


def test_review_rerun_single_row(session_factory: sessionmaker[Session]) -> None:
    settings = load_settings()
    clock = FixedClock(datetime(2026, 6, 10, 12, tzinfo=UTC))
    with session_factory() as db:
        s = SessionRow(
            mode="conversation",
            status="analyzing",
            started_at="2026-06-10T12:00:00Z",
            ended_at="2026-06-10T12:10:00Z",
        )
        db.add(s)
        db.commit()
        sid = s.id
    kwargs = dict(
        session_factory=session_factory,
        model_manager=_manager_no_asr_b(),
        settings=settings,
        categories=load_review_categories(),
        prompts=load_review_prompts(),
        session_id=sid,
        stage1={"turns": []},
        stage3={"turns": []},
        stage4={"gec": "skipped"},
        stage6={"findings": []},
        stage7={"metrics": {"words": 0, "learner_turns": 0}, "version": "flu.v1"},
        stage8={"distinct_words": 0, "new_words": [], "version": "voc.v1"},
        clock=clock,
    )
    _run_review(**kwargs)
    _run_review(**kwargs)
    with session_factory() as db:
        sess = db.get(SessionRow, sid)
        assert sess is not None
        assert sess.status == "analyzed"
        assert json.loads(sess.metrics_json or "{}").get("fluency")
        n = db.scalar(select(func.count()).select_from(Review).where(Review.session_id == sid))
        assert n == 1


def test_review_llm_valid_and_template_on_bad(session_factory: sessionmaker[Session]) -> None:
    settings = load_settings()
    clock = FixedClock(datetime(2026, 6, 10, 12, tzinfo=UTC))
    llm = ReviewLLM(reply="Great work on verb tense today.")
    mm = _manager_with_gec_llm(llm, include_asr=False)
    with session_factory() as db:
        s = SessionRow(
            mode="conversation",
            status="analyzing",
            started_at="2026-06-10T12:00:00Z",
            ended_at="2026-06-10T12:10:00Z",
        )
        db.add(s)
        db.commit()
        sid = s.id
    out = _run_review(
        session_factory=session_factory,
        model_manager=mm,
        settings=settings,
        categories=load_review_categories(),
        prompts=load_review_prompts(),
        session_id=sid,
        stage1={"turns": [{"turn_id": 1, "idx": 0, "tokens": ["a", "b"], "filler_count": 0}]},
        stage3={"turns": []},
        stage4={"gec": "ok", "sentences": []},
        stage6={"findings": []},
        stage7={"metrics": {"words": 2, "learner_turns": 1}, "version": "flu.v1"},
        stage8={"distinct_words": 2, "new_words": [], "version": "voc.v1"},
        clock=clock,
    )
    assert out["summary_source"] == "llm"

    bad = ReviewLLM(reply='Bad "quote" summary with 999 digits.')
    mm2 = _manager_with_gec_llm(bad, include_asr=False)
    out2 = _run_review(
        session_factory=session_factory,
        model_manager=mm2,
        settings=settings,
        categories=load_review_categories(),
        prompts=load_review_prompts(),
        session_id=sid,
        stage1={"turns": [{"turn_id": 1, "idx": 0, "tokens": ["a", "b"], "filler_count": 0}]},
        stage3={"turns": []},
        stage4={"gec": "ok", "sentences": []},
        stage6={"findings": []},
        stage7={"metrics": {"words": 2, "learner_turns": 1}, "version": "flu.v1"},
        stage8={"distinct_words": 2, "new_words": [], "version": "voc.v1"},
        clock=clock,
    )
    assert out2["summary_source"] == "template"


def test_review_unavailable_profile_uses_template(session_factory: sessionmaker[Session]) -> None:
    settings = load_settings()
    clock = FixedClock(datetime(2026, 6, 10, 12, tzinfo=UTC))
    mm = _manager_no_asr_b()

    _real_acquire = mm.acquire

    async def _fail_acquire(role: str) -> object:
        if role == "analysis_llm":
            raise ModelUnavailable("down")
        return await _real_acquire(role)  # type: ignore[arg-type]

    mm.acquire = _fail_acquire  # type: ignore[method-assign]
    with session_factory() as db:
        s = SessionRow(
            mode="conversation",
            status="analyzing",
            started_at="2026-06-10T12:00:00Z",
            ended_at="2026-06-10T12:10:00Z",
        )
        db.add(s)
        db.commit()
        sid = s.id
    out = _run_review(
        session_factory=session_factory,
        model_manager=mm,
        settings=settings,
        categories=load_review_categories(),
        prompts=load_review_prompts(),
        session_id=sid,
        stage1={"turns": [{"turn_id": 1, "idx": 0, "tokens": ["hi"], "filler_count": 0}]},
        stage3={"turns": []},
        stage4={"gec": "ok", "sentences": []},
        stage6={"findings": []},
        stage7={"metrics": {"words": 1, "learner_turns": 1}, "version": "flu.v1"},
        stage8={"distinct_words": 1, "new_words": [], "version": "voc.v1"},
        clock=clock,
    )
    assert out["summary_source"] == "template"


def test_review_chat_timeout_template(session_factory: sessionmaker[Session]) -> None:
    settings = load_settings()
    clock = FixedClock(datetime(2026, 6, 10, 12, tzinfo=UTC))
    llm = ReviewLLM(reply="ok", timeout=True)
    mm = _manager_with_gec_llm(llm, include_asr=False)
    with session_factory() as db:
        s = SessionRow(
            mode="conversation",
            status="analyzing",
            started_at="2026-06-10T12:00:00Z",
            ended_at="2026-06-10T12:10:00Z",
        )
        db.add(s)
        db.commit()
        sid = s.id
    out = _run_review(
        session_factory=session_factory,
        model_manager=mm,
        settings=settings,
        categories=load_review_categories(),
        prompts=load_review_prompts(),
        session_id=sid,
        stage1={"turns": [{"turn_id": 1, "idx": 0, "tokens": ["hi"], "filler_count": 0}]},
        stage3={"turns": []},
        stage4={"gec": "ok", "sentences": []},
        stage6={"findings": []},
        stage7={"metrics": {"words": 1, "learner_turns": 1}, "version": "flu.v1"},
        stage8={"distinct_words": 1, "new_words": [], "version": "voc.v1"},
        clock=clock,
    )
    assert out["summary_source"] == "template"
