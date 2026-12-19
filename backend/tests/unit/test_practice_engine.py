from __future__ import annotations

import json
from datetime import UTC, datetime
from pathlib import Path

import pytest
import yaml
from sqlalchemy import func, select
from sqlalchemy.orm import sessionmaker

from backend.core.clock import FixedClock
from backend.core.config import load_settings
from backend.core.errors import Conflict, NotFound
from backend.learner.concepts import load_concepts, sync_concepts
from backend.learner.schemas import NewObservation, ObservationDetail
from backend.learner.service import LearnerService
from backend.practice.engine import ItemStep, PracticeEngine
from backend.practice.evaluator import correct_answer_text, score_text_answer
from backend.practice.items import stable_item_id
from backend.storage.db import create_engine_for_settings, run_migrations
from backend.storage.models import Attempt, Observation, PracticeRun, Review, User
from backend.storage.models import Session as SessionRow

_REPO = Path(__file__).resolve().parents[3]
_MINI_CARD_PATH = (
    Path(__file__).resolve().parent.parent / "fixtures" / "cards" / "practice_mini.yaml"
)
_CONCEPT = "gram.verb.past_simple"
_CLOCK = FixedClock(datetime(2026, 6, 1, 12, 0, 0, tzinfo=UTC))
_STAGES = (
    "diagnose",
    "teach",
    "noticing",
    "controlled",
    "guided",
    "transfer",
    "verdict",
    "abandoned",
)


@pytest.fixture
def practice_stack(tmp_path, monkeypatch):
    data = tmp_path / "data"
    data.mkdir()
    monkeypatch.setenv("ENGLISH_COACH_DATA_DIR", str(data))

    with _MINI_CARD_PATH.open(encoding="utf-8") as fh:
        mini_card = yaml.safe_load(fh)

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
    practice = PracticeEngine(factory, _CLOCK, learner, data_dir=settings.data_dir)
    yield practice, learner, factory, mini_card
    engine.dispose()


def _user_id(factory: sessionmaker) -> int:
    with factory() as db:
        row = User(created_at="2026-06-01T12:00:00Z")
        db.add(row)
        db.commit()
        return int(row.id)


def _session_id(factory: sessionmaker, user_id: int) -> int:
    with factory() as db:
        sess = SessionRow(
            user_id=user_id,
            mode="practice",
            status="active",
            started_at="2026-06-01T12:00:00Z",
            concept_id=_CONCEPT,
        )
        db.add(sess)
        db.commit()
        return int(sess.id)


def _create_run(
    practice: PracticeEngine,
    factory: sessionmaker,
    *,
    personal=None,
) -> tuple[int, int]:
    user_id = _user_id(factory)
    session_id = _session_id(factory, user_id)
    run_id = practice.create_run(
        user_id,
        session_id=session_id,
        concept_id=_CONCEPT,
        personal_items=personal,
    )
    return user_id, run_id


def _error_obs(session_id: int) -> NewObservation:
    return NewObservation(
        concept_id=_CONCEPT,
        kind="error",
        context="conversation",
        scaffold="S0",
        status="confirmed",
        confidence=0.9,
        session_id=session_id,
        original_text="I goed home.",
        corrected_text="I went home.",
        detail=ObservationDetail(confirmed_by=["samples_2of3"]),
    )


def _submit_correct_for_item(
    practice: PracticeEngine,
    user_id: int,
    run_id: int,
    step: ItemStep,
    mini: dict,
) -> None:
    seed = next(
        i for i in mini["exercises"]["seed_items"] if stable_item_id(str(i["id"])) == step.item_id
    )
    answer = correct_answer_text(seed)
    assert answer
    practice.submit_attempt(user_id, run_id, step.item_id, answer)


def test_evaluator_normalised_match(practice_stack) -> None:
    _, _, _, mini = practice_stack
    choose = next(i for i in mini["exercises"]["seed_items"] if i["id"] == "mini_choose_1")
    assert score_text_answer(choose, "I WENT yesterday.") is True
    fill = next(i for i in mini["exercises"]["seed_items"] if i["id"] == "mini_fill_1")
    assert score_text_answer(fill, "visited") is True


