from __future__ import annotations

import asyncio
import json
from datetime import UTC, datetime
from typing import Any

import pytest
from sqlalchemy import select
from sqlalchemy.orm import Session, sessionmaker

from backend.analysis.persist import run_persist_stage
from backend.analysis.review import load_review_categories, load_review_prompts, run_review_stage
from backend.analysis.vocab import both_asr_contain_lemma, text_contains_lemma_token
from backend.conversation.history import (
    format_lexicon_nudge_line,
    learner_user_content,
    maybe_nudge_for_turn,
    pick_nudge_target,
)
from backend.core.clock import FixedClock
from backend.core.config import NudgeSettings, load_settings
from backend.learner.concepts import default_concepts_path, load_concepts, sync_concepts
from backend.learner.schemas import LexiconCandidate
from backend.learner.service import LearnerService
from backend.planner.planner import attach_lexicon_stretch_to_plan, select_lexicon_stretch_entries
from backend.storage.db import create_engine_for_settings, run_migrations
from backend.storage.models import LexiconEvent, LexiconItem, Review, Turn, User
from backend.storage.models import Session as SessionRow
from backend.tests.unit.test_divergence_gate import _manager_no_asr_b

_CLOCK = FixedClock(datetime(2026, 6, 15, 12, 0, tzinfo=UTC))
_NUDGE_CFG = NudgeSettings(
    min_learner_turn=3,
    turns_since_last=4,
    max_per_target=2,
    min_learner_words=4,
)


@pytest.fixture
def stack(tmp_path, monkeypatch):
    data = tmp_path / "data"
    data.mkdir()
    monkeypatch.setenv("ENGLISH_COACH_DATA_DIR", str(data))
    settings = load_settings()
    run_migrations(settings)
    engine = create_engine_for_settings(settings)
    factory = sessionmaker(bind=engine, autoflush=False)
    with factory() as db:
        sync_concepts(db, load_concepts(default_concepts_path()))
        user = User(created_at="2026-06-15T12:00:00Z")
        db.add(user)
        db.flush()
        user_id = int(user.id)
        db.commit()
    learner = LearnerService(factory, _CLOCK, user_id=user_id)
    yield learner, factory, user_id
    engine.dispose()


def test_lemma_token_match_casefold() -> None:
    assert text_contains_lemma_token("We need to mitigate risk.", "mitigate")
    assert text_contains_lemma_token("MITIGATE now", "mitigate")
    assert not text_contains_lemma_token("mitigation helps", "mitigate")
    assert both_asr_contain_lemma("I said mitigate here.", "mitigate is fine", "mitigate")


def test_pick_nudge_probe_before_lexicon() -> None:
    plan = {
        "probes": [{"concept_id": "gram.verb.past_simple", "topic": "trip", "due": False}],
        "lexicon_stretch": [{"lexicon_item_id": 9, "lemma": "mitigate"}],
        "nudges": [],
    }
    target = pick_nudge_target(plan, cfg=_NUDGE_CFG)
    assert target is not None
    assert target.get("concept_id") == "gram.verb.past_simple"


def test_maybe_nudge_lexicon_only() -> None:
    plan = {
        "lexicon_stretch": [{"lexicon_item_id": 3, "lemma": "allocate"}],
        "nudges": [],
    }
    got = maybe_nudge_for_turn(
        plan,
        learner_turn_number=5,
        learner_words=6,
        turns_since_nudge=4,
        cfg=_NUDGE_CFG,
    )
    assert got == {"lexicon_item_id": 3, "lemma": "allocate"}


def test_learner_user_content_lexicon_nudge_suffix() -> None:
    plan = {
        "nudges": [{"lexicon_item_id": 2, "lemma": "allocate", "coach_idx": 4}],
    }
    text = learner_user_content("hello", following_coach_idx=4, plan_json=plan)
    assert format_lexicon_nudge_line("allocate") in text


