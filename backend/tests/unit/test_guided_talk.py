from __future__ import annotations

import asyncio
import json
from collections.abc import AsyncIterator
from pathlib import Path
from typing import Any

import pytest
from sqlalchemy.orm import Session, sessionmaker

from backend.analysis.gec_diff import DiffEdit
from backend.conversation.engine import ConversationEngine
from backend.conversation.live_gec import (
    assess_live_turn,
    build_correction_note,
    iter_corrector_sentences,
    load_guided_explanations,
    pick_corrector_sentence,
    try_live_correction,
)
from backend.core.config import GuidedTalkSettings, load_settings
from backend.models_mgr.manager import ModelManager
from backend.models_mgr.registry import ModelRegistry, RoleName
from backend.providers.base import LLMOptions, Msg
from backend.providers.fakes import FakeTTS, FakeVAD, ScriptedFakeLLM
from backend.storage.db import create_engine_for_settings, run_migrations
from backend.storage.models import Session as SessionRow
from backend.storage.models import Turn
from backend.tests.unit.manager_yaml_stub import stub_manager_yaml_config
from backend.tests.unit.test_api_rest import _auth_headers, _client, _test_settings
from backend.tests.unit.test_voice_loop import SpyASR
from backend.voice.events import CoachDoneEvent, CoachEvent, CorrectionEvent
from backend.voice.loop import LearnerTurn


async def _noop_audio(_ev: object, _data: bytes) -> None:
    return None


def _session_factory(tmp_path: Path) -> sessionmaker[Session]:
    settings = load_settings().model_copy(update={"data_dir": tmp_path})
    run_migrations(settings)
    engine = create_engine_for_settings(settings)
    return sessionmaker(bind=engine, autoflush=False, autocommit=False)


class GuidedTalkFakeLLM(ScriptedFakeLLM):
    """Streamed coach replies; optional non-stream corrector / classifier JSON."""

    def __init__(
        self,
        *,
        corrector_response: str | None = None,
        corrector_responses: list[str] | None = None,
        corrector_delay_s: float = 0.0,
        corrector_raw: str | None = None,
        classifier_type: str = "VERB:TENSE",
        classifier_raw: str | None = None,
        prewarm_delay_s: float = 0.0,
        **kwargs: Any,
    ) -> None:
        super().__init__(**kwargs)
        self.corrector_calls = 0
        self.classifier_calls = 0
        self.llm_call_order: list[str] = []
        self._corrector_response = corrector_response
        self._corrector_responses = list(corrector_responses or [])
        self._corrector_delay_s = corrector_delay_s
        self._corrector_raw = corrector_raw
        self._classifier_type = classifier_type
        self._classifier_raw = classifier_raw
        self._prewarm_delay_s = prewarm_delay_s

    def _is_corrector_call(self, schema: dict | None) -> bool:
        if not schema or not isinstance(schema.get("properties"), dict):
            return False
        return "corrected" in schema["properties"]

    def _is_classifier_call(self, schema: dict | None) -> bool:
        if not schema or not isinstance(schema.get("properties"), dict):
            return False
        props = schema["properties"]
        type_prop = props.get("type")
        return isinstance(type_prop, dict) and "enum" in type_prop

    async def prewarm(
        self,
        messages: list[Msg],
        *,
        options: LLMOptions | None = None,
    ) -> None:
        self.llm_call_order.append("prewarm")
        if self._prewarm_delay_s > 0:
            await asyncio.sleep(self._prewarm_delay_s)
        await super().prewarm(messages, options=options or LLMOptions())

    async def chat(
        self,
        messages: list[Msg],
        *,
        schema: dict | None = None,
        stream: bool = False,
        options: LLMOptions,
    ) -> str | AsyncIterator[str]:
        if not stream and self._is_classifier_call(schema):
            self.classifier_calls += 1
            self.llm_call_order.append("classifier")
            if self._classifier_raw is not None:
                return self._classifier_raw
            return json.dumps(
                {"type": self._classifier_type, "confidence": 0.9, "why": "test"}
            )
        if not stream and self._is_corrector_call(schema):
            self.corrector_calls += 1
            self.llm_call_order.append("corrector")
            if self._corrector_delay_s > 0:
                await asyncio.sleep(self._corrector_delay_s)
            if self._corrector_raw is not None:
                return self._corrector_raw
            if self._corrector_responses:
                corrected = self._corrector_responses.pop(0)
            else:
                corrected = self._corrector_response
            if corrected is None:
                corrected = messages[-1].content if messages else ""
            return json.dumps({"corrected": corrected})
        return await super().chat(
            messages, schema=schema, stream=stream, options=options
        )