def test_noticing_skipped_without_own_errors(practice_stack) -> None:
    practice, _, factory, _ = practice_stack
    user_id, run_id = _create_run(practice, factory)
    practice.advance(user_id, run_id, "start")
    practice.advance(user_id, run_id, "continue")
    with factory() as db:
        run = db.get(PracticeRun, run_id)
        assert run is not None
        assert run.stage == "controlled"
        runtime = json.loads(run.item_queue_json or "{}")
        assert runtime.get("skipped_noticing") is True


def test_noticing_shown_with_own_errors(practice_stack) -> None:
    practice, learner, factory, _ = practice_stack
    user_id = _user_id(factory)
    sess_id = _session_id(factory, user_id)
    learner.add_observations([_error_obs(sess_id)])
    session_id = _session_id(factory, user_id)
    run_id = practice.create_run(
        user_id,
        session_id=session_id,
        concept_id=_CONCEPT,
    )
    practice.advance(user_id, run_id, "start")
    practice.advance(user_id, run_id, "continue")
    step = practice.get_step(user_id, run_id)
    assert step.kind == "noticing"
    assert len(step.pairs) >= 1


def test_ladder_first_try_credit_one(practice_stack) -> None:
    practice, _, factory, mini = practice_stack
    user_id, run_id = _create_run(practice, factory)
    practice.advance(user_id, run_id, "start")
    practice.advance(user_id, run_id, "continue")

    item_id = stable_item_id("mini_choose_1")
    step = practice.get_step(user_id, run_id)
    assert step.kind == "item"
    assert step.item_id == item_id
    seed = next(i for i in mini["exercises"]["seed_items"] if i["id"] == "mini_choose_1")
    answer = correct_answer_text(seed)
    assert answer
    result = practice.submit_attempt(user_id, run_id, item_id, answer)
    assert result.outcome == "correct"
    assert result.credit == 1.0
    assert result.rung == 1

    with factory() as db:
        attempt = db.scalars(select(Attempt).where(Attempt.practice_run_id == run_id)).first()
        assert attempt is not None
        assert attempt.credit == 1.0
        assert attempt.ladder_rung == 1
        obs = db.get(Observation, attempt.observation_id)
        assert obs is not None
        detail = json.loads(obs.detail_json or "{}")
        assert detail.get("ladder_rung") == 1


def test_ladder_credits_and_single_observation(practice_stack) -> None:
    practice, _, factory, mini = practice_stack
    user_id, run_id = _create_run(practice, factory)
    practice.advance(user_id, run_id, "start")
    practice.advance(user_id, run_id, "continue")

    item_id = stable_item_id("mini_choose_1")
    step = practice.get_step(user_id, run_id)
    assert step.kind == "item"
    assert step.item_id == item_id

    r1 = practice.submit_attempt(user_id, run_id, item_id, "wrong")
    assert r1.outcome == "retry"
    assert r1.feedback is not None
    assert r1.feedback.kind == "prompt"

    r2 = practice.submit_attempt(user_id, run_id, item_id, "I went yesterday.")
    assert r2.outcome == "correct"
    assert r2.credit == 0.6
    assert r2.rung == 2

    with factory() as db:
        obs_count = db.scalar(
            select(func.count())
            .select_from(Observation)
            .where(Observation.detector == "practice.item"),
        )
        assert obs_count == 1
        attempt = db.scalars(select(Attempt).where(Attempt.practice_run_id == run_id)).first()
        assert attempt is not None
        assert attempt.credit == 0.6


