from __future__ import annotations

import io
import json
import wave
from datetime import UTC, datetime
from pathlib import Path

import pytest
import yaml
from sqlalchemy import select
from sqlalchemy.orm import sessionmaker

from backend.core.clock import FixedClock
from backend.core.config import load_settings
from backend.core.errors import Conflict, NotFound
from backend.learner.concepts import load_concepts, sync_concepts
from backend.learner.service import LearnerService
from backend.practice.engine import ItemStep, PracticeEngine
from backend.practice.evaluator import score_spoken_transcripts
from backend.practice.items import stable_item_id
from backend.storage.db import create_engine_for_settings, run_migrations
from backend.storage.models import Observation, PracticeRun, User
from backend.storage.models import Session as SessionRow
from backend.storage.temp_audio import (
    delete_practice_attempt_clip,
    practice_attempt_audio_relpath,
)

_REPO = Path(__file__).resolve().parents[3]
_MINI_CARD_PATH = (
    Path(__file__).resolve().parent.parent / "fixtures" / "cards" / "practice_mini.yaml"
)
_CONCEPT = "gram.verb.past_simple"
_CLOCK = FixedClock(datetime(2026, 6, 1, 12, 0, 0, tzinfo=UTC))


def _minimal_wav_16k() -> bytes:
    buf = io.BytesIO()
    with wave.open(buf, "wb") as wf:
        wf.setnchannels(1)
        wf.setsampwidth(2)
        wf.setframerate(16_000)
        wf.writeframes(b"\x00\x00" * 800)
    return buf.getvalue()


def _guided_item(mini: dict) -> dict:
    return next(i for i in mini["exercises"]["seed_items"] if i["id"] == "mini_speak_guided_1")


@pytest.fixture
def spoken_stack(tmp_path, monkeypatch):
    data = tmp_path / "data"
    data.mkdir()
    monkeypatch.setenv("ENGLISH_COACH_DATA_DIR", str(data))

    with _MINI_CARD_PATH.open(encoding="utf-8") as fh:
        mini_card = yaml.safe_load(fh)
    for seed in mini_card["exercises"]["seed_items"]:
        if seed.get("id") == "mini_speak_guided_1":
            seed["correct_sentence"] = "Yesterday I ate cereal for breakfast."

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
    transcripts: dict[bytes, tuple[str, str]] = {}

    async def _fake_transcribe(pcm16: bytes) -> tuple[str, str]:
        return transcripts[pcm16]

    practice = PracticeEngine(
        factory,
        _CLOCK,
        learner,
        data_dir=settings.data_dir,
        spoken_transcribe=_fake_transcribe,
    )
    yield practice, learner, factory, mini_card, settings.data_dir, transcripts
    engine.dispose()


def _user_and_run(practice: PracticeEngine, factory: sessionmaker) -> tuple[int, int]:
    with factory() as db:
        user_id = int(
            db.scalar(
                select(User.id).limit(1),
            )
            or 0,
        )
        if not user_id:
            user = User(created_at="2026-06-01T12:00:00Z")
            db.add(user)
            db.flush()
            user_id = int(user.id)
        sess = SessionRow(
            user_id=user_id,
            mode="practice",
            status="active",
            started_at="2026-06-01T12:00:00Z",
            concept_id=_CONCEPT,
        )
        db.add(sess)
        db.commit()
        session_id = int(sess.id)
    run_id = practice.create_run(
        user_id,
        session_id=session_id,
        concept_id=_CONCEPT,
    )
    return user_id, run_id


def _reach_guided_item(practice: PracticeEngine, user_id: int, run_id: int, mini: dict) -> ItemStep:
    practice.advance(user_id, run_id, "start")
    practice.advance(user_id, run_id, "continue")
    while True:
        step = practice.get_step(user_id, run_id)
        if isinstance(step, ItemStep) and step.stage == "guided" and step.spoken:
            return step
        if step.kind == "item" and not step.spoken:
            seed = next(
                i
                for i in mini["exercises"]["seed_items"]
                if stable_item_id(str(i["id"])) == step.item_id
            )
            from backend.practice.evaluator import correct_answer_text

            practice.submit_attempt(user_id, run_id, step.item_id, correct_answer_text(seed) or "x")
        elif step.kind == "item" and step.spoken:
            pytest.fail("unexpected spoken item before guided")
        else:
            practice.advance(user_id, run_id, "continue")


