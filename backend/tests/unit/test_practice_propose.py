from __future__ import annotations

import ast
import json
from datetime import UTC, datetime
from pathlib import Path

import pytest
import yaml
from sqlalchemy.orm import sessionmaker

from backend.core.clock import FixedClock
from backend.core.config import load_settings
from backend.learner.concepts import load_concepts, sync_concepts
from backend.learner.service import LearnerService
from backend.practice.engine import PracticeEngine
from backend.practice.propose import (
    PracticeProposer,
    item_served_hash,
    load_practice_propose_prompts,
    speak_free_contains_form_name,
)
from backend.storage.db import create_engine_for_settings, run_migrations
from backend.storage.models import PracticeRun, User
from backend.storage.models import Session as SessionRow

_MINI_CARD_PATH = (
    Path(__file__).resolve().parent.parent / "fixtures" / "cards" / "practice_mini.yaml"
)
_CONCEPT = "gram.verb.past_simple"
_CLOCK = FixedClock(datetime(2026, 6, 1, 12, 0, 0, tzinfo=UTC))


def _fake_guard() -> dict:
    return {
        "edit_count": 0,
        "model": "fake",
        "prompt_version": "practice_propose.v1",
        "card_version": "1",
    }


def _generated_choose() -> dict:
    return {
        "type": "choose",
        "scaffold": "S3",
        "difficulty": 2,
        "prompt": "Pick the sentence with a finished-time past verb.",
        "instructions": "Choose one.",
        "hint": "Look at yesterday.",
        "options": [
            {"text": "I see him yesterday.", "keyed": False},
            {"text": "I saw him yesterday.", "keyed": True},
        ],
        "guard_json": _fake_guard(),
    }


def _generated_fill() -> dict:
    return {
        "type": "fill",
        "scaffold": "S2",
        "difficulty": 2,
        "prompt": "They _____ (walk) home an hour ago.",
        "instructions": "One word.",
        "hint": "Finished time needs past.",
        "accepted_answers": ["walked"],
        "distractors": ["walk"],
        "guard_json": _fake_guard(),
    }


def _generated_speak_guided() -> dict:
    return {
        "type": "speak_guided",
        "scaffold": "S2",
        "difficulty": 2,
        "prompt": "Say what you bought at the market last Sunday.",
        "hint": "Last Sunday is over; use bought not buy.",
        "correct_sentence": "I bought fruit last Sunday.",
        "guard_json": _fake_guard(),
    }


def _generated_speak_free() -> dict:
    return {
        "type": "speak_free",
        "scaffold": "S1",
        "difficulty": 1,
        "prompt": "Describe a meal you enjoyed recently.",
        "hint": "Give a few details.",
        "correct_sentence": "I enjoyed biryani at my cousin's house last Friday.",
        "guard_json": _fake_guard(),
    }


def _generated_error_spot(suffix: str = "a") -> dict:
    return {
        "type": "error_spot",
        "scaffold": "S3",
        "difficulty": 2,
        "prompt": f"Spot the verb mistake ({suffix}).",
        "instructions": "Type the corrected sentence.",
        "hint": "Yesterday needs a past verb.",
        "incorrect_sentence": f"My brother go home yesterday {suffix}.",
        "error_category": "R:VERB:TENSE",
        "correct_sentence": f"My brother went home yesterday {suffix}.",
    }


@pytest.fixture
def propose_stack(tmp_path, monkeypatch):
    data = tmp_path / "data"
    data.mkdir()
    monkeypatch.setenv("ENGLISH_COACH_DATA_DIR", str(data))

    with _MINI_CARD_PATH.open(encoding="utf-8") as fh:
        mini_card = yaml.safe_load(fh)
    mini_card["explain"]["forms"] = {
        "regular": "add -ed",
        "irregular": "memorize",
        "past simple": "use for finished time",
    }

    def _fake_card(concept_id: str):
        if concept_id == _CONCEPT:
            merged = dict(mini_card)
            merged["id"] = _CONCEPT
            return merged
        return None

    monkeypatch.setattr("backend.practice.engine.load_concept_card", _fake_card)
    monkeypatch.setattr("backend.practice.items.load_concept_card", _fake_card)

    settings = load_settings()
    run_migrations(settings)
    engine = create_engine_for_settings(settings)
    factory = sessionmaker(bind=engine, autoflush=False)
    with factory() as db:
        sync_concepts(db, load_concepts())
    learner = LearnerService(factory, _CLOCK)
    yield factory, learner, mini_card
    engine.dispose()


