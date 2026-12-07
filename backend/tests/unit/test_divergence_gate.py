from __future__ import annotations

import asyncio
import math
import time
import wave
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path
from typing import Any

import pytest
from sqlalchemy.orm import Session, sessionmaker

import spikes.s2_metrics as spike_s2
from backend.analysis.divergence import (
    DivergenceCandidate,
    FilteredCandidate,
    apply_confidence_gate,
    classify_divergence_candidate,
    divergence_candidates,
    filter_divergence_candidates,
    normalize,
)
from backend.analysis.grammar import load_gec_prompts, load_grammar_map, load_grammar_runtime
from backend.analysis.pipeline import stage3_process_turn
from backend.analysis.review import load_review_categories, load_review_prompts
from backend.core.clock import FixedClock
from backend.core.config import load_settings
from backend.core.errors import ModelUnavailable, ProviderTimeout
from backend.jobs.analyze import AnalyzeDeps, build_analyze_handler
from backend.jobs.runner import JobRunner
from backend.learner.concepts import default_concepts_path, load_concepts, sync_concepts
from backend.learner.service import LearnerService
from backend.models_mgr.manager import ModelManager
from backend.models_mgr.registry import ModelRegistry, RoleName
from backend.providers.base import Transcript, Word
from backend.providers.fakes import FakeLLM
from backend.storage.db import create_engine_for_settings, run_migrations
from backend.storage.models import Session as SessionRow
from backend.storage.models import Turn
from backend.tests.unit.manager_yaml_stub import stub_manager_yaml_config

_ALL_ROLE_NAMES = (
    "conversation_llm",
    "analysis_llm",
    "asr_a",
    "asr_b",
    "tts_coach",
    "vad",
)

_TEST_VOCAB = frozenset(
    {
        "i",
        "am",
        "going",
        "to",
        "the",
        "store",
        "a",
        "an",
        "is",
        "are",
        "was",
        "were",
        "have",
        "has",
        "xyzqqq",
        "teh",
        "definately",
        "everyday",
        "every",
        "day",
        "some",
        "thing",
        "something",
        "cat",
        "cats",
        "run",
        "runs",
        "running",
        "better",
        "good",
        "definitely",
        "happy",
        "sad",
        "in",
        "at",
        "hospital",
        "here",
        "room",
    }
)


def _port_table() -> list[tuple[str, str, bool, str]]:
    """(transcript_a, transcript_b, expected_kept, note) for classify parity checks."""
    rows: list[tuple[str, str, bool, str]] = []
    pairs = [
        ("I am going to the store", "I am going to a store", True),
        ("every day I run", "everyday I run", False),
        ("I have a cat", "I have cats", True),
        ("something good", "some thing good", False),
        ("I run fast", "I runs fast", True),
        ("hello world", "hello xyzqqq", False),
        ("the cat", "teh cat", False),
    ]
    for a, b, _kept in pairs:
        for cand in divergence_candidates(a, b):
            fc = classify_divergence_candidate(cand, vocab=_TEST_VOCAB)
            spike = spike_s2.classify_divergence_candidate(
                spike_s2.DivergenceCandidate(
                    ref_start=cand.ref_start,
                    ref_end=cand.ref_end,
                    a_words=cand.a_words,
                    b_words=cand.b_words,
                ),
                vocab=_TEST_VOCAB,
            )
            assert fc.kept == spike.kept, (a, b, cand, fc.reason, spike.reason)
            rows.append((a, b, fc.kept, fc.reason))
    return rows


def test_classify_matches_spikes_on_fixed_table() -> None:
    _port_table()


def test_filter_keeps_function_word_drops_noise() -> None:
    vocab = _TEST_VOCAB
    a = "I am going to the store"
    b = "I am going to a store"
    raw = divergence_candidates(a, b)
    filtered = filter_divergence_candidates(raw, vocab=vocab)
    assert any(fc.kept and "function" in fc.reason for fc in filtered)

    compound = divergence_candidates("every day", "everyday")
    assert all(not fc.kept for fc in filter_divergence_candidates(compound, vocab=vocab))

    near = divergence_candidates("definately good", "definitely good")
    assert all(not fc.kept for fc in filter_divergence_candidates(near, vocab=vocab))

    nonword = divergence_candidates("hello", "xyzqqq")
    assert all(not fc.kept for fc in filter_divergence_candidates(nonword, vocab=vocab))

    content = divergence_candidates("I like pizza", "I enjoy pizza")
    assert all(not fc.kept for fc in filter_divergence_candidates(content, vocab=vocab))


