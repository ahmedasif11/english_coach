from __future__ import annotations

import asyncio
import json
import time
from pathlib import Path
from typing import Any

import pytest
from sqlalchemy import select
from sqlalchemy.orm import Session, sessionmaker

from backend.app.conversation.brief import (
    ProfileSnapshot,
    build_brief,
    load_coach_prompt,
)
from backend.app.conversation.engine import ConversationEngine
from backend.app.core.config import ConversationSettings, load_settings
from backend.app.models_mgr.manager import ModelManager
from backend.app.models_mgr.registry import ManagerYamlConfig, ModelRegistry, RoleName
from backend.app.providers.fakes import (
    FakeTTS,
    FakeVAD,
    HangingStreamLLM,
    ScriptedFakeLLM,
)
from backend.app.storage.db import create_engine_for_path, database_path, run_migrations
from backend.app.storage.models import Profile, Turn
from backend.app.storage.models import Session as SessionRow
from backend.app.voice.events import (
    AudioEvent,
    CoachDoneEvent,
    CoachEvent,
    ErrorEvent,
    MetricsEvent,
)
from backend.app.voice.loop import LearnerTurn
from backend.tests.unit.test_voice_loop import SpyASR


async def _noop_audio(_ev: AudioEvent, _data: bytes) -> None:
    return None


def _session_factory(tmp_path: Path) -> sessionmaker[Session]:
    settings = load_settings().model_copy(update={"data_dir": tmp_path})
    run_migrations(settings)
    engine = create_engine_for_path(database_path(settings))
    return sessionmaker(bind=engine, autoflush=False, autocommit=False)


def _manager(llm: Any, tts: FakeTTS) -> ModelManager:
    vad = FakeVAD(min_segment_ms=400)
    asr = SpyASR()
    roles = ("conversation_llm", "analysis_llm", "asr_a", "asr_b", "tts_coach", "vad")
    est = {r: 100 for r in roles}
    cfg = ManagerYamlConfig(
        profiles={
            "live": ("asr_a", "conversation_llm", "tts_coach", "vad"),
            "analysis": ("asr_b", "analysis_llm"),
        },
        budgets_mb={"live": 6500, "analysis": 5000},
        est_rss_mb=est,  # type: ignore[arg-type]
        llm_model="qwen3:4b-instruct",
        entry_keys={  # type: ignore[arg-type]
            "conversation_llm": "llm:q",
            "analysis_llm": "llm:q",
            "asr_a": "asr_a",
            "asr_b": "asr_b",
            "tts_coach": "tts",
            "vad": "vad",
        },
    )

    def create(role: RoleName) -> Any:
        if role == "vad":
            return vad
        if role == "conversation_llm":
            return llm
        if role == "tts_coach":
            return tts
        if role == "asr_a":
            return asr
        return SpyASR(name=f"fake-{role}")

    reg = ModelRegistry(
        config=cfg,
        create=create,
        load=lambda _p, _r: None,
        unload=lambda _p, _r: None,
    )
    return ModelManager(registry=reg, initial_profile="live")


def _active_session(factory: sessionmaker[Session]) -> int:
    with factory() as db:
        if db.get(Profile, 1) is None:
            db.add(Profile(id=1, display_name="Asha"))
            db.commit()
        row = SessionRow(mode="conversation", status="active", scenario="cafe")
        db.add(row)
        db.commit()
        db.refresh(row)
        return int(row.id)