def _practice_with_proposer(
    factory: sessionmaker,
    learner: LearnerService,
    *,
    propose_llm,
    corrector=None,
    settings=None,
) -> PracticeEngine:
    proposer = PracticeProposer(
        session_factory=factory,
        clock=_CLOCK,
        propose_llm=propose_llm,
        corrector=corrector,
        prompts=load_practice_propose_prompts(),
    )
    data_dir = settings.data_dir if settings else load_settings().data_dir
    return PracticeEngine(
        factory,
        _CLOCK,
        learner,
        data_dir=data_dir,
        practice_proposer=proposer,
    )


def _user_session(factory: sessionmaker) -> tuple[int, int]:
    with factory() as db:
        user = User(created_at="2026-06-01T12:00:00Z")
        db.add(user)
        db.flush()
        sess = SessionRow(
            user_id=user.id,
            mode="practice",
            status="active",
            started_at="2026-06-01T12:00:00Z",
            concept_id=_CONCEPT,
        )
        db.add(sess)
        db.commit()
        return int(user.id), int(sess.id)


def test_fake_propose_queues_generated_and_logs_hashes(propose_stack) -> None:
    factory, learner, _mini = propose_stack
    payload_items = [
        _generated_choose(),
        _generated_fill(),
        _generated_speak_guided(),
        _generated_speak_free(),
    ]

    async def _llm(_user: str, _schema: dict | None) -> str:
        return json.dumps({"items": payload_items})

    practice = _practice_with_proposer(factory, learner, propose_llm=_llm)
    user_id, session_id = _user_session(factory)
    run_id = practice.create_run(
        user_id,
        session_id=session_id,
        concept_id=_CONCEPT,
        personal_items=[],
    )
    with factory() as db:
        run = db.get(PracticeRun, run_id)
        assert run is not None
        runtime = json.loads(run.item_queue_json or "{}")
        log = json.loads(run.stage_log_json or "[]")
    sources = {q["source"] for q in runtime["controlled_queue"]}
    assert "generated" in sources
    assert any(q["source"] == "generated" for q in runtime["guided_queue"])
    assert runtime["transfer_queue"][0]["source"] == "generated"
    hash_events = [e for e in log if e.get("event") == "served_hashes"]
    assert len(hash_events) == 1
    assert len(hash_events[0]["hashes"]) >= 1


def test_second_run_drops_duplicate_hashes_uses_seeds(propose_stack) -> None:
    factory, learner, mini = propose_stack
    choose = _generated_choose()

    async def _llm(_user: str, _schema: dict | None) -> str:
        return json.dumps({"items": [choose]})

    practice = _practice_with_proposer(factory, learner, propose_llm=_llm)
    user_id, session_id = _user_session(factory)
    run_id_1 = practice.create_run(
        user_id,
        session_id=session_id,
        concept_id=_CONCEPT,
        personal_items=[],
    )
    with factory() as db:
        run1 = db.get(PracticeRun, run_id_1)
        assert run1 is not None
        run1.ended_at = "2026-06-01T12:10:00Z"
        db.commit()

    with factory() as db:
        sess2 = SessionRow(
            user_id=user_id,
            mode="practice",
            status="active",
            started_at="2026-06-01T12:05:00Z",
            concept_id=_CONCEPT,
        )
        db.add(sess2)
        db.commit()
        session_id_2 = int(sess2.id)
    run_id_2 = practice.create_run(
        user_id,
        session_id=session_id_2,
        concept_id=_CONCEPT,
        personal_items=[],
    )
    with factory() as db:
        run2 = db.get(PracticeRun, run_id_2)
        runtime = json.loads(run2.item_queue_json or "{}")
        log = json.loads(run2.stage_log_json or "[]")
    assert not any(q["source"] == "generated" for q in runtime["controlled_queue"])
    assert any(
        e.get("event") == "propose_drop" and e.get("guard") == "unique" for e in log
    )
    seed_ids = {str(i["id"]) for i in mini["exercises"]["seed_items"]}
    queued_seed = {
        q["seed_id"] for q in runtime["controlled_queue"] if q["source"] == "curated"
    }
    assert queued_seed & seed_ids