def test_confidence_gate_drops_only_when_both_below_floor() -> None:
    floor = 0.40
    tokens = normalize("I am going to the store").split()
    stage1 = {
        "turn_id": 1,
        "idx": 0,
        "text_a": " ".join(tokens),
        "tokens": tokens,
        "filler_count": 0,
        "words_json": (
            '[{"w":"i","conf":0.2},{"w":"am","conf":0.2},{"w":"going","conf":0.2},'
            '{"w":"to","conf":0.2},{"w":"the","conf":0.2},{"w":"store","conf":0.2}]'
        ),
    }
    stage2 = {
        "turn_id": 1,
        "idx": 0,
        "asr_b": "ok",
        "skip_reason": None,
        "reduced_confidence": False,
        "b_words": [
            {"w": "i", "conf": 0.2},
            {"w": "am", "conf": 0.2},
            {"w": "going", "conf": 0.2},
            {"w": "to", "conf": 0.2},
            {"w": "a", "conf": 0.2},
            {"w": "store", "conf": 0.2},
        ],
    }
    row = stage3_process_turn(
        stage1_turn=stage1,
        stage2_turn=stage2,
        asr_conf_floor=floor,
        vocab=_TEST_VOCAB,
    )
    assert row["kept_after_conf"] == 0

    stage2_high = {
        **stage2,
        "b_words": [
            {"w": "i", "conf": 0.2},
            {"w": "am", "conf": 0.2},
            {"w": "going", "conf": 0.2},
            {"w": "to", "conf": 0.2},
            {"w": "a", "conf": 0.9},
            {"w": "store", "conf": 0.2},
        ],
    }
    row2 = stage3_process_turn(
        stage1_turn=stage1,
        stage2_turn=stage2_high,
        asr_conf_floor=floor,
        vocab=_TEST_VOCAB,
    )
    assert row2["kept_after_conf"] >= 1


def test_confidence_gate_drops_with_unequal_token_counts() -> None:
    floor = 0.40
    cand = DivergenceCandidate(
        ref_start=2,
        ref_end=3,
        a_words=("in",),
        b_words=("at",),
        hyp_start=2,
        hyp_end=3,
    )
    kept = FilteredCandidate(candidate=cand, kept=True, reason="keep:function_subst")
    a_words = [
        {"w": "i", "conf": 0.9},
        {"w": "am", "conf": 0.9},
        {"w": "in", "conf": 0.2},
        {"w": "the", "conf": 0.2},
        {"w": "room", "conf": 0.9},
    ]
    b_words = [
        {"w": "i", "conf": 0.9},
        {"w": "am", "conf": 0.9},
        {"w": "at", "conf": 0.2},
        {"w": "room", "conf": 0.9},
    ]
    assert len(a_words) != len(b_words)
    out, conf_gate = apply_confidence_gate(
        [kept],
        a_words_json=a_words,
        b_words=b_words,
        floor=floor,
        unaligned=False,
    )
    assert conf_gate == "ok"
    assert len(out) == 1
    assert not out[0].kept
    assert out[0].reason == "drop:low_conf"

    stage1 = {
        "turn_id": 1,
        "idx": 0,
        "text_a": "i am in the room",
        "tokens": ["i", "am", "in", "the", "room"],
        "filler_count": 0,
        "words_json": (
            '[{"w":"i","conf":0.9},{"w":"am","conf":0.9},{"w":"in","conf":0.2},'
            '{"w":"the","conf":0.2},{"w":"room","conf":0.9}]'
        ),
    }
    stage2 = {
        "turn_id": 1,
        "idx": 0,
        "asr_b": "ok",
        "skip_reason": None,
        "reduced_confidence": False,
        "b_words": b_words,
    }
    row = stage3_process_turn(
        stage1_turn=stage1,
        stage2_turn=stage2,
        asr_conf_floor=floor,
        vocab=_TEST_VOCAB,
    )
    assert row["kept_after_conf"] == 0
    assert row["conf_gate"] == "ok"