def test_greeting_on_fresh_session(tmp_path: Path) -> None:
    async def _run() -> None:
        factory = _session_factory(tmp_path)
        sid = _active_session(factory)
        llm = ScriptedFakeLLM()
        tts = FakeTTS()
        events: list[Any] = []
        audio: list[bytes] = []

        async def emit(ev: Any) -> None:
            events.append(ev)

        async def emit_audio(_ev: AudioEvent, data: bytes) -> None:
            audio.append(data)

        settings = load_settings().model_copy(update={"data_dir": tmp_path})
        engine = ConversationEngine(
            sid,
            session_factory=factory,
            model_manager=_manager(llm, tts),
            settings=settings,
            emit=emit,
            emit_audio=emit_audio,
        )
        await asyncio.wait_for(engine.start(), timeout=5.0)
        assert llm.prewarm_calls == 1
        assert any(isinstance(e, CoachEvent) for e in events)
        assert audio
        with factory() as db:
            turn = db.scalars(select(Turn).where(Turn.session_id == sid)).first()
            assert turn is not None
            assert turn.idx == 0
            assert turn.speaker == "coach"
        await engine.close()

    asyncio.run(_run())


def test_no_greeting_on_reconnect(tmp_path: Path) -> None:
    async def _run() -> None:
        factory = _session_factory(tmp_path)
        sid = _active_session(factory)
        brief = build_brief(
            ProfileSnapshot("Asha", [], [], None, None),
            [],
            {"steer": "cafe"},
            load_coach_prompt(),
        )
        with factory() as db:
            row = db.get(SessionRow, sid)
            assert row is not None
            row.brief_json = json.dumps(
                {"version": brief.version, "text": brief.text, "est_tokens": brief.est_tokens}
            )
            db.add(Turn(session_id=sid, idx=0, speaker="coach", text_display="Hi there!"))
            db.commit()

        llm = ScriptedFakeLLM()
        events: list[Any] = []

        async def emit(ev: Any) -> None:
            events.append(ev)

        engine = ConversationEngine(
            sid,
            session_factory=factory,
            model_manager=_manager(llm, FakeTTS()),
            settings=load_settings().model_copy(update={"data_dir": tmp_path}),
            emit=emit,
            emit_audio=_noop_audio,
        )
        await asyncio.wait_for(engine.start(), timeout=5.0)
        assert not any(isinstance(e, CoachEvent) for e in events)
        await engine.close()

    asyncio.run(_run())


def test_reply_frame_order_and_persistence(tmp_path: Path) -> None:
    async def _run() -> None:
        factory = _session_factory(tmp_path)
        sid = _active_session(factory)
        llm = ScriptedFakeLLM(
            reply_text="Sure! That sounds great, tell me more.",
            deltas=["Sure! ", "That sounds great, ", "tell me more."],
        )
        tts = FakeTTS()
        events: list[Any] = []
        audio_tags: list[int] = []

        async def emit(ev: Any) -> None:
            events.append(ev)

        async def emit_audio(ev: AudioEvent, data: bytes) -> None:
            assert data
            audio_tags.append(ev.turn)

        settings = load_settings().model_copy(update={"data_dir": tmp_path})
        engine = ConversationEngine(
            sid,
            session_factory=factory,
            model_manager=_manager(llm, tts),
            settings=settings,
            emit=emit,
            emit_audio=emit_audio,
        )
        await asyncio.wait_for(engine.start(), timeout=5.0)
        await asyncio.wait_for(
            engine.reply(
                LearnerTurn(
                    session_id=sid,
                    turn_id=99,
                    idx=1,
                    text="I went hiking.",
                    utterance_end_monotonic=time.monotonic(),
                    asr_ms=120,
                )
            ),
            timeout=5.0,
        )
        assert any(isinstance(e, CoachEvent) for e in events)
        assert audio_tags
        assert any(isinstance(e, CoachDoneEvent) for e in events)
        assert any(isinstance(e, MetricsEvent) for e in events)
        await engine.close()

    asyncio.run(_run())