def _manager(llm: Any, tts: FakeTTS) -> ModelManager:
    vad = FakeVAD(min_segment_ms=400)
    asr = SpyASR()
    cfg = stub_manager_yaml_config()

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


def _active_session(
    factory: sessionmaker[Session],
    *,
    mode: str = "guided_talk",
) -> tuple[int, int]:
    from datetime import UTC, datetime

    from backend.core.clock import FixedClock
    from backend.storage.local_user import ensure_local_user_and_profile

    with factory() as db:
        clock = FixedClock(datetime(2026, 6, 1, tzinfo=UTC))
        _uid, profile = ensure_local_user_and_profile(db, clock)
        profile.display_name = "Asha"
        db.commit()
        row = SessionRow(mode=mode, status="active", scenario="cafe")
        db.add(row)
        db.commit()
        db.refresh(row)
        sid = int(row.id)
        db.add(Turn(session_id=sid, idx=0, speaker="coach", text_display="Hi!"))
        db.commit()
        return sid, 1


def _learner_turn(
    session_id: int,
    *,
    idx: int = 1,
    text: str,
) -> LearnerTurn:
    return LearnerTurn(
        session_id=session_id,
        turn_id=99,
        idx=idx,
        text=text,
        utterance_end_monotonic=__import__("time").monotonic(),
        asr_ms=12,
    )


def test_pick_corrector_sentence_skips_short_and_long() -> None:
    assert pick_corrector_sentence("Hi.") is None
    assert pick_corrector_sentence("I went there.") is not None
    long = "word " * 61
    assert pick_corrector_sentence(long.strip()) is None


@pytest.mark.parametrize(
    ("corrector_response", "expect_correction"),
    [
        ("I went to the store yesterday.", True),
        ("I goed to the store yesterday.", False),
    ],
)
def test_live_correction_edits_gate(
    corrector_response: str,
    expect_correction: bool,
) -> None:
    original = "I goed to the store yesterday."

    async def _run() -> None:
        llm = GuidedTalkFakeLLM(corrector_response=corrector_response)

        class _Caps:
            structured_output = True
            seed = False

        out = await try_live_correction(
            llm,
            original,
            capabilities=_Caps(),  # type: ignore[arg-type]
            llm_extra={},
            timeout_s=2.0,
        )
        if expect_correction:
            assert out is not None
            assert out.original == original
            assert out.corrected == corrector_response
        else:
            assert out is None

    asyncio.run(_run())


def test_correction_then_coach_reply(tmp_path: Path) -> None:
    async def _run() -> None:
        factory = _session_factory(tmp_path)
        sid, learner_idx = _active_session(factory)
        original = "I goed to the store yesterday."
        fixed = "I went to the store yesterday."
        llm = GuidedTalkFakeLLM(
            corrector_response=fixed,
            reply_text="Tell me more about that.",
            deltas=["Tell me more about that."],
        )
        tts = FakeTTS()
        events: list[Any] = []
        audio_turns: list[int] = []

        async def emit(ev: Any) -> None:
            events.append(ev)

        async def emit_audio(ev: Any, data: bytes) -> None:
            assert data
            audio_turns.append(ev.turn)

        settings = load_settings().model_copy(update={"data_dir": tmp_path})
        engine = ConversationEngine(
            sid,
            session_factory=factory,
            model_manager=_manager(llm, tts),
            settings=settings,
            emit=emit,
            emit_audio=emit_audio,
        )
        await engine.start()
        assert llm.corrector_calls == 0
        await engine.reply(_learner_turn(sid, idx=learner_idx, text=original))
        assert llm.corrector_calls == 1
        corr_idx = next(i for i, e in enumerate(events) if isinstance(e, CorrectionEvent))
        coach_idx = next(i for i, e in enumerate(events) if isinstance(e, CoachEvent))
        assert corr_idx < coach_idx
        corr = events[corr_idx]
        assert isinstance(corr, CorrectionEvent)
        assert corr.turn == learner_idx
        assert corr.original == original
        assert corr.corrected == fixed
        assert learner_idx in audio_turns
        await engine.close()

    asyncio.run(_run())