def test_confidence_gate_insert_kept_no_conf() -> None:
    stage1 = {
        "turn_id": 1,
        "idx": 0,
        "text_a": "i going",
        "tokens": ["i", "going"],
        "filler_count": 0,
        "words_json": '[{"w":"i","conf":0.2},{"w":"going","conf":0.2}]',
    }
    stage2 = {
        "turn_id": 1,
        "idx": 0,
        "asr_b": "ok",
        "skip_reason": None,
        "reduced_confidence": False,
        "b_words": [
            {"w": "i", "conf": 0.2},
            {"w": "am", "conf": 0.2},
            {"w": "going", "conf": 0.2},
        ],
    }
    row = stage3_process_turn(
        stage1_turn=stage1,
        stage2_turn=stage2,
        asr_conf_floor=0.40,
        vocab=_TEST_VOCAB,
    )
    assert row["kept_after_conf"] >= 1
    assert row["conf_gate"] == "no_conf"


def test_confidence_gate_filler_stripped_from_a_conf_list() -> None:
    stage1 = {
        "turn_id": 1,
        "idx": 0,
        "text_a": "i am here",
        "tokens": ["i", "am", "here"],
        "filler_count": 1,
        "words_json": (
            '[{"w":"um","conf":0.2},{"w":"I","conf":0.2},{"w":"am","conf":0.2},'
            '{"w":"here","conf":0.2}]'
        ),
    }
    stage2 = {
        "turn_id": 1,
        "idx": 0,
        "asr_b": "ok",
        "skip_reason": None,
        "reduced_confidence": False,
        "b_words": [
            {"w": "i", "conf": 0.2},
            {"w": "are", "conf": 0.2},
            {"w": "here", "conf": 0.2},
        ],
    }
    row = stage3_process_turn(
        stage1_turn=stage1,
        stage2_turn=stage2,
        asr_conf_floor=0.40,
        vocab=_TEST_VOCAB,
    )
    assert row["conf_gate"] == "ok"
    assert row["kept_after_conf"] == 0


def test_confidence_gate_missing_conf_does_not_drop() -> None:
    stage1 = {
        "turn_id": 1,
        "idx": 0,
        "text_a": "i am",
        "tokens": ["i", "am"],
        "filler_count": 0,
        "words_json": '[{"w":"i","conf":0.1},{"w":"am","conf":null}]',
    }
    stage2 = {
        "turn_id": 1,
        "idx": 0,
        "asr_b": "ok",
        "skip_reason": None,
        "reduced_confidence": False,
        "b_words": [{"w": "i", "conf": 0.1}, {"w": "are", "conf": math.nan}],
    }
    row = stage3_process_turn(
        stage1_turn=stage1,
        stage2_turn=stage2,
        asr_conf_floor=0.40,
        vocab=_TEST_VOCAB,
    )
    assert row["conf_gate"] in ("no_conf", "unaligned", "ok")
    if row["kept_after_filter"] > 0:
        assert row["kept_after_conf"] == row["kept_after_filter"]


@dataclass
class FakeAsrB:
    name: str = "fake_asr_b"
    transcripts: dict[str, Transcript] = field(default_factory=dict)
    calls: list[str] = field(default_factory=list)
    fail_with_timeout: bool = False
    fail_always: bool = False

    async def transcribe(
        self,
        pcm16: bytes,
        sr: int = 16_000,
        *,
        hints: list[str] | None = None,
    ) -> Transcript:
        self.calls.append("transcribe")
        if self.fail_always:
            raise ModelUnavailable("asr b down")
        if self.fail_with_timeout:
            raise ProviderTimeout("slow")
        key = str(len(pcm16))
        if key in self.transcripts:
            return self.transcripts[key]
        words = [
            Word(text="i", start_ms=0, end_ms=50, conf=0.9),
            Word(text="am", start_ms=50, end_ms=100, conf=0.9),
        ]
        return Transcript(
            text="i am",
            words=words,
            avg_conf=0.9,
            model=self.name,
            verbatim=True,
        )


def _enqueue_analyze(runner: JobRunner, session_id: int) -> int:
    payload = {"session_id": session_id, "stages": {}, "progress": 0.0}
    return runner.enqueue("analyze_session", payload)


def _default_grammar_deps(
    settings: Any | None = None,
    *,
    session_factory: sessionmaker[Session] | None = None,
    **kwargs: Any,
) -> dict[str, Any]:
    resolved = settings or load_settings()
    clock = FixedClock(datetime.fromisoformat("2026-06-01T12:00:00+00:00"))
    if session_factory is not None:
        with session_factory() as db:
            sync_concepts(db, load_concepts(default_concepts_path()))
    learner = (
        LearnerService(session_factory, clock)
        if session_factory is not None
        else kwargs.get("learner")
    )
    base = {
        "asr_conf_floor": resolved.asr_conf_floor,
        "gec_prompts": load_gec_prompts(),
        "grammar_map": load_grammar_map(),
        "grammar": resolved.grammar,
        "grammar_runtime": load_grammar_runtime(grammar_seeds=resolved.grammar.seeds),
        "settings": resolved,
        "review_categories": load_review_categories(),
        "review_prompts": load_review_prompts(),
        "gmap_version": "gmap.v1",
        "clock": clock,
    }
    if learner is not None:
        base["learner"] = learner
    base.update(kwargs)
    return base