def test_ladder_rung3_credit_and_requeue_once(practice_stack) -> None:
    practice, _, factory, mini = practice_stack
    user_id, run_id = _create_run(practice, factory)
    practice.advance(user_id, run_id, "start")
    practice.advance(user_id, run_id, "continue")
    item_id = stable_item_id("mini_choose_1")
    practice.get_step(user_id, run_id)
    practice.submit_attempt(user_id, run_id, item_id, "wrong1")
    practice.submit_attempt(user_id, run_id, item_id, "wrong2")
    r3 = practice.submit_attempt(user_id, run_id, item_id, "wrong3")
    assert r3.credit == 0.2
    assert r3.rung == 3

    seen_again = False
    for _ in range(20):
        step = practice.get_step(user_id, run_id)
        if step.kind == "item" and step.item_id == item_id:
            if seen_again:
                pytest.fail("item re-queued more than once")
            seen_again = True
            practice.submit_attempt(user_id, run_id, item_id, "I went yesterday.")
        elif step.kind == "item" and step.spoken:
            practice.pass_spoken_item(user_id, run_id, step.item_id)
        elif step.kind == "item":
            _submit_correct_for_item(practice, user_id, run_id, step, mini)
        elif step.kind == "verdict":
            break
        else:
            pytest.fail(f"unexpected step {step.kind}")
    assert seen_again is True


def test_rung3_requeue_at_most_once_per_item(practice_stack) -> None:
    practice, _, factory, mini = practice_stack
    user_id, run_id = _create_run(practice, factory)
    practice.advance(user_id, run_id, "start")
    practice.advance(user_id, run_id, "continue")
    item_id = stable_item_id("mini_choose_1")

    def _fail_rung3(iid: int) -> None:
        practice.get_step(user_id, run_id)
        practice.submit_attempt(user_id, run_id, iid, "bad1")
        practice.submit_attempt(user_id, run_id, iid, "bad2")
        practice.submit_attempt(user_id, run_id, iid, "bad3")

    _fail_rung3(item_id)
    with factory() as db:
        run = db.get(PracticeRun, run_id)
        runtime = json.loads(run.item_queue_json or "{}")
        assert item_id in runtime.get("requeued_item_ids", [])
    appearances = 1
    for _ in range(30):
        step = practice.get_step(user_id, run_id)
        if step.kind == "verdict":
            break
        if step.kind != "item":
            pytest.fail(f"unexpected step {step.kind}")
        if step.item_id == item_id:
            appearances += 1
            if appearances > 2:
                pytest.fail("item appeared more than twice in controlled stage")
            _fail_rung3(item_id)
            if appearances == 2:
                with factory() as db:
                    run = db.get(PracticeRun, run_id)
                    runtime = json.loads(run.item_queue_json or "{}")
                    pending = [q["item_id"] for q in runtime.get("stage_requeue") or []]
                    assert item_id not in pending
        elif step.spoken:
            practice.pass_spoken_item(user_id, run_id, step.item_id)
        else:
            _submit_correct_for_item(practice, user_id, run_id, step, mini)
    assert appearances == 2


def test_guard_drop_logged(practice_stack) -> None:
    practice, _, factory, _ = practice_stack
    bad_personal = {
        "id": "personal_bad",
        "type": "choose",
        "scaffold": "S3",
        "difficulty": 2,
        "prompt": "Bad item",
        "options": [{"text": "A", "keyed": True}, {"text": "B", "keyed": True}],
        "guard_json": {
            "edit_count": 0,
            "model": "qwen3:4b-instruct",
            "prompt_version": "corrector.v1",
            "card_version": "1",
        },
    }
    user_id, run_id = _create_run(practice, factory, personal=[bad_personal])
    with factory() as db:
        run = db.get(PracticeRun, run_id)
        log = json.loads(run.stage_log_json or "[]")
        assert any(e.get("event") == "guard_drop" for e in log)


def test_get_step_preserves_try_no_after_wrong_attempt(practice_stack) -> None:
    practice, _, factory, mini = practice_stack
    user_id, run_id = _create_run(practice, factory)
    practice.advance(user_id, run_id, "start")
    practice.advance(user_id, run_id, "continue")
    error_id = stable_item_id("mini_error_1")
    seed = next(i for i in mini["exercises"]["seed_items"] if i["id"] == "mini_error_1")
    found = False
    for _ in range(25):
        step = practice.get_step(user_id, run_id)
        assert step.kind == "item"
        if step.item_id == error_id:
            found = True
            wrong = practice.submit_attempt(user_id, run_id, error_id, "still wrong")
            assert wrong.outcome == "retry"
            with factory() as db:
                run = db.get(PracticeRun, run_id)
                runtime = json.loads(run.item_queue_json or "{}")
                assert runtime["active"]["try_no"] == 2
            practice.get_step(user_id, run_id)
            with factory() as db:
                run = db.get(PracticeRun, run_id)
                runtime = json.loads(run.item_queue_json or "{}")
                assert runtime["active"]["try_no"] == 2
            correct = practice.submit_attempt(
                user_id,
                run_id,
                error_id,
                seed["correct_sentence"],
            )
            assert correct.outcome == "correct"
            break
        if step.spoken:
            practice.pass_spoken_item(user_id, run_id, step.item_id)
        else:
            _submit_correct_for_item(practice, user_id, run_id, step, mini)
    assert found