def test_planner_lexicon_stretch_max_two_and_status(stack) -> None:
    learner, factory, user_id = stack
    for lemma, status in (
        ("alpha", "learning"),
        ("beta", "learning"),
        ("gamma", "used_unprompted"),
        ("delta", "established"),
    ):
        proposed = learner.propose_lexicon(user_id, [LexiconCandidate(lemma=lemma, source="gap")])
        item_id = int(proposed[0])
        if status == "skipped":
            learner.skip_lexicon(user_id, item_id)
            continue
        learner.keep_lexicon(user_id, item_id)
        if status == "used_unprompted":
            with factory() as db:
                row = db.get(LexiconItem, item_id)
                assert row is not None
                row.status = "used_unprompted"
                db.commit()
        elif status == "established":
            with factory() as db:
                row = db.get(LexiconItem, item_id)
                assert row is not None
                row.status = "established"
                db.commit()
    with factory() as db:
        stretch = select_lexicon_stretch_entries(db, user_id=user_id, now=_CLOCK.now(), limit=2)
    lemmas = {e["lemma"] for e in stretch}
    assert len(stretch) == 2
    assert "delta" not in lemmas


def test_attach_lexicon_stretch_idempotent(stack) -> None:
    learner, factory, user_id = stack
    proposed = learner.propose_lexicon(user_id, [LexiconCandidate(lemma="mitigate", source="gap")])
    learner.keep_lexicon(user_id, int(proposed[0]))
    plan: dict = {"steer": "work"}
    merged = attach_lexicon_stretch_to_plan(
        plan,
        session_factory=factory,
        user_id=user_id,
        now=_CLOCK.now(),
    )
    assert merged["lexicon_stretch"][0]["lemma"] == "mitigate"
    again = attach_lexicon_stretch_to_plan(
        merged,
        session_factory=factory,
        user_id=user_id,
        now=_CLOCK.now(),
    )
    assert again is merged or again["lexicon_stretch"] == merged["lexicon_stretch"]


def _conversation_session(
    factory: sessionmaker[Session],
    *,
    user_id: int,
    mode: str = "conversation",
    plan: dict | None = None,
) -> int:
    with factory() as db:
        sess = SessionRow(
            user_id=user_id,
            mode=mode,
            status="analyzing",
            plan_json=json.dumps(plan or {}, separators=(",", ":")),
        )
        db.add(sess)
        db.commit()
        return int(sess.id)


def test_qualifying_use_records_status(stack) -> None:
    learner, factory, user_id = stack
    proposed = learner.propose_lexicon(user_id, [LexiconCandidate(lemma="mitigate", source="gap")])
    item_id = int(proposed[0])
    learner.keep_lexicon(user_id, item_id)
    sid = _conversation_session(factory, user_id=user_id)
    with factory() as db:
        turn = Turn(
            session_id=sid,
            idx=2,
            speaker="learner",
            text_display="We must mitigate the risk today.",
            text_verbatim="We must mitigate the risk today.",
        )
        db.add(turn)
        db.commit()
        tid = int(turn.id)

    stage4: dict = {
        "turns": [{"turn_id": tid, "idx": 2}],
        "sentences": [],
        "prompt_version": "gec.v1",
        "model": "fake",
    }
    settings = load_settings()
    first = run_persist_stage(
        session_factory=factory,
        learner=learner,
        session_id=sid,
        stage4=stage4,
        stage5={"edits": []},
        stage6={"findings": []},
        stage8=None,
        grammar=settings.grammar,
        gmap_version="gmap.v2",
    )
    assert first["lexicon_qualifying"] == 1
    with factory() as db:
        row = db.get(LexiconItem, item_id)
        assert row is not None
        assert row.status == "used_unprompted"


def test_qualifying_use_skips_turn_after_lexicon_nudge(stack) -> None:
    learner, factory, user_id = stack
    proposed = learner.propose_lexicon(user_id, [LexiconCandidate(lemma="mitigate", source="gap")])
    item_id = int(proposed[0])
    learner.keep_lexicon(user_id, item_id)
    plan = {"nudges": [{"lexicon_item_id": item_id, "lemma": "mitigate", "coach_idx": 1}]}
    sid = _conversation_session(factory, user_id=user_id, plan=plan)
    with factory() as db:
        turn = Turn(
            session_id=sid,
            idx=2,
            speaker="learner",
            text_display="We must mitigate the risk today.",
            text_verbatim="We must mitigate the risk today.",
        )
        db.add(turn)
        db.commit()
        tid = int(turn.id)

    settings = load_settings()
    run_persist_stage(
        session_factory=factory,
        learner=learner,
        session_id=sid,
        stage4={"turns": [{"turn_id": tid, "idx": 2}], "sentences": []},
        stage5={"edits": []},
        stage6={"findings": []},
        stage8=None,
        grammar=settings.grammar,
        gmap_version="gmap.v2",
    )
    with factory() as db:
        row = db.get(LexiconItem, item_id)
        assert row is not None
        assert row.status == "learning"
        events = db.scalars(
            select(LexiconEvent).where(
                LexiconEvent.lexicon_item_id == item_id,
                LexiconEvent.kind == "qualifying_use",
            ),
        ).all()
        assert not events