def _guided_item_with_yesterday() -> dict:
    with _MINI_CARD_PATH.open(encoding="utf-8") as fh:
        mini = yaml.safe_load(fh)
    item = _guided_item(mini)
    item["correct_sentence"] = "Yesterday I ate cereal for breakfast."
    return item


def test_score_spoken_confirmed_correct() -> None:
    item = _guided_item_with_yesterday()
    spoken = score_spoken_transcripts(
        concept_id=_CONCEPT,
        item=item,
        text_display="Yesterday I ate cereal for breakfast.",
        text_verbatim="Yesterday I ate cereal for breakfast.",
    )
    assert spoken.outcome == "correct"
    assert spoken.observation_status == "confirmed"
    assert spoken.span_agree is True


def test_score_spoken_suspected_on_span_divergence() -> None:
    item = _guided_item_with_yesterday()
    spoken = score_spoken_transcripts(
        concept_id=_CONCEPT,
        item=item,
        text_display="Yesterday I ate cereal for breakfast.",
        text_verbatim="Yesterday I eat cereal for breakfast.",
    )
    assert spoken.outcome == "incorrect"
    assert spoken.observation_status == "suspected"


def test_score_spoken_not_attempted_without_detector() -> None:
    item = _guided_item(yaml.safe_load(_MINI_CARD_PATH.read_text(encoding="utf-8")))
    spoken = score_spoken_transcripts(
        concept_id=_CONCEPT,
        item=item,
        text_display="I like music.",
        text_verbatim="I like music.",
    )
    assert spoken.outcome == "not_attempted"


def test_spoken_clip_deleted_after_success(spoken_stack) -> None:
    practice, _, factory, mini, data_dir, transcripts = spoken_stack
    user_id, run_id = _user_and_run(practice, factory)
    step = _reach_guided_item(practice, user_id, run_id, mini)
    wav = _minimal_wav_16k()
    key = wav
    transcripts[key] = (
        "Yesterday I ate cereal for breakfast.",
        "Yesterday I ate cereal for breakfast.",
    )
    rel = practice_attempt_audio_relpath(run_id, step.item_id, 1)
    result = practice.submit_spoken_attempt(user_id, run_id, step.item_id, wav)
    assert result.outcome == "correct"
    assert not (data_dir / rel).is_file()
    assert delete_practice_attempt_clip(data_dir, rel) is False


def test_spoken_clip_deleted_after_error(spoken_stack) -> None:
    practice, _, factory, mini, data_dir, transcripts = spoken_stack
    user_id, run_id = _user_and_run(practice, factory)
    step = _reach_guided_item(practice, user_id, run_id, mini)
    wav = _minimal_wav_16k()

    async def _boom(_pcm: bytes) -> tuple[str, str]:
        raise RuntimeError("asr failed")

    practice.configure_speech(data_dir=data_dir, model_manager=None, spoken_transcribe=_boom)
    rel = practice_attempt_audio_relpath(run_id, step.item_id, 1)
    with pytest.raises(RuntimeError):
        practice.submit_spoken_attempt(user_id, run_id, step.item_id, wav)
    assert not (data_dir / rel).is_file()


def test_spoken_observation_confirmed(spoken_stack) -> None:
    practice, _, factory, mini, _, transcripts = spoken_stack
    user_id, run_id = _user_and_run(practice, factory)
    step = _reach_guided_item(practice, user_id, run_id, mini)
    wav = _minimal_wav_16k()
    transcripts[wav] = (
        "Yesterday I ate cereal for breakfast.",
        "Yesterday I ate cereal for breakfast.",
    )
    with factory() as db:
        before = len(
            db.scalars(
                select(Observation).where(
                    Observation.user_id == user_id,
                    Observation.detector == "practice.item",
                )
            ).all()
        )
    practice.submit_spoken_attempt(user_id, run_id, step.item_id, wav)
    with factory() as db:
        obs = db.scalars(
            select(Observation).where(
                Observation.user_id == user_id,
                Observation.detector == "practice.item",
            )
        ).all()
        assert len(obs) == before + 1
        assert obs[-1].status == "confirmed"
        assert "Yesterday" in (obs[-1].original_text or "")