def test_llm_failure_before_first_delta_retries(tmp_path: Path) -> None:
    async def _run() -> None:
        factory = _session_factory(tmp_path)
        sid = _active_session(factory)
        llm = ScriptedFakeLLM(fail_calls_before_delta=1)
        errs: list[ErrorEvent] = []

        async def emit(ev: Any) -> None:
            if isinstance(ev, ErrorEvent):
                errs.append(ev)

        engine = ConversationEngine(
            sid,
            session_factory=factory,
            model_manager=_manager(llm, FakeTTS()),
            settings=load_settings().model_copy(update={"data_dir": tmp_path}),
            emit=emit,
            emit_audio=_noop_audio,
        )
        await asyncio.wait_for(engine.start(), timeout=5.0)
        await asyncio.wait_for(
            engine.reply(LearnerTurn(sid, 1, 1, "hello", time.monotonic())),
            timeout=5.0,
        )
        assert not any(e.code == "LLM_FAILED" for e in errs)
        await engine.close()

    asyncio.run(_run())


def test_llm_failure_after_two_attempts(tmp_path: Path) -> None:
    async def _run() -> None:
        factory = _session_factory(tmp_path)
        sid = _active_session(factory)
        llm = ScriptedFakeLLM(fail_calls_before_delta=2)
        errs: list[ErrorEvent] = []

        async def emit(ev: Any) -> None:
            if isinstance(ev, ErrorEvent):
                errs.append(ev)

        engine = ConversationEngine(
            sid,
            session_factory=factory,
            model_manager=_manager(llm, FakeTTS()),
            settings=load_settings().model_copy(update={"data_dir": tmp_path}),
            emit=emit,
            emit_audio=_noop_audio,
        )
        await asyncio.wait_for(engine.start(), timeout=5.0)
        await asyncio.wait_for(
            engine.reply(LearnerTurn(sid, 1, 1, "hello", time.monotonic())),
            timeout=5.0,
        )
        assert any(e.code == "LLM_FAILED" for e in errs)
        await engine.close()

    asyncio.run(_run())


def test_tts_failure_still_completes_text(tmp_path: Path) -> None:
    async def _run() -> None:
        factory = _session_factory(tmp_path)
        sid = _active_session(factory)
        llm = ScriptedFakeLLM(
            reply_text="Still here for you with a longer phrase today.",
            deltas=["Still ", "here ", "for ", "you ", "today."],
        )
        tts = FakeTTS(fail=True)
        errs: list[ErrorEvent] = []
        dones: list[CoachDoneEvent] = []

        async def emit(ev: Any) -> None:
            if isinstance(ev, ErrorEvent):
                errs.append(ev)
            if isinstance(ev, CoachDoneEvent):
                dones.append(ev)

        engine = ConversationEngine(
            sid,
            session_factory=factory,
            model_manager=_manager(llm, tts),
            settings=load_settings().model_copy(update={"data_dir": tmp_path}),
            emit=emit,
            emit_audio=_noop_audio,
        )
        await asyncio.wait_for(engine.start(), timeout=5.0)
        await asyncio.wait_for(
            engine.reply(LearnerTurn(sid, 1, 1, "hello", time.monotonic())),
            timeout=5.0,
        )
        assert any(e.code == "TTS_FAILED" for e in errs)
        assert dones
        await engine.close()

    asyncio.run(_run())


def test_first_token_timeout_retries_then_llm_failed(tmp_path: Path) -> None:
    async def _run() -> None:
        factory = _session_factory(tmp_path)
        sid = _active_session(factory)
        conv = ConversationSettings(first_token_timeout_s=0.05, reply_timeout_s=10.0)
        settings = load_settings().model_copy(
            update={"data_dir": tmp_path, "conversation": conv},
        )
        llm = HangingStreamLLM()
        errs: list[ErrorEvent] = []

        async def emit(ev: Any) -> None:
            if isinstance(ev, ErrorEvent):
                errs.append(ev)

        engine = ConversationEngine(
            sid,
            session_factory=factory,
            model_manager=_manager(llm, FakeTTS()),
            settings=settings,
            emit=emit,
            emit_audio=_noop_audio,
        )
        t_wall = time.monotonic()
        await asyncio.wait_for(engine.start(), timeout=5.0)
        await asyncio.wait_for(
            engine.reply(LearnerTurn(sid, 1, 1, "hello", time.monotonic())),
            timeout=5.0,
        )
        elapsed = time.monotonic() - t_wall
        assert llm.chat_calls == 2
        assert elapsed < 1.0
        assert any(e.code == "LLM_FAILED" for e in errs)
        with factory() as db:
            row = db.scalars(
                select(Turn).where(Turn.session_id == sid, Turn.idx == 1)
            ).one()
            assert row.text_display is None
            lat = json.loads(row.latency_json or "{}")
            assert lat.get("error") == "LLM_FAILED"
        await engine.close()

    asyncio.run(_run())


