from __future__ import annotations

import asyncio
import json
import time
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session, sessionmaker

from backend.conversation.engine import ConversationEngine
from backend.conversation.history import (
    RepeatFilterState,
    TurnRowView,
    format_nudge_line,
    learner_user_content,
    rebuild_from_rows,
)
from backend.core.config import (
    ConversationSettings,
    RepeatFilterSettings,
    load_settings,
)
from backend.models_mgr.manager import ModelManager
from backend.models_mgr.registry import ModelRegistry, RoleName
from backend.providers.fakes import FakeTTS, ScriptedFakeLLM
from backend.storage.db import create_engine_for_settings, run_migrations
from backend.storage.models import Session as SessionRow
from backend.storage.models import Turn
from backend.tests.unit.manager_yaml_stub import stub_manager_yaml_config
from backend.tests.unit.test_conversation_engine import _active_session, _manager
from backend.tests.unit.test_voice_loop import SpyASR
from backend.voice.events import AudioEvent, CoachEvent
from backend.voice.loop import LearnerTurn


def _repeat_cfg() -> RepeatFilterSettings:
    return RepeatFilterSettings(
        question_jaccard=0.6,
        sentence_jaccard=0.8,
        min_words=4,
    )


def test_repeat_filter_drops_near_duplicate_question() -> None:
    state = RepeatFilterState.from_coach_texts(
        ["Hi! Great to chat. What's on your mind?"],
    )
    chunk = "That's interesting. What's on your mind today?"
    filtered, dropped = state.filter_chunk(chunk, _repeat_cfg())
    assert dropped == 1
    assert "?" not in filtered or "mind" not in filtered.lower()


def test_repeat_filter_keeps_chunk_when_all_sentences_would_drop() -> None:
    state = RepeatFilterState.from_coach_texts(
        ["What did you do last weekend on your trip?"],
    )
    chunk = "What did you do last weekend on your trip?"
    filtered, dropped = state.filter_chunk(chunk, _repeat_cfg(), reply_has_kept=False)
    assert dropped == 0
    assert filtered == chunk

    filtered2, dropped2 = state.filter_chunk(
        "What did you do last weekend?",
        _repeat_cfg(),
        reply_has_kept=True,
    )
    assert dropped2 == 1
    assert filtered2 == ""


def test_format_nudge_line_matches_doc_template() -> None:
    line = format_nudge_line("your last trip")
    want = (
        "(Hidden: if it fits, ask about your last trip. "
        "If the learner is on another subject, stay with them.)"
    )
    assert line == want


def test_learner_user_content_appends_nudge_bytes() -> None:
    plan = {
        "probes": [{"concept_id": "gram.verb.past_simple", "topic": "your last trip", "due": True}],
        "nudges": [{"concept_id": "gram.verb.past_simple", "coach_idx": 2, "due": True}],
    }
    base = "I went shopping yesterday with friends."
    augmented = learner_user_content(base, following_coach_idx=2, plan_json=plan)
    assert augmented.startswith(base)
    assert format_nudge_line("your last trip") in augmented


def test_history_messages_byte_identical_with_nudges() -> None:
    plan = {
        "probes": [
            {
                "concept_id": "gram.verb.past_simple",
                "topic": "your last trip",
                "due": False,
            },
        ],
        "nudges": [{"concept_id": "gram.verb.past_simple", "coach_idx": 2, "due": False}],
    }
    rows = [
        TurnRowView(0, "coach", "Hi there!"),
        TurnRowView(1, "learner", "Hello coach.", text_live="Hello coach."),
        TurnRowView(2, "coach", "Nice to hear from you."),
        TurnRowView(
            3,
            "learner",
            "I went shopping yesterday with friends.",
            text_live="I went shopping.",
        ),
        TurnRowView(4, "coach", "Sounds fun."),
    ]
    hist = rebuild_from_rows(rows, plan_json=plan)
    hist.system_text = "SYS"
    first = hist.to_messages()
    second = rebuild_from_rows(rows, plan_json=plan)
    second.system_text = "SYS"
    assert [m.content for m in first] == [m.content for m in second.to_messages()]


def _session_factory(tmp_path: Any) -> sessionmaker[Session]:
    settings = load_settings().model_copy(update={"data_dir": tmp_path})
    run_migrations(settings)
    engine = create_engine_for_settings(settings)
    return sessionmaker(bind=engine, autoflush=False, autocommit=False)


def _manager_with_llm(llm: Any) -> ModelManager:
    vad = __import__("backend.providers.fakes", fromlist=["FakeVAD"]).FakeVAD(min_segment_ms=400)
    asr = SpyASR()
    cfg = stub_manager_yaml_config()

    def create(role: RoleName) -> Any:
        if role == "vad":
            return vad
        if role == "conversation_llm":
            return llm
        if role == "tts_coach":
            return FakeTTS()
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