def test_timeout_and_invalid_json_fail_closed_to_seeds(propose_stack, monkeypatch) -> None:
    factory, learner, _mini = propose_stack

    async def _timeout(_user: str, _schema: dict | None) -> str:
        import asyncio

        await asyncio.sleep(0.05)
        return json.dumps({"items": [_generated_choose()]})

    monkeypatch.setattr("backend.practice.propose.PRACTICE_PROPOSE_WALL_S", 0.001)
    practice = _practice_with_proposer(factory, learner, propose_llm=_timeout)
    user_id, session_id = _user_session(factory)
    run_id = practice.create_run(
        user_id,
        session_id=session_id,
        concept_id=_CONCEPT,
        personal_items=[],
    )
    with factory() as db:
        run = db.get(PracticeRun, run_id)
        runtime = json.loads(run.item_queue_json or "{}")
    assert all(q["source"] == "curated" for q in runtime["controlled_queue"])

    async def _bad(_user: str, _schema: dict | None) -> str:
        return "not-json"

    practice2 = _practice_with_proposer(factory, learner, propose_llm=_bad)
    user_id2, session_id2 = _user_session(factory)
    run_id2 = practice2.create_run(
        user_id2,
        session_id=session_id2,
        concept_id=_CONCEPT,
        personal_items=[],
    )
    with factory() as db:
        run2 = db.get(PracticeRun, run_id2)
        runtime2 = json.loads(run2.item_queue_json or "{}")
    assert all(q["source"] == "curated" for q in runtime2["controlled_queue"])


def test_g4_leak_drops_generated_still_creates_run(propose_stack) -> None:
    factory, learner, _mini = propose_stack
    leaked = _generated_choose()
    leaked["prompt"] = "The answer is I saw him yesterday."

    async def _llm(_user: str, _schema: dict | None) -> str:
        return json.dumps({"items": [leaked]})

    practice = _practice_with_proposer(factory, learner, propose_llm=_llm)
    user_id, session_id = _user_session(factory)
    run_id = practice.create_run(
        user_id,
        session_id=session_id,
        concept_id=_CONCEPT,
        personal_items=[],
    )
    with factory() as db:
        run = db.get(PracticeRun, run_id)
        runtime = json.loads(run.item_queue_json or "{}")
        log = json.loads(run.stage_log_json or "[]")
    assert run is not None
    assert runtime["controlled_queue"]
    assert not any(q["source"] == "generated" for q in runtime["controlled_queue"])
    assert any(e.get("event") == "propose_drop" for e in log)


def test_at_most_two_corrector_calls(propose_stack) -> None:
    factory, learner, _mini = propose_stack
    calls: list[str] = []

    async def _corrector(sentence: str) -> str:
        calls.append(sentence)
        return json.dumps({"corrected": sentence})

    async def _llm(_user: str, _schema: dict | None) -> str:
        items = [
            _generated_error_spot("one"),
            _generated_error_spot("two"),
            _generated_error_spot("three"),
        ]
        return json.dumps({"items": items})

    practice = _practice_with_proposer(
        factory,
        learner,
        propose_llm=_llm,
        corrector=_corrector,
    )
    user_id, session_id = _user_session(factory)
    practice.create_run(
        user_id,
        session_id=session_id,
        concept_id=_CONCEPT,
        personal_items=[],
    )
    assert len(calls) == 2


def test_speak_free_generated_prompt_excludes_form_name(propose_stack) -> None:
    _factory, _learner, mini = propose_stack
    mini["explain"]["forms"] = {"past simple": "finished-time verb"}
    bad = _generated_speak_free()
    bad["prompt"] = "Use past simple to describe your weekend."
    assert speak_free_contains_form_name(bad, mini)

    async def _llm(_user: str, _schema: dict | None) -> str:
        return json.dumps({"items": [bad]})

    practice = _practice_with_proposer(_factory, _learner, propose_llm=_llm)
    user_id, session_id = _user_session(_factory)
    run_id = practice.create_run(
        user_id,
        session_id=session_id,
        concept_id=_CONCEPT,
        personal_items=[],
    )
    with _factory() as db:
        run = db.get(PracticeRun, run_id)
        runtime = json.loads(run.item_queue_json or "{}")
    free = runtime["transfer_queue"][0]
    assert "past simple" not in free["payload"]["prompt"].casefold()
    assert free["source"] == "curated"


def test_propose_module_does_not_import_learner_writes() -> None:
    root = Path(__file__).resolve().parents[2] / "practice" / "propose.py"
    tree = ast.parse(root.read_text(encoding="utf-8"))
    imports = [
        (node.module or "")
        for node in tree.body
        if isinstance(node, ast.ImportFrom) and node.module
    ]
    assert not any(m.startswith("backend.learner") for m in imports)


def test_item_served_hash_stable() -> None:
    item = _generated_choose()
    h1 = item_served_hash(item)
    h2 = item_served_hash(item)
    assert h1 == h2