def test_tts_runtime_error_still_completes_reply(tmp_path: Path) -> None:
    async def _run() -> None:
        factory = _session_factory(tmp_path)
        sid = _active_session(factory)
        llm = ScriptedFakeLLM(
            reply_text="Hello there, hope your day is going well.",
            deltas=["Hello ", "there."],
        )
        tts = FakeTTS(runtime_fail=True)
        errs: list[ErrorEvent] = []
        dones: list[CoachDoneEvent] = []
        metrics: list[MetricsEvent] = []

        async def emit(ev: Any) -> None:
            if isinstance(ev, ErrorEvent):
                errs.append(ev)
            if isinstance(ev, CoachDoneEvent):
                dones.append(ev)
            if isinstance(ev, MetricsEvent):
                metrics.append(ev)

        engine = ConversationEngine(
            sid,
            session_factory=factory,
            model_manager=_manager(llm, tts),
            settings=load_settings().model_copy(update={"data_dir": tmp_path}),
            emit=emit,
            emit_audio=_noop_audio,
        )
        await asyncio.wait_for(engine.start(), timeout=5.0)
        await asyncio.wait_for(
            engine.reply(LearnerTurn(sid, 1, 1, "hello", time.monotonic())),
            timeout=5.0,
        )
        assert any(e.code == "TTS_FAILED" for e in errs)
        assert dones
        assert metrics
        with factory() as db:
            row = db.scalars(
                select(Turn).where(Turn.session_id == sid, Turn.idx == 1)
            ).one()
            assert row.text_display == "Hello there."
        await engine.close()

    asyncio.run(_run())


def test_greeting_tts_runtime_error_still_starts(tmp_path: Path) -> None:
    async def _run() -> None:
        factory = _session_factory(tmp_path)
        sid = _active_session(factory)
        errs: list[ErrorEvent] = []

        async def emit(ev: Any) -> None:
            if isinstance(ev, ErrorEvent):
                errs.append(ev)

        engine = ConversationEngine(
            sid,
            session_factory=factory,
            model_manager=_manager(HangingStreamLLM(), FakeTTS(runtime_fail=True)),
            settings=load_settings().model_copy(update={"data_dir": tmp_path}),
            emit=emit,
            emit_audio=_noop_audio,
        )
        await asyncio.wait_for(engine.start(), timeout=5.0)
        assert any(e.code == "TTS_FAILED" for e in errs)
        with factory() as db:
            row = db.scalars(
                select(Turn).where(Turn.session_id == sid, Turn.idx == 0)
            ).one()
            assert row.text_display
        await engine.close()

    asyncio.run(_run())


def test_conversation_module_no_learner_writes() -> None:
    root = Path(__file__).resolve().parents[2] / "app" / "conversation"
    text = "\n".join(p.read_text() for p in root.glob("*.py"))
    assert "Observation(" not in text
    assert "Dispute(" not in text
    assert "ProfileFact(" not in text
    assert "Profile(" not in text


class BlockingPrewarmLLM(ScriptedFakeLLM):
    def __init__(self, gate: asyncio.Event, **kwargs: Any) -> None:
        super().__init__(**kwargs)
        self._gate = gate

    async def prewarm(
        self,
        messages: list[Any],
        *,
        options: Any = None,
    ) -> None:
        await self._gate.wait()
        await super().prewarm(messages, options=options)