def test_nudge_skipped_before_learner_turn_three(tmp_path: Any) -> None:
    async def _run() -> None:
        factory = _session_factory(tmp_path)
        sid = _active_session(factory)
        plan = {
            "steer": "cafe",
            "probes": [
                {
                    "concept_id": "gram.verb.past_simple",
                    "topic": "your last trip",
                    "due": True,
                },
            ],
            "nudges": [],
        }
        with factory() as db:
            row = db.get(SessionRow, sid)
            assert row is not None
            row.plan_json = json.dumps(plan, separators=(",", ":"))
            db.commit()

        llm = ScriptedFakeLLM(deltas=["Sure, tell me more about that."])
        seen_user: list[str] = []
        original_chat = llm.chat

        async def chat(messages: Any, **kwargs: Any) -> Any:
            for msg in messages:
                if getattr(msg, "role", None) == "user":
                    seen_user.append(str(msg.content))
            return await original_chat(messages, **kwargs)

        llm.chat = chat  # type: ignore[method-assign]

        async def emit(_ev: Any) -> None:
            return None

        settings = load_settings().model_copy(update={"data_dir": tmp_path})
        engine = ConversationEngine(
            sid,
            session_factory=factory,
            model_manager=_manager_with_llm(llm),
            settings=settings,
            emit=emit,
            emit_audio=lambda _e, _b: asyncio.sleep(0),
        )
        await asyncio.wait_for(engine.start(), timeout=5.0)
        await asyncio.wait_for(
            engine.reply(
                LearnerTurn(sid, 1, 1, "one two three four", time.monotonic(), asr_ms=1),
            ),
            timeout=5.0,
        )
        assert seen_user
        assert "Hidden:" not in seen_user[-1]
        await engine.close()

    asyncio.run(_run())


def test_captions_emitted_with_audio_chunks(tmp_path: Any) -> None:
    async def _run() -> None:
        factory = _session_factory(tmp_path)
        sid = _active_session(factory)
        llm = ScriptedFakeLLM(
            deltas=["First chunk here. ", "Second chunk follows now."],
        )
        coach_events: list[CoachEvent] = []
        audio_order: list[str] = []

        async def emit(ev: Any) -> None:
            if isinstance(ev, CoachEvent):
                coach_events.append(ev)

        async def emit_audio(_ev: AudioEvent, data: bytes) -> None:
            assert data
            audio_order.append("audio")

        settings = load_settings().model_copy(update={"data_dir": tmp_path})
        engine = ConversationEngine(
            sid,
            session_factory=factory,
            model_manager=_manager(llm, FakeTTS()),
            settings=settings,
            emit=emit,
            emit_audio=emit_audio,
        )
        await asyncio.wait_for(engine.start(), timeout=5.0)
        await asyncio.wait_for(
            engine.reply(LearnerTurn(sid, 1, 1, "hello there friend", time.monotonic())),
            timeout=5.0,
        )
        assert coach_events
        assert audio_order
        await engine.close()

    asyncio.run(_run())


def test_stored_coach_text_omits_filtered_repeat(tmp_path: Any) -> None:
    async def _run() -> None:
        factory = _session_factory(tmp_path)
        sid = _active_session(factory)
        with factory() as db:
            db.add(
                Turn(
                    session_id=sid,
                    idx=0,
                    speaker="coach",
                    text_display="Hi! What's on your mind today?",
                )
            )
            db.commit()

        llm = ScriptedFakeLLM(
            reply_text="Cool story. What's on your mind today?",
            deltas=["Cool story. ", "What's on your mind today?"],
        )

        async def emit(_ev: Any) -> None:
            return None

        settings = load_settings().model_copy(
            update={
                "data_dir": tmp_path,
                "conversation": ConversationSettings(
                    min_chunk_words=2,
                    max_chunk_chars=220,
                ),
            },
        )
        engine = ConversationEngine(
            sid,
            session_factory=factory,
            model_manager=_manager(llm, FakeTTS()),
            settings=settings,
            emit=emit,
            emit_audio=lambda _e, _b: asyncio.sleep(0),
        )
        await engine.start()
        await engine.reply(LearnerTurn(sid, 1, 1, "I like hiking a lot", time.monotonic()))
        with factory() as db:
            coach = db.scalars(
                select(Turn).where(Turn.session_id == sid, Turn.speaker == "coach", Turn.idx > 0)
            ).first()
            assert coach is not None
            assert coach.text_display is not None
            assert "mind" not in coach.text_display.lower()
        await engine.close()

    asyncio.run(_run())