def test_no_correction_when_unchanged_or_style_only(tmp_path: Path) -> None:
    async def _run() -> None:
        factory = _session_factory(tmp_path)
        sid, learner_idx = _active_session(factory)
        original = "I went to the store yesterday."
        llm = GuidedTalkFakeLLM(
            corrector_response=original,
            reply_text="Nice.",
            deltas=["Nice."],
        )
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
        await engine.start()
        await engine.reply(_learner_turn(sid, idx=learner_idx, text=original))
        assert llm.corrector_calls == 1
        assert not any(isinstance(e, CorrectionEvent) for e in events)
        assert any(isinstance(e, CoachDoneEvent) for e in events)

    asyncio.run(_run())

    async def _style_only() -> None:
        from unittest.mock import patch

        factory = _session_factory(tmp_path / "style")
        sid, learner_idx = _active_session(factory)
        original = "I goed to the store yesterday."
        llm = GuidedTalkFakeLLM(
            corrector_response="I went to the store yesterday.",
            reply_text="Okay.",
            deltas=["Okay."],
        )
        events: list[Any] = []

        async def emit(ev: Any) -> None:
            events.append(ev)

        with patch(
            "backend.conversation.live_gec.derive_edits_for_correction",
            return_value=[],
        ):
            engine = ConversationEngine(
                sid,
                session_factory=factory,
                model_manager=_manager(llm, FakeTTS()),
                settings=load_settings().model_copy(update={"data_dir": tmp_path / "style"}),
                emit=emit,
                emit_audio=_noop_audio,
            )
            await engine.start()
            await engine.reply(_learner_turn(sid, idx=learner_idx, text=original))
        assert not any(isinstance(e, CorrectionEvent) for e in events)
        assert any(isinstance(e, CoachDoneEvent) for e in events)

    asyncio.run(_style_only())


def test_corrector_timeout_or_invalid_still_coaches(tmp_path: Path) -> None:
    async def _timeout() -> None:
        factory = _session_factory(tmp_path / "to")
        sid, learner_idx = _active_session(factory)
        llm = GuidedTalkFakeLLM(
            corrector_delay_s=10.0,
            reply_text="Still here.",
            deltas=["Still here."],
        )
        events: list[Any] = []

        async def emit(ev: Any) -> None:
            events.append(ev)

        engine = ConversationEngine(
            sid,
            session_factory=factory,
            model_manager=_manager(llm, FakeTTS()),
            settings=load_settings().model_copy(update={"data_dir": tmp_path / "to"}),
            emit=emit,
            emit_audio=_noop_audio,
        )
        await engine.start()
        await asyncio.wait_for(
            engine.reply(_learner_turn(sid, idx=learner_idx, text="I goed to the shop today.")),
            timeout=15.0,
        )
        assert not any(isinstance(e, CorrectionEvent) for e in events)
        assert any(isinstance(e, CoachDoneEvent) for e in events)

    asyncio.run(_timeout())

    async def _invalid() -> None:
        factory = _session_factory(tmp_path / "inv")
        sid, learner_idx = _active_session(factory)
        llm = GuidedTalkFakeLLM(
            corrector_raw="not-json",
            reply_text="Okay.",
            deltas=["Okay."],
        )
        events: list[Any] = []

        async def emit(ev: Any) -> None:
            events.append(ev)

        engine = ConversationEngine(
            sid,
            session_factory=factory,
            model_manager=_manager(llm, FakeTTS()),
            settings=load_settings().model_copy(update={"data_dir": tmp_path / "inv"}),
            emit=emit,
            emit_audio=_noop_audio,
        )
        await engine.start()
        await engine.reply(
            _learner_turn(sid, idx=learner_idx, text="I goed to the shop today.")
        )
        assert not any(isinstance(e, CorrectionEvent) for e in events)
        assert any(isinstance(e, CoachDoneEvent) for e in events)

    asyncio.run(_invalid())