def _manager_with_asr(fake: FakeAsrB) -> ModelManager:
    cfg = stub_manager_yaml_config()

    def create(role: RoleName) -> Any:
        if role == "asr_b":
            return fake
        if role == "analysis_llm":
            return FakeLLM()
        return FakeAsrB(name=f"fake_{role}")

    def load(provider: Any, _role: RoleName) -> None:
        pass

    async def unload(provider: Any, _role: RoleName) -> None:
        pass

    reg = ModelRegistry(config=cfg, create=create, load=load, unload=unload)
    return ModelManager(registry=reg, initial_profile="live")


def _write_wav(path: Path, *, sr: int = 16_000) -> bytes:
    path.parent.mkdir(parents=True, exist_ok=True)
    pcm = b"\x00\x00" * (sr // 10)
    with wave.open(str(path), "wb") as wf:
        wf.setnchannels(1)
        wf.setsampwidth(2)
        wf.setframerate(sr)
        wf.writeframes(pcm)
    return pcm


@pytest.fixture
def session_factory() -> sessionmaker[Session]:
    settings = load_settings()
    run_migrations(settings)
    engine = create_engine_for_settings(settings)
    factory = sessionmaker(bind=engine, autoflush=False, autocommit=False)
    yield factory
    engine.dispose()


def _session_with_turn(
    factory: sessionmaker[Session],
    *,
    audio_path: str | None,
    words_json: str | None = None,
) -> tuple[int, int]:
    with factory() as db:
        sess = SessionRow(mode="conversation", status="analyzing")
        db.add(sess)
        db.flush()
        turn = Turn(
            session_id=sess.id,
            idx=0,
            speaker="learner",
            text_display="I am here",
            words_json=words_json,
            audio_path=audio_path,
        )
        db.add(turn)
        db.commit()
        return sess.id, turn.id


async def _wait_until(predicate, *, timeout: float = 5.0) -> None:
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        if predicate():
            return
        await asyncio.sleep(0.02)
    raise AssertionError("condition not met before timeout")


def test_analyze_skip_reasons_and_verbatim(
    session_factory: sessionmaker[Session], tmp_path: Path
) -> None:
    settings = load_settings().model_copy(update={"data_dir": tmp_path})
    audio_rel = "audio/t0.wav"
    wav_path = tmp_path / audio_rel
    pcm = _write_wav(wav_path)
    words_json = (
        '[{"w":"i","conf":0.9},{"w":"am","conf":0.9},{"w":"here","conf":0.9}]'
    )
    session_id, _turn_id = _session_with_turn(
        session_factory, audio_path=audio_rel, words_json=words_json
    )

    fake = FakeAsrB()
    fake.transcripts[str(len(pcm))] = Transcript(
        text="i am here verbatim",
        words=[
            Word(text="i", start_ms=0, end_ms=1, conf=0.9),
            Word(text="am", start_ms=1, end_ms=2, conf=0.9),
            Word(text="here", start_ms=2, end_ms=3, conf=0.9),
        ],
        avg_conf=0.9,
        model="fake",
        verbatim=True,
    )
    mgr = _manager_with_asr(fake)
    deps = AnalyzeDeps(
        session_factory=session_factory,
        model_manager=mgr,
        data_dir=settings.data_dir,
        **_default_grammar_deps(settings, session_factory=session_factory),
    )

    async def _run() -> None:
        runner = JobRunner(session_factory)
        runner.register("analyze_session", build_analyze_handler(deps))
        await runner.start()
        job_id = _enqueue_analyze(runner, session_id)
        await _wait_until(lambda: runner.get(job_id).status == "done")
        await runner.stop()
        payload = runner.get(job_id).payload
        s3 = payload["stages"]["3"]["result"]
        assert s3["raw_total"] >= 0
        with session_factory() as db:
            turn = db.scalars(
                __import__("sqlalchemy").select(Turn).where(Turn.session_id == session_id)
            ).first()
            assert turn is not None
            assert turn.text_verbatim == "i am here verbatim"
            assert turn.words_json == words_json

    asyncio.run(_run())


def test_analyze_no_audio_and_codec_skip(
    session_factory: sessionmaker[Session], tmp_path: Path
) -> None:
    settings = load_settings().model_copy(update={"data_dir": tmp_path})
    session_id, _turn_id = _session_with_turn(session_factory, audio_path=None)
    fake = FakeAsrB()
    mgr = _manager_with_asr(fake)
    deps = AnalyzeDeps(
        session_factory=session_factory,
        model_manager=mgr,
        data_dir=settings.data_dir,
        **_default_grammar_deps(settings, session_factory=session_factory, asr_conf_floor=0.40),
    )

    async def _run() -> None:
        runner = JobRunner(session_factory)
        runner.register("analyze_session", build_analyze_handler(deps))
        await runner.start()
        job_id = _enqueue_analyze(runner, session_id)
        await _wait_until(lambda: runner.get(job_id).status == "done")
        await runner.stop()
        s3 = runner.get(job_id).payload["stages"]["3"]["result"]
        turn = s3["turns"][0]
        assert turn["skip_reason"] == "no_audio"
        assert turn["reduced_confidence"] is True
        assert turn["raw_candidates"] == 0

    asyncio.run(_run())

    opus_path = "audio/x.opus"
    (tmp_path / "audio").mkdir(parents=True, exist_ok=True)
    (tmp_path / opus_path).write_bytes(b"opus")
    session_id2, _ = _session_with_turn(session_factory, audio_path=opus_path)

    async def _run2() -> None:
        runner = JobRunner(session_factory)
        runner.register("analyze_session", build_analyze_handler(deps))
        await runner.start()
        job_id = _enqueue_analyze(runner, session_id2)
        await _wait_until(lambda: runner.get(job_id).status == "done")
        await runner.stop()
        turn = runner.get(job_id).payload["stages"]["3"]["result"]["turns"][0]
        assert turn["skip_reason"] == "audio_codec_unsupported"

    asyncio.run(_run2())


def _manager_no_asr_b() -> ModelManager:
    cfg = stub_manager_yaml_config(
        profiles={
            "live": ("asr_a", "conversation_llm", "tts_coach", "vad"),
            "analysis": ("analysis_llm",),
        }
    )

    def create(role: RoleName) -> Any:
        if role == "analysis_llm":
            return FakeLLM()
        return FakeAsrB(name=f"fake_{role}")

    async def unload(_provider: Any, _role: RoleName) -> None:
        pass

    reg = ModelRegistry(config=cfg, create=create, load=lambda _p, _r: None, unload=unload)
    return ModelManager(registry=reg, initial_profile="live")


def test_analyze_no_verbatim_capability_skips_asr_b(
    session_factory: sessionmaker[Session], tmp_path: Path
) -> None:
    from unittest.mock import patch

    from backend.jobs import analyze as analyze_job

    settings = load_settings().model_copy(update={"data_dir": tmp_path})
    audio_rel = "audio/t0.wav"
    wav_path = tmp_path / audio_rel
    _write_wav(wav_path)
    session_id, _turn_id = _session_with_turn(session_factory, audio_path=audio_rel)
    fake = FakeAsrB()
    mgr = _manager_with_asr(fake)
    deps = AnalyzeDeps(
        session_factory=session_factory,
        model_manager=mgr,
        data_dir=settings.data_dir,
        **_default_grammar_deps(settings, session_factory=session_factory),
    )

    async def _run() -> None:
        stages: dict[str, Any]
        with patch.object(
            analyze_job, "_asr_b_capability_fallbacks", return_value=["verbatim"]
        ):
            runner = JobRunner(session_factory)
            runner.register("analyze_session", build_analyze_handler(deps))
            await runner.start()
            job_id = _enqueue_analyze(runner, session_id)
            await _wait_until(lambda: runner.get(job_id).status == "done")
            stages = runner.get(job_id).payload["stages"]
            await runner.stop()
        assert fake.calls == []
        s2 = stages["2"]["result"]
        assert s2.get("provider_fallbacks") == ["verbatim"]
        assert stages["3"]["result"].get("provider_fallbacks") == ["verbatim"]
        turn = s2["turns"][0]
        assert turn["skip_reason"] == "no_verbatim"
        assert turn["asr_b"] == "skipped"

    asyncio.run(_run())


def test_analyze_asr_b_unavailable(session_factory: sessionmaker[Session]) -> None:
    settings = load_settings()
    session_id, _turn_id = _session_with_turn(session_factory, audio_path=None)
    mgr = _manager_no_asr_b()
    deps = AnalyzeDeps(
        session_factory=session_factory,
        model_manager=mgr,
        data_dir=settings.data_dir,
        **_default_grammar_deps(settings, session_factory=session_factory, asr_conf_floor=0.40),
    )

    async def _run() -> None:
        runner = JobRunner(session_factory)
        runner.register("analyze_session", build_analyze_handler(deps))
        await runner.start()
        job_id = _enqueue_analyze(runner, session_id)
        await _wait_until(lambda: runner.get(job_id).status == "done")
        await runner.stop()
        turn = runner.get(job_id).payload["stages"]["3"]["result"]["turns"][0]
        assert turn["reduced_confidence"] is True
        assert turn["raw_candidates"] == 0

    asyncio.run(_run())


def test_analyze_resume_skips_done_stage2(
    session_factory: sessionmaker[Session], tmp_path: Path
) -> None:
    settings = load_settings().model_copy(update={"data_dir": tmp_path})
    session_id, turn_id = _session_with_turn(session_factory, audio_path="a.wav")
    fake = FakeAsrB()
    mgr = _manager_with_asr(fake)
    deps = AnalyzeDeps(
        session_factory=session_factory,
        model_manager=mgr,
        data_dir=settings.data_dir,
        **_default_grammar_deps(settings, session_factory=session_factory, asr_conf_floor=0.40),
    )
    pre_done = {
        "1": {
            "done": True,
            "result": {
                "turns": [
                    {
                        "turn_id": turn_id,
                        "idx": 0,
                        "text_a": "i am here",
                        "tokens": ["i", "am", "here"],
                        "filler_count": 0,
                        "words_json": None,
                    }
                ]
            },
        },
        "2": {
            "done": True,
            "result": {
                "turns": [
                    {
                        "turn_id": turn_id,
                        "idx": 0,
                        "asr_b": "skipped",
                        "skip_reason": "no_audio",
                        "reduced_confidence": True,
                        "b_words": None,
                    }
                ],
                "asr_b_available": True,
            },
        },
    }

    async def _run() -> None:
        runner = JobRunner(session_factory)
        runner.register("analyze_session", build_analyze_handler(deps))
        await runner.start()
        job_id = runner.enqueue(
            "analyze_session",
            {"session_id": session_id, "stages": pre_done, "progress": 0.2},
        )
        await _wait_until(lambda: runner.get(job_id).status == "done")
        await runner.stop()
        assert fake.calls == []

    asyncio.run(_run())


def test_analysis_jobs_do_not_construct_learner_models() -> None:
    root = Path(__file__).resolve().parents[2]
    for sub in ("analysis", "jobs"):
        for path in (root / sub).rglob("*.py"):
            text = path.read_text(encoding="utf-8")
            assert "Observation(" not in text
            assert "Dispute(" not in text
            assert "ProfileFact(" not in text


def test_normalize_strips_fillers_not_like() -> None:
    out = normalize("Um I like you know cats")
    assert "like" in out.split()
    assert "you" in out.split()


def test_stage1_filler_count_via_handler(session_factory: sessionmaker[Session]) -> None:
    with session_factory() as db:
        sess = SessionRow(mode="conversation", status="analyzing")
        db.add(sess)
        db.flush()
        db.add(
            Turn(
                session_id=sess.id,
                idx=0,
                speaker="learner",
                text_display="um hi",
            )
        )
        db.commit()
        session_id = sess.id

    settings = load_settings()
    deps = AnalyzeDeps(
        session_factory=session_factory,
        model_manager=_manager_with_asr(FakeAsrB()),
        data_dir=settings.data_dir,
        **_default_grammar_deps(settings, session_factory=session_factory, asr_conf_floor=0.40),
    )

    async def _run() -> None:
        runner = JobRunner(session_factory)
        runner.register("analyze_session", build_analyze_handler(deps))
        await runner.start()
        job_id = _enqueue_analyze(runner, session_id)
        await _wait_until(lambda: runner.get(job_id).status == "done")
        await runner.stop()
        s1 = runner.get(job_id).payload["stages"]["1"]["result"]
        assert s1["turns"][0]["filler_count"] == 1

    asyncio.run(_run())