def test_transform_item_step_includes_stimulus_not_answers(practice_stack) -> None:
    from backend.api.practice import _step_to_api
    from backend.practice.engine import _queue_item_to_dict
    from backend.practice.items import PracticeQueueItem

    practice, _, factory, mini = practice_stack
    seed = next(i for i in mini["exercises"]["seed_items"] if i["id"] == "mini_transform_1")
    item = PracticeQueueItem(
        item_id=stable_item_id("mini_transform_1"),
        seed_id="mini_transform_1",
        item_type="transform",
        scaffold="S2",
        source="curated",
        payload=seed,
    )
    user_id, run_id = _create_run(practice, factory)
    with factory() as db:
        run = db.get(PracticeRun, run_id)
        assert run is not None
        run.stage = "controlled"
        _, runtime, card = practice._load(db, user_id, run_id)  # noqa: SLF001
        runtime.controlled_queue = [_queue_item_to_dict(item)]
        runtime.controlled_index = 0
        step = practice._item_step(db, run, runtime, card, "controlled")  # noqa: SLF001
    assert step.item_id == item.item_id
    assert step.item_type == "transform"
    assert step.incorrect_sentence == seed["incorrect_sentence"]
    api_body = _step_to_api(step)
    assert api_body["incorrect_sentence"] == seed["incorrect_sentence"]
    assert "correct_sentence" not in api_body
    assert "hint" not in api_body
    assert "accepted_answers" not in api_body


def test_error_spot_item_step_includes_stimulus_not_answers(practice_stack) -> None:
    from backend.api.practice import _step_to_api

    practice, _, factory, mini = practice_stack
    user_id, run_id = _create_run(practice, factory)
    practice.advance(user_id, run_id, "start")
    practice.advance(user_id, run_id, "continue")
    error_id = stable_item_id("mini_error_1")
    seed = next(i for i in mini["exercises"]["seed_items"] if i["id"] == "mini_error_1")
    found = False
    for _ in range(25):
        step = practice.get_step(user_id, run_id)
        assert step.kind == "item"
        if step.item_id == error_id:
            found = True
            assert step.item_type == "error_spot"
            assert step.incorrect_sentence == seed["incorrect_sentence"]
            assert step.instructions == seed["instructions"]
            api_body = _step_to_api(step)
            assert api_body["incorrect_sentence"] == seed["incorrect_sentence"]
            assert api_body["instructions"] == seed["instructions"]
            assert "correct_sentence" not in api_body
            assert "hint" not in api_body
            assert "accepted_answers" not in api_body
            assert "keyed" not in json.dumps(api_body)
            wrong = practice.submit_attempt(user_id, run_id, error_id, "still wrong")
            assert wrong.outcome == "retry"
            assert wrong.feedback is not None
            assert wrong.feedback.kind == "prompt"
            wrong2 = practice.submit_attempt(user_id, run_id, error_id, "still wrong again")
            assert wrong2.outcome == "retry"
            assert wrong2.feedback is not None
            assert wrong2.feedback.kind == "hint"
            assert wrong2.feedback.text == seed["hint"]
            break
        if step.spoken:
            practice.pass_spoken_item(user_id, run_id, step.item_id)
        else:
            _submit_correct_for_item(practice, user_id, run_id, step, mini)
    assert found