def test_conversation_mode_never_calls_corrector(tmp_path: Path) -> None:
    async def _run() -> None:
        factory = _session_factory(tmp_path)
        sid, learner_idx = _active_session(factory, mode="conversation")
        llm = GuidedTalkFakeLLM(
            corrector_response="wrong",
            reply_text="Sure.",
            deltas=["Sure."],
        )
        events: list[Any] = []

        async def emit(_ev: Any) -> None:
            events.append(_ev)

        engine = ConversationEngine(
            sid,
            session_factory=factory,
            model_manager=_manager(llm, FakeTTS()),
            settings=load_settings().model_copy(update={"data_dir": tmp_path}),
            emit=emit,
            emit_audio=_noop_audio,
        )
        await engine.start()
        await engine.reply(_learner_turn(sid, idx=learner_idx, text="I goed to the shop."))
        assert llm.corrector_calls == 0
        await engine.close()

    asyncio.run(_run())


def test_session_create_guided_talk_api() -> None:
    with _client(_test_settings(offline_guard=False))[0] as client, client as c:
        token = c.app.state.api_token
        factory: sessionmaker[Session] = c.app.state.db
        ok = c.post(
            "/api/v1/sessions",
            headers=_auth_headers(token),
            json={"mode": "guided_talk"},
        )
        assert ok.status_code == 201, ok.text
        sid = ok.json()["id"]
        with factory() as db:
            row = db.get(SessionRow, sid)
            assert row is not None
            assert row.mode == "guided_talk"

        blocked = c.post(
            "/api/v1/sessions",
            headers=_auth_headers(token),
            json={
                "mode": "guided_talk",
                "scenario_id": "scn.meeting",
                "replace_active": "abandon",
            },
        )
        assert blocked.status_code == 422

        blocked2 = c.post(
            "/api/v1/sessions",
            headers=_auth_headers(token),
            json={
                "mode": "guided_talk",
                "prompt_id": "tt.opinion",
                "replace_active": "abandon",
            },
        )
        assert blocked2.status_code == 422


def test_build_correction_note_replace_insert_delete() -> None:
    replace = build_correction_note(
        [DiffEdit(0, 4, "goed", "went", "R", style=False)]
    )
    assert replace == '"goed" → "went"'
    insert = build_correction_note(
        [DiffEdit(5, 5, "", "the", "M", style=False)]
    )
    assert insert == 'add "the"'
    delete = build_correction_note(
        [DiffEdit(0, 3, "the", "", "U", style=False)]
    )
    assert delete == 'remove "the"'
    assert build_correction_note([]) is None
    style_only = build_correction_note(
        [DiffEdit(0, 4, "grey", "gray", "R", style=True)]
    )
    assert style_only is None


def test_assess_live_turn_statuses() -> None:
    class _Caps:
        structured_output = True
        seed = False

    async def _run() -> None:
        llm_none = GuidedTalkFakeLLM(corrector_response="I went there yesterday.")
        clean = await assess_live_turn(
            llm_none,
            "I went there yesterday.",
            capabilities=_Caps(),  # type: ignore[arg-type]
            llm_extra={},
        )
        assert clean.status == "clean"
        assert clean.sentence is not None

        assert (
            await assess_live_turn(
                llm_none,
                "Hi.",
                capabilities=_Caps(),  # type: ignore[arg-type]
                llm_extra={},
            )
        ).status == "no_sentence"

        llm_bad = GuidedTalkFakeLLM(corrector_raw="not-json")
        err = await assess_live_turn(
            llm_bad,
            "I goed to the store yesterday.",
            capabilities=_Caps(),  # type: ignore[arg-type]
            llm_extra={},
        )
        assert err.status == "error"

        llm_fix = GuidedTalkFakeLLM(
            corrector_response="I went to the store yesterday."
        )
        fixed = await assess_live_turn(
            llm_fix,
            "I goed to the store yesterday.",
            capabilities=_Caps(),  # type: ignore[arg-type]
            llm_extra={},
        )
        assert fixed.status == "correction"
        assert fixed.correction is not None
        assert fixed.correction.note is not None

    asyncio.run(_run())