def test_spoken_observation_suspected(spoken_stack) -> None:
    practice, _, factory, mini, _, transcripts = spoken_stack
    user_id, run_id = _user_and_run(practice, factory)
    step = _reach_guided_item(practice, user_id, run_id, mini)
    wav = _minimal_wav_16k()
    transcripts[wav] = (
        "Yesterday I ate cereal for breakfast.",
        "Yesterday I eat cereal for breakfast.",
    )
    with factory() as db:
        before = len(
            db.scalars(
                select(Observation).where(
                    Observation.user_id == user_id,
                    Observation.detector == "practice.item",
                )
            ).all()
        )
    for _ in range(3):
        res = practice.submit_spoken_attempt(user_id, run_id, step.item_id, wav)
        if res.outcome in ("advance", "ended"):
            break
    assert res.outcome in ("advance", "ended")
    with factory() as db:
        obs = db.scalars(
            select(Observation).where(
                Observation.user_id == user_id,
                Observation.detector == "practice.item",
            )
        ).all()
        assert len(obs) == before + 1
        assert obs[-1].status == "suspected"


def test_asr_b_preacquired_entering_guided(spoken_stack) -> None:
    practice, _, factory, mini, _, _ = spoken_stack
    user_id, run_id = _user_and_run(practice, factory)
    _reach_guided_item(practice, user_id, run_id, mini)
    with factory() as db:
        run = db.get(PracticeRun, run_id)
        runtime = json.loads(run.item_queue_json or "{}")
        assert runtime.get("asr_b_preacquired") is True


def test_spoken_typed_guided_scores_while_asr_available(spoken_stack) -> None:
    practice, _, factory, mini, _, _ = spoken_stack
    user_id, run_id = _user_and_run(practice, factory)
    step = _reach_guided_item(practice, user_id, run_id, mini)
    answer = "Yesterday I ate cereal for breakfast."
    result = practice.submit_attempt(user_id, run_id, step.item_id, answer)
    assert result.outcome == "correct"
    assert result.spoken_unavailable is not True
    assert result.you_said == answer


def test_spoken_typed_empty_answer_409_while_asr_available(spoken_stack) -> None:
    practice, _, factory, mini, _, _ = spoken_stack
    user_id, run_id = _user_and_run(practice, factory)
    step = _reach_guided_item(practice, user_id, run_id, mini)
    with pytest.raises(Conflict, match="audio or a typed answer"):
        practice.submit_attempt(user_id, run_id, step.item_id, "   ")


def test_spoken_typed_free_not_attempted_no_observation(spoken_stack) -> None:
    practice, _, factory, mini, _, _ = spoken_stack
    user_id, run_id = _user_and_run(practice, factory)
    _reach_guided_item(practice, user_id, run_id, mini)
    for _ in range(2):
        step = practice.get_step(user_id, run_id)
        assert isinstance(step, ItemStep) and step.spoken
        practice.pass_spoken_item(user_id, run_id, step.item_id)
    step = practice.get_step(user_id, run_id)
    assert isinstance(step, ItemStep) and step.stage == "transfer" and step.spoken
    with factory() as db:
        before = len(
            db.scalars(
                select(Observation).where(
                    Observation.user_id == user_id,
                    Observation.detector == "practice.item",
                )
            ).all()
        )
    result = practice.submit_attempt(
        user_id,
        run_id,
        step.item_id,
        "I took a train to Murree last winter.",
    )
    assert result.outcome == "advance"
    assert result.spoken_unavailable is not True
    with factory() as db:
        obs = db.scalars(
            select(Observation).where(
                Observation.user_id == user_id,
                Observation.detector == "practice.item",
            )
        ).all()
        assert len(obs) == before


def test_spoken_text_fallback_when_asr_unavailable(spoken_stack) -> None:
    practice, _, factory, mini, data_dir, _ = spoken_stack
    practice._spoken_transcribe = None
    practice._asr_b_handle = None
    user_id, run_id = _user_and_run(practice, factory)
    step = _reach_guided_item(practice, user_id, run_id, mini)
    result = practice.submit_attempt(
        user_id,
        run_id,
        step.item_id,
        "Yesterday I ate cereal for breakfast.",
    )
    assert result.spoken_unavailable is True
    assert result.feedback is not None
    assert "spoken check unavailable" in result.feedback.text.lower()


def test_other_users_run_is_not_found(spoken_stack) -> None:
    practice, _, factory, _, data_dir, transcripts = spoken_stack
    user_id, run_id = _user_and_run(practice, factory)
    wav = _minimal_wav_16k()
    transcripts[wav] = (
        "Yesterday I ate cereal for breakfast.",
        "Yesterday I ate cereal for breakfast.",
    )
    with factory() as db:
        other = User(created_at="2026-06-01T12:00:00Z")
        db.add(other)
        db.commit()
        other_id = int(other.id)
    with pytest.raises(NotFound):
        practice.submit_spoken_attempt(other_id, run_id, 1, wav)