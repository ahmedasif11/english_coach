from __future__ import annotations

import json
from datetime import UTC, datetime
from typing import Any

import pytest
from sqlalchemy import select
from sqlalchemy.orm import Session, sessionmaker

from backend.analysis.correct_use import (
    DETECTOR_CORRECT_USE,
    build_detector_uses_for_sentence,
    detect_opportunity,
    nudge_scaffold_for_turn,
)
from backend.analysis.gmap_refine import load_gmap_v2_rules
from backend.analysis.gmap_refine import refine_concept_id as refine_from_rules
from backend.analysis.grammar import load_grammar_map
from backend.analysis.persist import run_persist_stage
from backend.core.clock import FixedClock
from backend.core.config import load_settings
from backend.learner.concepts import default_concepts_path, load_concepts, sync_concepts
from backend.learner.service import LearnerService
from backend.storage.db import create_engine_for_settings, run_migrations
from backend.storage.models import Observation, Turn, User
from backend.storage.models import Session as SessionRow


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


RULES = load_gmap_v2_rules()
GRAMMAR_MAP = load_grammar_map()


def _refine(
    category: str,
    sentence: str,
    replacement: str,
    *,
    catch_all: str | None = None,
) -> str:
    base = catch_all or GRAMMAR_MAP[category]
    return refine_from_rules(
        base,
        category_id=category,
        sentence=sentence,
        replacement=replacement,
        rules=RULES,
    )


def test_refine_present_perfect() -> None:
    cid = _refine(
        "R:VERB:TENSE",
        "I live here for years",
        "I have lived here for years",
    )
    assert cid == "gram.verb.present_perfect"


def test_refine_past_simple_marker() -> None:
    cid = _refine(
        "R:VERB:TENSE",
        "Yesterday I go home",
        "Yesterday I went home",
    )
    assert cid == "gram.verb.past_simple"


def test_refine_both_match_past_simple_wins() -> None:
    cid = _refine(
        "R:VERB:TENSE",
        "Yesterday I have saw him",
        "Yesterday I have seen him",
    )
    assert cid == "gram.verb.past_simple"


def test_refine_progressive_stative() -> None:
    cid = _refine(
        "R:VERB:FORM",
        "I am knowing the answer",
        "I know the answer",
    )
    assert cid == "gram.verb.progressive"


def test_refine_dependent_prep() -> None:
    cid = _refine(
        "R:PREP",
        "We discussed about the plan",
        "We discussed the plan",
    )
    assert cid == "gram.prep.dependent"


def test_refine_embedded_question() -> None:
    cid = _refine(
        "R:WO",
        "I wonder where is he going",
        "I wonder where he is going",
    )
    assert cid == "gram.order.questions"


def test_refine_non_match_stays_catch_all() -> None:
    cid = _refine(
        "R:VERB:TENSE",
        "If I win I celebrate",
        "If I win I will celebrate",
    )
    assert cid == "gram.verb.tense"


def test_correct_use_confirmed_when_abc_hold() -> None:
    sentence = "Yesterday I walked home."
    opp = detect_opportunity("gram.verb.past_simple", sentence)
    assert opp is not None
    display = ["yesterday", "i", "walked", "home"]
    verbatim = ["yesterday", "i", "walked", "home"]
    use = build_detector_uses_for_sentence(
        concept_id="gram.verb.past_simple",
        sentence=sentence,
        turn_id=1,
        sent_idx=0,
        sample_edits=[[], [], []],
        n_valid_samples=3,
        n_required=3,
        findings=[],
        turn_display_tokens=display,
        turn_verbatim_tokens=verbatim,
        sent_token_offset=0,
        scaffold="S0",
        context="conversation",
        card_version=1,
    )
    assert use is not None
    assert use.status == "confirmed"
    assert use.votes_unchanged is True
    assert use.span_agree is True


def test_correct_use_suspected_when_one_sample_edits_span() -> None:
    sentence = "Yesterday I walked home."
    # Voted edits empty (minority sample lost the vote); one sample still touched token 2.
    sample_edits: list[list[dict[str, int]]] = [
        [],
        [{"start": 2, "end": 3}],
        [],
    ]
    use = build_detector_uses_for_sentence(
        concept_id="gram.verb.past_simple",
        sentence=sentence,
        turn_id=1,
        sent_idx=0,
        sample_edits=sample_edits,
        n_valid_samples=3,
        n_required=3,
        findings=[],
        turn_display_tokens=["yesterday", "i", "walked", "home"],
        turn_verbatim_tokens=["yesterday", "i", "walked", "home"],
        sent_token_offset=0,
        scaffold="S0",
        context="conversation",
        card_version=1,
    )
    assert use is not None
    assert use.status == "suspected"
    assert use.votes_unchanged is False


def test_correct_use_suspected_without_sample_edits() -> None:
    sentence = "Yesterday I walked home."
    use = build_detector_uses_for_sentence(
        concept_id="gram.verb.past_simple",
        sentence=sentence,
        turn_id=1,
        sent_idx=0,
        sample_edits=None,
        n_valid_samples=3,
        n_required=3,
        findings=[],
        turn_display_tokens=["yesterday", "i", "walked", "home"],
        turn_verbatim_tokens=["yesterday", "i", "walked", "home"],
        sent_token_offset=0,
        scaffold="S0",
        context="conversation",
        card_version=1,
    )
    assert use is not None
    assert use.status == "suspected"


def test_correct_use_no_row_without_detector() -> None:
    assert detect_opportunity("gram.verb.tense", "I went yesterday.") is None