class _RecordingFakeTTS(FakeTTS):
    def __init__(self) -> None:
        super().__init__()
        self.spoken: list[tuple[str, float]] = []

    async def synthesize(self, text, *, voice, speed=1.0):  # type: ignore[no-untyped-def]
        self.spoken.append((text, speed))
        async for chunk in super().synthesize(text, voice=voice, speed=speed):
            yield chunk


def test_guided_correction_speaks_lead_in_slow_corrected_and_pause(tmp_path: Path) -> None:
    async def _run() -> None:
        from unittest.mock import patch

        factory = _session_factory(tmp_path)
        sid, learner_idx = _active_session(factory)
        original = "I goed to the store yesterday."
        fixed = "I went to the store yesterday."
        llm = GuidedTalkFakeLLM(
            corrector_response=fixed,
            reply_text="Tell me more.",
            deltas=["Tell me more."],
        )
        tts = _RecordingFakeTTS()
        settings = load_settings().model_copy(update={"data_dir": tmp_path})
        slept: list[float] = []

        async def _fake_sleep(seconds: float) -> None:
            slept.append(seconds)

        async def emit(_ev: Any) -> None:
            return None

        with patch("backend.conversation.engine.asyncio.sleep", _fake_sleep):
            engine = ConversationEngine(
                sid,
                session_factory=factory,
                model_manager=_manager(llm, tts),
                settings=settings,
                emit=emit,
                emit_audio=_noop_audio,
            )
            await engine.start()
            await engine.reply(_learner_turn(sid, idx=learner_idx, text=original))

        gt = settings.conversation.guided_talk
        assert tts.spoken[0][0] == gt.lead_in
        assert tts.spoken[0][1] == settings.conversation.tts_speed
        assert tts.spoken[1][0] == fixed
        assert tts.spoken[1][1] == gt.correction_tts_speed
        assert gt.pause_ms / 1000.0 in slept

    asyncio.run(_run())


def test_corrector_timeout_config_honored(tmp_path: Path) -> None:
    async def _run() -> None:
        factory = _session_factory(tmp_path)
        sid, learner_idx = _active_session(factory)
        base = load_settings().model_copy(update={"data_dir": tmp_path})
        gt = GuidedTalkSettings(corrector_timeout_s=2.0)
        conv = base.conversation.model_copy(update={"guided_talk": gt})
        settings = base.model_copy(update={"conversation": conv})
        llm = GuidedTalkFakeLLM(
            corrector_delay_s=3.0,
            reply_text="Still here.",
            deltas=["Still here."],
        )
        events: list[Any] = []

        async def emit(ev: Any) -> None:
            events.append(ev)

        engine = ConversationEngine(
            sid,
            session_factory=factory,
            model_manager=_manager(llm, FakeTTS()),
            settings=settings,
            emit=emit,
            emit_audio=_noop_audio,
        )
        await engine.start()
        await engine.reply(
            _learner_turn(sid, idx=learner_idx, text="I goed to the shop today.")
        )
        assert not any(isinstance(e, CorrectionEvent) for e in events)

    asyncio.run(_run())