def test_speak_guided_wrong_feedback_uses_item_hint_or_form_clue(practice_stack) -> None:
    from backend.practice.items import PracticeQueueItem

    practice, _, _, mini = practice_stack

    raw = next(i for i in mini["exercises"]["seed_items"] if i["id"] == "mini_speak_guided_1")
    item = PracticeQueueItem(
        item_id=stable_item_id("mini_speak_guided_1"),
        seed_id="mini_speak_guided_1",
        item_type="speak_guided",
        scaffold="S2",
        source="curated",
        payload=dict(raw),
    )
    ladder = (mini.get("ladder") or {}).get("prompt") or {}
    form_clue = ladder["speak_guided"]

    first = practice._wrong_feedback(item, mini, 1)  # noqa: SLF001
    assert first.kind == "prompt"
    assert first.text == form_clue
    assert form_clue != raw["prompt"]

    second = practice._wrong_feedback(item, mini, 2)  # noqa: SLF001
    assert second.kind == "hint"
    assert second.text == raw["hint"]
    assert second.text

    bare = dict(raw)
    bare.pop("hint", None)
    item_no_hint = PracticeQueueItem(
        item_id=item.item_id,
        seed_id=item.seed_id,
        item_type=item.item_type,
        scaffold=item.scaffold,
        source=item.source,
        payload=bare,
    )
    fallback = practice._wrong_feedback(item_no_hint, mini, 2)  # noqa: SLF001
    assert fallback.kind == "hint"
    assert fallback.text == form_clue
    assert fallback.text


def test_speak_free_no_form_hint(practice_stack) -> None:
    practice, _, _, mini = practice_stack
    from backend.practice.items import PracticeQueueItem

    raw = next(i for i in mini["exercises"]["seed_items"] if i["id"] == "mini_speak_free_1")
    item = PracticeQueueItem(
        item_id=stable_item_id("mini_speak_free_1"),
        seed_id="mini_speak_free_1",
        item_type="speak_free",
        scaffold="S1",
        source="curated",
        payload=raw,
    )
    fb = practice._wrong_feedback(item, mini, 2)  # noqa: SLF001
    assert fb.kind == "prompt"
    assert raw["hint"] not in fb.text


def test_text_only_verdict_needs_more(practice_stack) -> None:
    practice, _, factory, mini = practice_stack
    user_id, run_id = _create_run(practice, factory)
    practice.advance(user_id, run_id, "start")
    practice.advance(user_id, run_id, "continue")
    _run_all_text_then_skip_spoken(practice, user_id, run_id, mini)
    step = practice.get_step(user_id, run_id)
    assert step.kind == "verdict"
    assert step.verdict == "needs_more"
    with factory() as db:
        run = db.get(PracticeRun, run_id)
        assert run is not None
        assert run.verdict == "needs_more"
        assert run.verdict != "mastered"


def test_three_consecutive_rung3_needs_more(practice_stack) -> None:
    practice, _, factory, _ = practice_stack
    user_id, run_id = _create_run(practice, factory)
    practice.advance(user_id, run_id, "start")
    practice.advance(user_id, run_id, "continue")

    fails = 0
    while fails < 3:
        step = practice.get_step(user_id, run_id)
        if step.kind != "item" or step.spoken:
            break
        practice.submit_attempt(user_id, run_id, step.item_id, "x1")
        practice.submit_attempt(user_id, run_id, step.item_id, "x2")
        practice.submit_attempt(user_id, run_id, step.item_id, "x3")
        fails += 1

    with factory() as db:
        run = db.get(PracticeRun, run_id)
        assert run is not None
        assert run.stage == "verdict"
        assert run.verdict == "needs_more"