def test_prewarm_uses_turn_num_ctx(tmp_path: Path) -> None:
    async def _run() -> None:
        factory = _session_factory(tmp_path)
        sid = _active_session(factory)
        llm = ScriptedFakeLLM()
        async def emit(_ev: Any) -> None:
            return None

        engine = ConversationEngine(
            sid,
            session_factory=factory,
            model_manager=_manager(llm, FakeTTS()),
            settings=load_settings().model_copy(update={"data_dir": tmp_path}),
            emit=emit,
            emit_audio=_noop_audio,
        )
        await asyncio.wait_for(engine.start(), timeout=5.0)
        assert llm.last_prewarm_options is not None
        assert llm.last_prewarm_options.num_predict == 1
        await asyncio.wait_for(
            engine.reply(LearnerTurn(sid, 1, 1, "hello", time.monotonic())),
            timeout=5.0,
        )
        assert llm.last_options is not None
        assert llm.last_prewarm_options.num_ctx == llm.last_options.num_ctx
        await engine.close()

    asyncio.run(_run())


def test_reply_awaits_running_prewarm(tmp_path: Path) -> None:
    async def _run() -> None:
        factory = _session_factory(tmp_path)
        sid = _active_session(factory)
        gate = asyncio.Event()
        llm = BlockingPrewarmLLM(gate)

        async def emit(_ev: Any) -> None:
            return None

        engine = ConversationEngine(
            sid,
            session_factory=factory,
            model_manager=_manager(llm, FakeTTS()),
            settings=load_settings().model_copy(update={"data_dir": tmp_path}),
            emit=emit,
            emit_audio=_noop_audio,
        )
        await asyncio.wait_for(engine.start(), timeout=5.0)
        assert llm.prewarm_calls == 0
        reply_task = asyncio.create_task(
            engine.reply(LearnerTurn(sid, 1, 1, "hello", time.monotonic()))
        )
        await asyncio.sleep(0.02)
        assert llm.prewarm_calls == 0
        gate.set()
        await asyncio.wait_for(reply_task, timeout=5.0)
        assert llm.prewarm_calls == 1
        await engine.close()

    asyncio.run(_run())


def test_partial_llm_failure_keeps_text(tmp_path: Path) -> None:
    async def _run() -> None:
        factory = _session_factory(tmp_path)
        sid = _active_session(factory)
        llm = ScriptedFakeLLM(
            deltas=["Hello ", "there."],
            fail_after_partial=True,
        )
        coaches: list[str] = []
        errs: list[ErrorEvent] = []

        async def emit(ev: Any) -> None:
            if isinstance(ev, CoachEvent):
                coaches.append(ev.delta)
            if isinstance(ev, ErrorEvent):
                errs.append(ev)

        engine = ConversationEngine(
            sid,
            session_factory=factory,
            model_manager=_manager(llm, FakeTTS()),
            settings=load_settings().model_copy(update={"data_dir": tmp_path}),
            emit=emit,
            emit_audio=_noop_audio,
        )
        await asyncio.wait_for(engine.start(), timeout=5.0)
        await asyncio.wait_for(
            engine.reply(LearnerTurn(sid, 1, 1, "hello", time.monotonic())),
            timeout=5.0,
        )
        assert any(e.code == "LLM_FAILED" for e in errs)
        assert coaches
        await engine.close()

    asyncio.run(_run())