def test_qualifying_use_idempotent_on_resume(stack) -> None:
    learner, factory, user_id = stack
    proposed = learner.propose_lexicon(user_id, [LexiconCandidate(lemma="mitigate", source="gap")])
    item_id = int(proposed[0])
    learner.keep_lexicon(user_id, item_id)
    sid = _conversation_session(factory, user_id=user_id)
    with factory() as db:
        turn = Turn(
            session_id=sid,
            idx=2,
            speaker="learner",
            text_display="We must mitigate the risk today.",
            text_verbatim="We must mitigate the risk today.",
        )
        db.add(turn)
        db.commit()
        tid = int(turn.id)

    kwargs = dict(
        session_factory=factory,
        learner=learner,
        session_id=sid,
        stage4={"turns": [{"turn_id": tid, "idx": 2}], "sentences": []},
        stage5={"edits": []},
        stage6={"findings": []},
        stage8=None,
        grammar=load_settings().grammar,
        gmap_version="gmap.v2",
    )
    assert run_persist_stage(**kwargs)["lexicon_qualifying"] == 1
    assert run_persist_stage(**kwargs)["lexicon_qualifying"] == 0
    with factory() as db:
        events = db.scalars(
            select(LexiconEvent).where(
                LexiconEvent.session_id == sid,
                LexiconEvent.kind == "qualifying_use",
            ),
        ).all()
        assert len(events) == 1


def test_qualifying_use_not_in_timed_talk(stack) -> None:
    learner, factory, user_id = stack
    proposed = learner.propose_lexicon(user_id, [LexiconCandidate(lemma="mitigate", source="gap")])
    item_id = int(proposed[0])
    learner.keep_lexicon(user_id, item_id)
    sid = _conversation_session(factory, user_id=user_id, mode="timed_talk")
    with factory() as db:
        turn = Turn(
            session_id=sid,
            idx=1,
            speaker="learner",
            text_display="We must mitigate the risk today.",
            text_verbatim="We must mitigate the risk today.",
        )
        db.add(turn)
        db.commit()
        tid = int(turn.id)
    settings = load_settings()
    out = run_persist_stage(
        session_factory=factory,
        learner=learner,
        session_id=sid,
        stage4={"turns": [{"turn_id": tid, "idx": 1}], "sentences": []},
        stage5={"edits": []},
        stage6={"findings": []},
        stage8=None,
        grammar=settings.grammar,
        gmap_version="gmap.v2",
    )
    assert out["lexicon_qualifying"] == 0


class _ReviewCtx:
    def is_cancelled(self) -> bool:
        return False

    def is_stopping(self) -> bool:
        return False


def _run_review(**kwargs: Any) -> dict[str, Any]:
    return asyncio.run(run_review_stage(_ReviewCtx(), **kwargs))


def test_review_includes_lexicon_nudges(stack) -> None:
    _learner, factory, user_id = stack
    plan = {
        "nudges": [
            {"lexicon_item_id": 7, "lemma": "allocate", "coach_idx": 3},
            {"concept_id": "gram.verb.past_simple", "coach_idx": 5, "due": False},
        ],
    }
    sid = _conversation_session(factory, user_id=user_id, plan=plan)
    with factory() as db:
        sess = db.get(SessionRow, sid)
        assert sess is not None
        sess.started_at = "2026-06-15T12:00:00Z"
        sess.ended_at = "2026-06-15T12:10:00Z"
        db.commit()
    settings = load_settings()
    _run_review(
        session_factory=factory,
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
        clock=_CLOCK,
    )
    with factory() as db:
        review = db.scalars(select(Review).where(Review.session_id == sid)).one()
        content = json.loads(review.content_json or "{}")
    assert content.get("lexicon_nudges") == [{"lemma": "allocate"}]