def test_end_from_each_stage_abandoned(practice_stack) -> None:
    practice, learner, factory, mini = practice_stack

    def _reach_stage(target: str, user_id: int, run_id: int) -> None:
        practice.advance(user_id, run_id, "start")
        practice.advance(user_id, run_id, "continue")
        if target == "controlled":
            return
        for _ in range(60):
            step = practice.get_step(user_id, run_id)
            if step.kind == "verdict":
                pytest.fail("run finished before target stage")
            if step.kind != "item":
                pytest.fail(f"unexpected step {step.kind}")
            if step.spoken and target in ("guided", "transfer"):
                if step.stage == target:
                    return
                practice.pass_spoken_item(user_id, run_id, step.item_id)
            elif step.spoken:
                practice.pass_spoken_item(user_id, run_id, step.item_id)
            else:
                _submit_correct_for_item(practice, user_id, run_id, step, mini)
            if step.stage == target and not step.spoken:
                return

    for stage_name in ("diagnose", "teach", "noticing", "controlled", "guided", "transfer"):
        user_id, run_id = _create_run(practice, factory)
        if stage_name == "diagnose":
            pass
        elif stage_name == "teach":
            practice.advance(user_id, run_id, "start")
        elif stage_name == "noticing":
            sess = _session_id(factory, user_id)
            learner.add_observations([_error_obs(sess)])
            practice.advance(user_id, run_id, "start")
            practice.advance(user_id, run_id, "continue")
        elif stage_name in ("controlled", "guided", "transfer"):
            _reach_stage(stage_name, user_id, run_id)
        abandoned = practice.end_run(user_id, run_id)
        assert abandoned.kind == "abandoned"
        with factory() as db:
            run = db.get(PracticeRun, run_id)
            assert run is not None
            assert run.stage == "abandoned"


def test_adaptation_raise_skips_remaining_s3(practice_stack, monkeypatch) -> None:
    from backend.learner.mastery import PracticeAdaptation

    monkeypatch.setattr(
        "backend.practice.engine.load_mastery_yaml",
        lambda: type(
            "Cfg",
            (),
            {
                "practice": PracticeAdaptation(
                    rolling_window=6,
                    raise_accuracy=0.85,
                    drop_accuracy=0.50,
                    queue_cap=12,
                    consecutive_rung3_fails=99,
                ),
                "thresholds": type("T", (), {"needs_practice_mean": 0.65})(),
            },
        )(),
    )
    practice, _, factory, mini = practice_stack
    user_id, run_id = _create_run(practice, factory)
    practice.advance(user_id, run_id, "start")
    practice.advance(user_id, run_id, "continue")

    completed = 0
    while completed < 6:
        step = practice.get_step(user_id, run_id)
        assert step.kind == "item"
        if step.spoken:
            practice.pass_spoken_item(user_id, run_id, step.item_id)
            continue
        _submit_correct_for_item(practice, user_id, run_id, step, mini)
        completed += 1

    with factory() as db:
        run = db.get(PracticeRun, run_id)
        runtime = json.loads(run.item_queue_json or "{}")
        remaining = runtime["controlled_queue"][runtime["controlled_index"] :]
        assert all(str(q.get("scaffold")) != "S3" for q in remaining)
        log = json.loads(run.stage_log_json or "[]")
        assert any(e.get("event") == "adaptation_raise" for e in log)


def test_adaptation_raise_serves_s2_after_trigger(practice_stack, monkeypatch) -> None:
    from backend.learner.mastery import PracticeAdaptation

    monkeypatch.setattr(
        "backend.practice.engine.load_mastery_yaml",
        lambda: type(
            "Cfg",
            (),
            {
                "practice": PracticeAdaptation(
                    rolling_window=6,
                    raise_accuracy=0.85,
                    drop_accuracy=0.50,
                    queue_cap=12,
                    consecutive_rung3_fails=99,
                ),
                "thresholds": type("T", (), {"needs_practice_mean": 0.65})(),
            },
        )(),
    )
    practice, _, factory, mini = practice_stack
    user_id, run_id = _create_run(practice, factory)
    practice.advance(user_id, run_id, "start")
    practice.advance(user_id, run_id, "continue")

    s2_after_raise = stable_item_id("mini_fill_1")
    completed = 0
    while completed < 6:
        step = practice.get_step(user_id, run_id)
        assert step.kind == "item"
        assert str(step.scaffold) == "S3"
        _submit_correct_for_item(practice, user_id, run_id, step, mini)
        completed += 1

    step = practice.get_step(user_id, run_id)
    assert step.kind == "item"
    assert step.item_id == s2_after_raise
    assert step.scaffold == "S2"