def test_cancel_during_reply_persists_and_releases(tmp_path: Path) -> None:
    async def _run() -> None:
        factory = _session_factory(tmp_path)
        sid = _active_session(factory)
        llm = ScriptedFakeLLM(
            deltas=["alpha ", "beta ", "gamma."],
            stream_delays_s=[0.05, 0.05, 0.05],
        )
        mgr = _manager(llm, FakeTTS())
        async def emit(_ev: Any) -> None:
            return None

        engine = ConversationEngine(
            sid,
            session_factory=factory,
            model_manager=mgr,
            settings=load_settings().model_copy(update={"data_dir": tmp_path}),
            emit=emit,
            emit_audio=_noop_audio,
        )
        await asyncio.wait_for(engine.start(), timeout=5.0)
        task = asyncio.create_task(
            engine.reply(LearnerTurn(sid, 1, 1, "hello", time.monotonic()))
        )
        await asyncio.sleep(0.02)
        task.cancel()
        with pytest.raises(asyncio.CancelledError):
            await task
        await engine.close()
        assert mgr.health()["roles"]["conversation_llm"]["refcount"] == 0
        assert mgr.health()["roles"]["tts_coach"]["refcount"] == 0

    asyncio.run(_run())


def test_metrics_event_fields(tmp_path: Path) -> None:
    async def _run() -> None:
        factory = _session_factory(tmp_path)
        sid = _active_session(factory)
        llm = ScriptedFakeLLM(deltas=["Hello there. "])
        metrics: MetricsEvent | None = None

        async def emit(ev: Any) -> None:
            nonlocal metrics
            if isinstance(ev, MetricsEvent):
                metrics = ev

        engine = ConversationEngine(
            sid,
            session_factory=factory,
            model_manager=_manager(llm, FakeTTS()),
            settings=load_settings().model_copy(update={"data_dir": tmp_path}),
            emit=emit,
            emit_audio=_noop_audio,
        )
        await asyncio.wait_for(engine.start(), timeout=5.0)
        t0 = time.monotonic()
        await asyncio.wait_for(
            engine.reply(
                LearnerTurn(sid, 1, 1, "hello", t0, asr_ms=33),
            ),
            timeout=5.0,
        )
        assert metrics is not None
        assert metrics.asr_ms == 33
        assert metrics.llm_first_ms is not None
        assert metrics.total_ms is not None
        assert metrics.total_ms >= metrics.llm_first_ms
        await engine.close()

    asyncio.run(_run())


def test_history_truncation_triggers_extra_prewarm(tmp_path: Path) -> None:
    async def _run() -> None:
        factory = _session_factory(tmp_path)
        sid = _active_session(factory)
        conv = ConversationSettings(
            history_token_budget=320,
            truncate_block_turns=2,
        )
        settings = load_settings().model_copy(
            update={"data_dir": tmp_path, "conversation": conv},
        )
        brief = build_brief(
            ProfileSnapshot("Asha", [], [], None, None),
            [],
            {"steer": "cafe"},
            load_coach_prompt(),
        )
        long = "content " * 24
        with factory() as db:
            row = db.get(SessionRow, sid)
            assert row is not None
            row.brief_json = json.dumps(
                {"version": brief.version, "text": brief.text, "est_tokens": brief.est_tokens}
            )
            db.add(
                Turn(
                    session_id=sid,
                    idx=0,
                    speaker="coach",
                    text_display="Hi there, ready to chat.",
                )
            )
            for n in range(6):
                base = n * 2 + 1
                db.add(
                    Turn(session_id=sid, idx=base, speaker="learner", text_display=long)
                )
                db.add(
                    Turn(session_id=sid, idx=base + 1, speaker="coach", text_display=long)
                )
            db.commit()

        llm = ScriptedFakeLLM(deltas=["Short reply today."])

        async def emit(_ev: Any) -> None:
            return None

        engine = ConversationEngine(
            sid,
            session_factory=factory,
            model_manager=_manager(llm, FakeTTS()),
            settings=settings,
            emit=emit,
            emit_audio=_noop_audio,
        )
        await asyncio.wait_for(engine.start(), timeout=5.0)
        start_prewarm = llm.prewarm_calls
        await asyncio.wait_for(
            engine.reply(LearnerTurn(sid, 1, 13, "another turn", time.monotonic())),
            timeout=5.0,
        )
        assert llm.prewarm_calls > start_prewarm
        await engine.close()

    asyncio.run(_run())