def test_nudge_scaffold_due_and_not_due() -> None:
    nudges = [{"concept_id": "gram.verb.past_simple", "coach_idx": 3, "due": True}]
    due_cfg = nudge_scaffold_for_turn(
        turn_idx=4, concept_id="gram.verb.past_simple", nudges=nudges, session_mode="conversation"
    )
    assert due_cfg == ("S0", "delayed_probe")
    other = nudge_scaffold_for_turn(
        turn_idx=4, concept_id="gram.noun.articles", nudges=nudges, session_mode="conversation"
    )
    assert other is None

    nudges[0]["due"] = False
    not_due = nudge_scaffold_for_turn(
        turn_idx=4, concept_id="gram.verb.past_simple", nudges=nudges, session_mode="conversation"
    )
    assert not_due == ("S1", "conversation")


def test_persist_nudge_scaffold_on_errors(session_factory: sessionmaker[Session]) -> None:
    settings = load_settings()
    clock = FixedClock(datetime(2026, 6, 1, 12, tzinfo=UTC))
    learner = LearnerService(session_factory, clock)
    plan = {"nudges": [{"concept_id": "gram.verb.past_simple", "coach_idx": 1, "due": False}]}
    with session_factory() as db:
        uid = int(db.scalar(select(User.id).limit(1)) or 0)
        if not uid:
            u = User(created_at="2026-06-01T12:00:00Z")
            db.add(u)
            db.flush()
            uid = int(u.id)
        s = SessionRow(
            user_id=uid,
            mode="conversation",
            status="analyzing",
            plan_json=json.dumps(plan),
        )
        db.add(s)
        db.commit()
        sid = int(s.id)
        turn = Turn(
            session_id=sid, idx=2, speaker="learner", text_display="Yesterday I go home."
        )
        db.add(turn)
        db.commit()
        tid = int(turn.id)

    stage4: dict[str, Any] = {
        "turns": [{"turn_id": tid, "idx": 2, "stage1_tokens": ["yesterday", "i", "go", "home"]}],
        "sentences": [
            {
                "turn_id": tid,
                "sent_idx": 0,
                "text": "Yesterday I go home.",
                "edits": [],
                "n_valid_samples": 3,
                "sent_token_offset": 0,
            }
        ],
        "prompt_version": "gec.v1",
        "model": "fake",
    }
    finding = {
        "turn_id": tid,
        "sent_idx": 0,
        "start": 0,
        "end": 5,
        "original": "go",
        "replacement": "went",
        "op": "R",
        "type": "VERB:TENSE",
        "category_id": "R:VERB:TENSE",
        "concept_id": "gram.verb.past_simple",
        "tier": "suspected",
        "confirmed_by": [],
        "demoted_by": ["votes"],
        "votes": 1,
        "confidence": 0.33,
    }
    run_persist_stage(
        session_factory=session_factory,
        learner=learner,
        session_id=sid,
        stage4=stage4,
        stage5={"edits": []},
        stage6={"findings": [finding]},
        grammar=settings.grammar,
        gmap_version="gmap.v2",
    )
    with session_factory() as db:
        obs = db.scalars(
            select(Observation).where(Observation.detector == "gec.corrector_vote")
        ).one()
        assert obs.scaffold == "S1"
        assert obs.context == "conversation"


def test_persist_detector_idempotent_after_gec(session_factory: sessionmaker[Session]) -> None:
    settings = load_settings()
    clock = FixedClock(datetime(2026, 6, 1, 12, tzinfo=UTC))
    learner = LearnerService(session_factory, clock)
    with session_factory() as db:
        u = User(created_at="2026-06-01T12:00:00Z")
        db.add(u)
        db.flush()
        uid = int(u.id)
        s = SessionRow(user_id=uid, mode="conversation", status="analyzing")
        db.add(s)
        db.commit()
        sid = int(s.id)
        turn = Turn(
            session_id=sid,
            idx=0,
            speaker="learner",
            text_display="Yesterday I walked home.",
            text_verbatim="Yesterday I walked home.",
        )
        db.add(turn)
        db.commit()
        tid = int(turn.id)

    stage4 = {
        "turns": [
            {
                "turn_id": tid,
                "idx": 0,
                "stage1_tokens": ["yesterday", "i", "walked", "home"],
            }
        ],
        "sentences": [
            {
                "turn_id": tid,
                "sent_idx": 0,
                "text": "Yesterday I walked home.",
                "edits": [],
                "n_valid_samples": 3,
                "sent_token_offset": 0,
            }
        ],
        "prompt_version": "gec.v1",
        "model": "fake",
    }
    stage6 = {"findings": []}
    first = run_persist_stage(
        session_factory=session_factory,
        learner=learner,
        session_id=sid,
        stage4=stage4,
        stage5={"edits": []},
        stage6=stage6,
        grammar=settings.grammar,
        gmap_version="gmap.v2",
    )
    cu_count = sum(
        1
        for oid in first["observation_ids"]
        if True
    )
    with session_factory() as db:
        cu_rows = db.scalars(
            select(Observation).where(Observation.detector == DETECTOR_CORRECT_USE)
        ).all()
        assert len(cu_rows) >= 1
    second = run_persist_stage(
        session_factory=session_factory,
        learner=learner,
        session_id=sid,
        stage4=stage4,
        stage5={"edits": []},
        stage6=stage6,
        grammar=settings.grammar,
        gmap_version="gmap.v2",
    )
    with session_factory() as db:
        cu_rows2 = db.scalars(
            select(Observation).where(Observation.detector == DETECTOR_CORRECT_USE)
        ).all()
        assert len(cu_rows2) == len(cu_rows)
    assert second["inserted"] is False
    del cu_count