def test_reply_awaits_prewarm_before_corrector(tmp_path: Path) -> None:
    async def _run() -> None:
        factory = _session_factory(tmp_path)
        sid, learner_idx = _active_session(factory)
        llm = GuidedTalkFakeLLM(
            prewarm_delay_s=0.15,
            corrector_response="I went to the store yesterday.",
            reply_text="Okay.",
            deltas=["Okay."],
        )
        engine = ConversationEngine(
            sid,
            session_factory=factory,
            model_manager=_manager(llm, FakeTTS()),
            settings=load_settings().model_copy(update={"data_dir": tmp_path}),
            emit=lambda _ev: asyncio.sleep(0),
            emit_audio=_noop_audio,
        )
        await engine.start()
        await engine.reply(
            _learner_turn(
                sid,
                idx=learner_idx,
                text="I goed to the store yesterday.",
            )
        )
        assert "prewarm" in llm.llm_call_order
        corr_i = llm.llm_call_order.index("corrector")
        pre_i = max(i for i, k in enumerate(llm.llm_call_order) if k == "prewarm")
        assert pre_i < corr_i

    asyncio.run(_run())


def test_assess_live_turn_scans_second_sentence(tmp_path: Path) -> None:
    class _Caps:
        structured_output = True
        seed = False

    async def _run() -> None:
        llm = GuidedTalkFakeLLM(
            corrector_responses=[
                "I went there yesterday.",
                "I went to the shop today.",
            ]
        )
        text = "I went there yesterday. I goed to the shop today."
        out = await assess_live_turn(
            llm,
            text,
            capabilities=_Caps(),  # type: ignore[arg-type]
            llm_extra={},
            max_scan_sentences=3,
        )
        assert out.status == "correction"
        assert out.correction is not None
        assert out.correction.original == "I goed to the shop today."
        assert llm.corrector_calls == 2

    asyncio.run(_run())


def test_explanation_from_classifier_and_curated_map() -> None:
    class _Caps:
        structured_output = True
        seed = False

    async def _run() -> None:
        llm = GuidedTalkFakeLLM(
            corrector_response="I went to the store yesterday.",
            classifier_type="VERB:TENSE",
        )
        out = await assess_live_turn(
            llm,
            "I goed to the store yesterday.",
            capabilities=_Caps(),  # type: ignore[arg-type]
            llm_extra={},
        )
        assert out.status == "correction"
        assert out.correction is not None
        assert out.correction.explanation == load_guided_explanations()["VERB:TENSE"]
        assert llm.classifier_calls == 1

    asyncio.run(_run())


def test_classifier_failure_still_emits_correction_without_explanation(
    tmp_path: Path,
) -> None:
    async def _run() -> None:
        factory = _session_factory(tmp_path)
        sid, learner_idx = _active_session(factory)
        llm = GuidedTalkFakeLLM(
            corrector_response="I went to the store yesterday.",
            classifier_raw="not-json",
            reply_text="Tell me more.",
            deltas=["Tell me more."],
        )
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
        await engine.start()
        await engine.reply(
            _learner_turn(sid, idx=learner_idx, text="I goed to the store yesterday.")
        )
        corr = next(e for e in events if isinstance(e, CorrectionEvent))
        assert corr.note is not None
        assert corr.explanation is None

    asyncio.run(_run())


def test_iter_corrector_sentences_bounded() -> None:
    text = "Hi. " + "I went there. " * 5
    assert len(iter_corrector_sentences(text, max_sentences=3)) == 3


def test_guided_praise_on_every_third_clean_turn(tmp_path: Path) -> None:
    async def _run() -> None:
        factory = _session_factory(tmp_path)
        sid, _ = _active_session(factory)
        clean_text = "I went to the store yesterday."
        llm = GuidedTalkFakeLLM(
            corrector_response=clean_text,
            reply_text="Okay.",
            deltas=["Okay."],
        )
        tts = _RecordingFakeTTS()
        settings = load_settings().model_copy(update={"data_dir": tmp_path})

        async def emit(_ev: Any) -> None:
            return None

        engine = ConversationEngine(
            sid,
            session_factory=factory,
            model_manager=_manager(llm, tts),
            settings=settings,
            emit=emit,
            emit_audio=_noop_audio,
        )
        await engine.start()
        for turn_idx in (1, 2, 3):
            await engine.reply(_learner_turn(sid, idx=turn_idx, text=clean_text))

        praises = [t for t, _ in tts.spoken if t in settings.conversation.guided_talk.praises]
        assert praises == [settings.conversation.guided_talk.praises[0]]

    asyncio.run(_run())