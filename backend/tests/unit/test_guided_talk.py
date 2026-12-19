from __future__ import annotations

import asyncio
import json
from collections.abc import AsyncIterator
from pathlib import Path
from typing import Any

import pytest
from sqlalchemy.orm import Session, sessionmaker

from backend.conversation.engine import ConversationEngine
from backend.conversation.live_gec import pick_corrector_sentence, try_live_correction
from backend.core.config import load_settings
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
    """Streamed coach replies; optional single non-stream corrector JSON response."""

    def __init__(
        self,
        *,
        corrector_response: str | None = None,
        corrector_delay_s: float = 0.0,
        corrector_raw: str | None = None,
        **kwargs: Any,
    ) -> None:
        super().__init__(**kwargs)
        self.corrector_calls = 0
        self._corrector_response = corrector_response
        self._corrector_delay_s = corrector_delay_s
        self._corrector_raw = corrector_raw

    def _is_corrector_call(self, schema: dict | None) -> bool:
        if not schema or not isinstance(schema.get("properties"), dict):
            return False
        return "corrected" in schema["properties"]

    async def chat(
        self,
        messages: list[Msg],
        *,
        schema: dict | None = None,
        stream: bool = False,
        options: LLMOptions,
    ) -> str | AsyncIterator[str]:
        if not stream and self._is_corrector_call(schema):
            self.corrector_calls += 1
            if self._corrector_delay_s > 0:
                await asyncio.sleep(self._corrector_delay_s)
            if self._corrector_raw is not None:
                return self._corrector_raw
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