def test_adaptation_drop_adds_s3_and_when_excerpt(practice_stack, monkeypatch) -> None:
    from backend.learner.mastery import PracticeAdaptation

    monkeypatch.setattr(
        "backend.practice.engine.load_mastery_yaml",
        lambda: type(
            "Cfg",
            (),
            {
                "practice": PracticeAdaptation(
                    rolling_window=6,
                    raise_accuracy=0.99,
                    drop_accuracy=0.50,
                    queue_cap=12,
                    consecutive_rung3_fails=99,
                ),
                "thresholds": type("T", (), {"needs_practice_mean": 0.65})(),
            },
        )(),
    )
    practice, _, factory, mini = practice_stack
    user_id, run_id = _create_run(practice, factory)
    practice.advance(user_id, run_id, "start")
    practice.advance(user_id, run_id, "continue")

    when_feedback = None
    completed = 0
    while completed < 6:
        step = practice.get_step(user_id, run_id)
        assert step.kind == "item"
        practice.submit_attempt(user_id, run_id, step.item_id, "x1")
        practice.submit_attempt(user_id, run_id, step.item_id, "x2")
        practice.submit_attempt(user_id, run_id, step.item_id, "x3")
        completed += 1
    next_step = practice.get_step(user_id, run_id)
    if next_step.kind == "item" and not next_step.spoken:
        retry = practice.submit_attempt(user_id, run_id, next_step.item_id, "bad")
        if retry.feedback and retry.feedback.when_excerpt:
            when_feedback = retry.feedback.when_excerpt

    with factory() as db:
        run = db.get(PracticeRun, run_id)
        log = json.loads(run.stage_log_json or "[]")
        assert any(e.get("event") == "adaptation_drop" for e in log)
    assert when_feedback is not None


def test_stage_transitions_through_verdict(practice_stack) -> None:
    practice, _, factory, mini = practice_stack
    user_id, run_id = _create_run(practice, factory)
    seen: list[str] = []
    step = practice.get_step(user_id, run_id)
    seen.append(step.kind)
    practice.advance(user_id, run_id, "start")
    step = practice.get_step(user_id, run_id)
    seen.append(step.kind)
    practice.advance(user_id, run_id, "continue")
    _run_all_text_then_skip_spoken(practice, user_id, run_id, mini)
    step = practice.get_step(user_id, run_id)
    seen.append(step.kind)
    assert "diagnose" in seen
    assert "teach" in seen
    assert step.kind == "verdict"


def _run_all_text_then_skip_spoken(
    practice: PracticeEngine,
    user_id: int,
    run_id: int,
    mini: dict,
) -> None:
    for _ in range(80):
        step = practice.get_step(user_id, run_id)
        if step.kind == "verdict":
            return
        if step.kind != "item":
            pytest.fail(f"expected item, got {step.kind}")
        if step.spoken:
            practice.pass_spoken_item(user_id, run_id, step.item_id)
        else:
            _submit_correct_for_item(practice, user_id, run_id, step, mini)
    pytest.fail("run did not reach verdict")


def test_advance_back_before_attempts(practice_stack) -> None:
    practice, learner, factory, _ = practice_stack
    user_id = _user_id(factory)
    sess_id = _session_id(factory, user_id)
    learner.add_observations([_error_obs(sess_id)])
    session_id = _session_id(factory, user_id)
    run_id = practice.create_run(
        user_id,
        session_id=session_id,
        concept_id=_CONCEPT,
    )
    practice.advance(user_id, run_id, "start")
    practice.advance(user_id, run_id, "continue")
    step = practice.get_step(user_id, run_id)
    assert step.kind == "noticing"
    practice.advance(user_id, run_id, "continue")
    step = practice.get_step(user_id, run_id)
    assert step.kind == "item"

    back = practice.advance(user_id, run_id, "back")
    assert back.kind == "noticing"
    status = practice.get_run_status(user_id, run_id)
    assert status["can_go_back"] is True

    back = practice.advance(user_id, run_id, "back")
    assert back.kind == "teach"
    back = practice.advance(user_id, run_id, "back")
    assert back.kind == "diagnose"
    status = practice.get_run_status(user_id, run_id)
    assert status["can_go_back"] is False


def test_advance_back_blocked_after_attempt(practice_stack) -> None:
    practice, _, factory, mini = practice_stack
    user_id, run_id = _create_run(practice, factory)
    practice.advance(user_id, run_id, "start")
    practice.advance(user_id, run_id, "continue")
    item_id = stable_item_id("mini_choose_1")
    practice.get_step(user_id, run_id)
    practice.submit_attempt(user_id, run_id, item_id, "wrong")
    status = practice.get_run_status(user_id, run_id)
    assert status["can_go_back"] is False

    with pytest.raises(Conflict):
        practice.advance(user_id, run_id, "back")


def test_back_skipped_noticing_returns_teach(practice_stack) -> None:
    practice, _, factory, _ = practice_stack
    user_id, run_id = _create_run(practice, factory)
    practice.advance(user_id, run_id, "start")
    practice.advance(user_id, run_id, "continue")
    practice.get_step(user_id, run_id)
    back = practice.advance(user_id, run_id, "back")
    assert back.kind == "teach"


def _observation_with_10b_review(
    factory: sessionmaker,
    user_id: int,
    *,
    original: str = "He go to school yesterday.",
    corrected: str = "He went to school yesterday.",
    personal_item: bool = True,
) -> int:
    with factory() as db:
        conv = SessionRow(
            user_id=user_id,
            mode="conversation",
            status="analyzed",
            started_at="2026-06-01T11:00:00Z",
            ended_at="2026-06-01T11:10:00Z",
        )
        db.add(conv)
        db.flush()
        obs = Observation(
            user_id=user_id,
            concept_id=_CONCEPT,
            kind="error",
            status="confirmed",
            context="conversation",
            scaffold="S0",
            session_id=conv.id,
            ts="2026-06-01T11:05:00Z",
            original_text=original,
            corrected_text=corrected,
            detail_json=json.dumps({"category_id": "R:VERB:TENSE"}),
        )
        db.add(obs)
        db.flush()
        obs_id = int(obs.id)
        focus = [
            {
                "rank": 1,
                "category_id": "R:VERB:TENSE",
                "concept_id": _CONCEPT,
                "personal_item": personal_item,
                "practise": {"concept_id": _CONCEPT, "observation_id": obs_id},
                "examples": [{"observation_id": obs_id, "corrected": corrected}],
            },
        ]
        db.add(
            Review(
                user_id=user_id,
                session_id=conv.id,
                content_json=json.dumps({"focus": focus}),
                generated_at="2026-06-01T11:15:00Z",
            ),
        )
        db.commit()
        return obs_id


def test_create_run_personal_error_spot_from_10b_observation(practice_stack) -> None:
    practice, _, factory, _ = practice_stack
    user_id = _user_id(factory)
    session_id = _session_id(factory, user_id)
    obs_id = _observation_with_10b_review(factory, user_id)
    quote = "He go to school yesterday."

    run_id = practice.create_run(
        user_id,
        session_id=session_id,
        concept_id=_CONCEPT,
        source_observation_id=obs_id,
    )
    with factory() as db:
        run = db.get(PracticeRun, run_id)
        assert run is not None
        runtime = json.loads(run.item_queue_json or "{}")
    controlled = runtime["controlled_queue"]
    assert controlled[0]["source"] == "personal_error"
    assert controlled[0]["payload"]["incorrect_sentence"] == quote
    assert controlled[0]["seed_id"] == f"personal:{obs_id}"


def test_create_run_without_observation_curated_only(practice_stack) -> None:
    practice, _, factory, _ = practice_stack
    user_id = _user_id(factory)
    session_id = _session_id(factory, user_id)
    run_id = practice.create_run(
        user_id,
        session_id=session_id,
        concept_id=_CONCEPT,
    )
    with factory() as db:
        run = db.get(PracticeRun, run_id)
        runtime = json.loads(run.item_queue_json or "{}")
    assert all(q["source"] == "curated" for q in runtime["controlled_queue"])


def test_create_run_other_users_observation_id_not_found(practice_stack) -> None:
    practice, _, factory, _ = practice_stack
    owner = _user_id(factory)
    other = _user_id(factory)
    obs_id = _observation_with_10b_review(factory, other)
    session_id = _session_id(factory, owner)
    with pytest.raises(NotFound):
        practice.create_run(
            owner,
            session_id=session_id,
            concept_id=_CONCEPT,
            source_observation_id=obs_id,
        )

