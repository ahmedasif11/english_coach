from __future__ import annotations

import asyncio
import json
import struct
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any

import pytest
from sqlalchemy import func, select
from sqlalchemy.orm import Session, sessionmaker

from backend.analysis.markers import (
    join_learner_text_display,
    load_markers_cues,
    match_structure_markers,
)
from backend.analysis.persist import run_persist_stage
from backend.analysis.review import load_review_categories, load_review_prompts, run_review_stage
from backend.analysis.vocab import run_vocab_stage
from backend.api import schemas
from backend.api.rest import _create_session_sync
from backend.conversation.engine import ConversationEngine
from backend.core.clock import FixedClock
from backend.core.config import TurnPolicySettings, load_settings
from backend.core.errors import InvalidTimedTalk, NotFound
from backend.learner.concepts import default_concepts_path, load_concepts, sync_concepts
from backend.learner.schemas import TimedTalkInput
from backend.learner.service import LearnerService
from backend.models_mgr.manager import ModelManager
from backend.models_mgr.registry import ModelRegistry, RoleName
from backend.providers.fakes import FakeLLM, FakeTTS, FakeVAD
from backend.storage.audio_store import AudioStore
from backend.storage.db import create_engine_for_settings, run_migrations
from backend.storage.models import Observation, Review, TimedTalk, Turn, User
from backend.storage.models import Session as SessionRow
from backend.tests.unit.manager_yaml_stub import stub_manager_yaml_config
from backend.tests.unit.test_voice_loop import SpyASR
from backend.tests.unit.test_voice_loop import _frame_20ms as _loop_frame_20ms
from backend.voice.events import CoachEvent, ErrorEvent, TalkEndEvent
from backend.voice.loop import VoiceLoop
from backend.voice.timed_talk import TimedTalkBuffer
from backend.voice.turn_policy import frame_duration_ms

_REPO = Path(__file__).resolve().parents[3]
_GOLD = _REPO / "content" / "timed_talk" / "markers_gold.jsonl"


def _frame_20ms(*, loud: bool = False) -> bytes:
    n = 320
    value = 9000 if loud else 0
    return struct.pack(f"<{n}h", *([value] * n))


def _load_gold_rows() -> list[dict]:
    rows: list[dict] = []
    for line in _GOLD.read_text(encoding="utf-8").splitlines():
        if line.strip():
            rows.append(json.loads(line))
    return rows


def test_markers_gold_booleans_and_precision() -> None:
    cues = load_markers_cues()
    rows = _load_gold_rows()
    true_pos = 0
    predicted_present = 0
    for row in rows:
        got = match_structure_markers(row["text"], cues=cues)
        for mid in ("point", "reason", "example"):
            g = next(m for m in got if m["id"] == mid)
            expected = bool(row[mid])
            assert g["present"] is expected, (row["text"], mid)
            if g["present"]:
                predicted_present += 1
                if expected:
                    true_pos += 1
    precision = true_pos / predicted_present if predicted_present else 1.0
    assert precision >= 0.85


def test_point_word_index_window() -> None:
    cues = load_markers_cues()
    prefix39 = " ".join(["w"] * 39)
    assert match_structure_markers(f"{prefix39} I think yes.", cues=cues)[0]["present"]
    prefix40 = " ".join(["w"] * 40)
    assert not match_structure_markers(f"{prefix40} I think yes.", cues=cues)[0]["present"]


def test_point_index_uses_match_position_not_first_homonym() -> None:
    cues = load_markers_cues()
    late = "I went home. " + ("w " * 40) + "I think we should wait."
    assert not match_structure_markers(late, cues=cues)[0]["present"]
    assert match_structure_markers("I think we should go.", cues=cues)[0]["present"]


def test_marker_quotes() -> None:
    cues = load_markers_cues()
    hello = match_structure_markers("Hello there. I think we should wait.", cues=cues)
    assert hello[0]["quote"] == "I think we should wait."
    because = match_structure_markers("I left because the bus was late.", cues=cues)
    assert because[1]["quote"] == "I left because the bus was late."


def test_also_not_reason_fifteen_not_example() -> None:
    cues = load_markers_cues()
    assert not match_structure_markers("I am also ready now.", cues=cues)[1]["present"]
    assert match_structure_markers("I waited 15 minutes at the stop.", cues=cues)[2]["present"]
    assert not match_structure_markers("I waited fifteen minutes.", cues=cues)[2]["present"]
    assert not match_structure_markers("Sarah called yesterday afternoon.", cues=cues)[2]["present"]


def test_markers_module_constraints() -> None:
    import ast

    source = Path(__file__).resolve().parents[2] / "analysis" / "markers.py"
    text = source.read_text(encoding="utf-8")
    assert "text_live" not in text
    tree = ast.parse(text)
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            for alias in node.names:
                assert "llm" not in alias.name.lower()
        if isinstance(node, ast.ImportFrom) and node.module:
            assert "llm" not in node.module.lower()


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


def test_timed_talk_buffer_silence_and_end_turn() -> None:
    t0 = datetime(2026, 1, 1, 12, 0, tzinfo=UTC)
    buf = TimedTalkBuffer.create(target_s=90, started_at=t0)
    frame = _frame_20ms()
    dur = frame_duration_ms(frame)
    for _ in range(2000 // dur):
        assert not buf.on_frame(frame).bad_frame
    for _ in range(31000 // dur):
        assert buf.on_frame(frame).bad_frame is False
    assert buf.completed is False
    done = buf.end_turn()
    assert done is not None and done.reason == "user"
    assert done.utterance is not None
    assert buf.end_turn() is None


def test_timed_talk_buffer_timer_without_sleep() -> None:
    t0 = datetime(2026, 1, 1, 12, 0, tzinfo=UTC)
    buf = TimedTalkBuffer.create(target_s=60, started_at=t0)
    assert buf.try_timer(t0 + timedelta(seconds=59)) is None
    done = buf.try_timer(t0 + timedelta(seconds=60))
    assert done is not None and done.reason == "timer"


def _local_user(session_factory: sessionmaker[Session], clock: FixedClock) -> int:
    with session_factory() as db:
        from backend.storage.local_user import ensure_local_user_and_profile

        user_id, _ = ensure_local_user_and_profile(db, clock)
        db.commit()
        return user_id


def test_session_create_timed_talk_validation(session_factory: sessionmaker[Session]) -> None:
    clock = FixedClock(datetime(2026, 6, 1, 12, tzinfo=UTC))
    user_id = _local_user(session_factory, clock)
    with pytest.raises(InvalidTimedTalk):
        _create_session_sync(
            session_factory, clock, user_id,
            schemas.SessionCreateRequest(mode="timed_talk"),
            learner=LearnerService(session_factory, clock, user_id=user_id),
        )
    with pytest.raises(InvalidTimedTalk):
        _create_session_sync(
            session_factory, clock, user_id,
            schemas.SessionCreateRequest(mode="timed_talk", prompt_id="  "),
            learner=LearnerService(session_factory, clock, user_id=user_id),
        )
    with pytest.raises(InvalidTimedTalk):
        _create_session_sync(
            session_factory, clock, user_id,
            schemas.SessionCreateRequest(mode="timed_talk", prompt_id="nope", duration_s=90),
            learner=LearnerService(session_factory, clock, user_id=user_id),
        )
    with pytest.raises(InvalidTimedTalk):
        _create_session_sync(
            session_factory, clock, user_id,
            schemas.SessionCreateRequest(mode="timed_talk", prompt_id="tt.opinion", duration_s=45),
            learner=LearnerService(session_factory, clock, user_id=user_id),
        )
    with pytest.raises(InvalidTimedTalk):
        _create_session_sync(
            session_factory, clock, user_id,
            schemas.SessionCreateRequest(mode="conversation", prompt_id="tt.opinion"),
            learner=LearnerService(session_factory, clock, user_id=user_id),
        )
    with pytest.raises(InvalidTimedTalk):
        _create_session_sync(
            session_factory, clock, user_id,
            schemas.SessionCreateRequest(
                mode="timed_talk", prompt_id="tt.opinion", duration_s=90, scenario_id="scn.meeting",
            ),
            learner=LearnerService(session_factory, clock, user_id=user_id),
        )


def test_session_create_timed_talk_defaults_and_retell(
    session_factory: sessionmaker[Session],
) -> None:
    clock = FixedClock(datetime(2026, 6, 1, 12, tzinfo=UTC))
    user_id = _local_user(session_factory, clock)
    learner = LearnerService(session_factory, clock, user_id=user_id)
    created = _create_session_sync(
        session_factory,
        clock,
        user_id,
        schemas.SessionCreateRequest(mode="timed_talk", prompt_id="tt.opinion"),
        learner=learner,
    )
    talk = learner.get_timed_talk(user_id, created.id)
    assert talk is not None
    assert talk.target_s == 90
    assert talk.prompt_id == "tt.opinion"
    with session_factory() as db:
        row = db.get(SessionRow, created.id)
        assert row is not None
        row.status = "ended"
        db.commit()
    created2 = _create_session_sync(
        session_factory,
        clock,
        user_id,
        schemas.SessionCreateRequest(
            mode="timed_talk",
            prompt_id="tt.opinion",
            duration_s=60,
            retell_of_session_id=created.id,
        ),
        learner=learner,
    )
    assert learner.get_timed_talk(user_id, created2.id).retell_of_session_id == created.id
    with session_factory() as db:
        row2 = db.get(SessionRow, created2.id)
        assert row2 is not None
        row2.status = "ended"
        db.commit()
    with pytest.raises(InvalidTimedTalk):
        _create_session_sync(
            session_factory,
            clock,
            user_id,
            schemas.SessionCreateRequest(
                mode="timed_talk",
                prompt_id="tt.opinion",
                duration_s=60,
                retell_of_session_id=created.id,
            ),
            learner=learner,
        )


def test_retell_other_user_404(session_factory: sessionmaker[Session]) -> None:
    clock = FixedClock(datetime(2026, 6, 1, 12, tzinfo=UTC))
    user_id = _local_user(session_factory, clock)
    now = clock.now().isoformat().replace("+00:00", "Z")
    with session_factory() as db:
        other_user = User(created_at=now)
        db.add(other_user)
        db.flush()
        other = SessionRow(
            user_id=int(other_user.id),
            mode="timed_talk",
            status="ended",
            started_at=now,
        )
        db.add(other)
        db.commit()
        sid = other.id
        other_user_id = int(other_user.id)
    learner = LearnerService(session_factory, clock, user_id=other_user_id)
    learner.upsert_timed_talk(
        other_user_id,
        sid,
        TimedTalkInput(prompt_id="tt.opinion", target_s=90),
    )
    with pytest.raises(NotFound):
        _create_session_sync(
            session_factory,
            clock,
            user_id,
            schemas.SessionCreateRequest(
                mode="timed_talk",
                prompt_id="tt.opinion",
                retell_of_session_id=sid,
            ),
            learner=LearnerService(session_factory, clock, user_id=user_id),
        )


def test_vocab_omits_markers_unless_timed_talk(session_factory: sessionmaker[Session]) -> None:
    with session_factory() as db:
        s = SessionRow(mode="conversation", status="analyzing")
        db.add(s)
        db.flush()
        db.add(Turn(session_id=s.id, idx=0, speaker="learner", text_display="I think so."))
        db.commit()
        sid = s.id
    stage1 = {"turns": [{"turn_id": 1, "idx": 0, "tokens": ["think"], "filler_count": 0}]}
    out = run_vocab_stage(stage1, session_factory=session_factory, session_id=sid, new_words_max=5)
    assert "markers" not in out
    with session_factory() as db:
        s2 = SessionRow(mode="timed_talk", status="analyzing")
        db.add(s2)
        db.flush()
        db.add(Turn(session_id=s2.id, idx=0, speaker="learner", text_display="I think we should."))
        db.commit()
        sid2 = s2.id
    out2 = run_vocab_stage(
        stage1, session_factory=session_factory, session_id=sid2, new_words_max=5,
    )
    assert "markers" in out2
    assert len(out2["markers"]) == 3


def test_join_learner_text_display() -> None:
    turns = [
        {"idx": 1, "speaker": "coach", "text_display": "hi"},
        {"idx": 0, "speaker": "learner", "text_display": "first"},
        {"idx": 2, "speaker": "learner", "text_display": "second"},
    ]
    assert join_learner_text_display(turns) == "first second"


class _AdvancingClock:
    def __init__(self, start: datetime) -> None:
        self._now = start

    def now(self) -> datetime:
        return self._now

    def advance(self, seconds: float) -> None:
        self._now = self._now + timedelta(seconds=seconds)


class _AcquireSpyManager(ModelManager):
    def __init__(self, inner: ModelManager) -> None:
        self._inner = inner
        self.acquire_roles: list[str] = []

    async def acquire(self, role: RoleName, *args: Any, **kwargs: Any) -> Any:
        self.acquire_roles.append(role)
        return await self._inner.acquire(role, *args, **kwargs)

    async def release(self, handle: Any) -> None:
        return await self._inner.release(handle)

    async def shutdown(self) -> None:
        return await self._inner.shutdown()


def _voice_manager(vad: FakeVAD, asr: SpyASR, *, llm: FakeLLM | None = None) -> ModelManager:
    llm = llm or FakeLLM()
    tts = FakeTTS()
    cfg = stub_manager_yaml_config()

    def create(role: RoleName) -> Any:
        if role == "vad":
            return vad
        if role == "asr_a":
            return asr
        if role == "conversation_llm":
            return llm
        if role == "tts_coach":
            return tts
        return FakeTTS()

    async def unload(_p: Any, _r: RoleName) -> None:
        return None

    reg = ModelRegistry(config=cfg, create=create, load=lambda _p, _r: None, unload=unload)
    return ModelManager(registry=reg, initial_profile="live")


def _timed_talk_voice_session(
    session_factory: sessionmaker[Session],
    clock: _AdvancingClock | FixedClock,
    *,
    target_s: int = 60,
) -> tuple[int, int, LearnerService]:
    user_id = _local_user(session_factory, clock)  # type: ignore[arg-type]
    learner = LearnerService(session_factory, clock, user_id=user_id)
    created = _create_session_sync(
        session_factory,
        clock,
        user_id,
        schemas.SessionCreateRequest(
            mode="timed_talk",
            prompt_id="tt.opinion",
            duration_s=target_s,  # type: ignore[arg-type]
        ),
        learner=learner,
    )
    return created.id, user_id, learner


async def _run_timer_finish_test() -> None:
    settings = load_settings()
    run_migrations(settings)
    engine = create_engine_for_settings(settings)
    factory = sessionmaker(bind=engine, autoflush=False, autocommit=False)
    with factory() as db:
        sync_concepts(db, load_concepts(default_concepts_path()))
    tmp = settings.data_dir
    t0 = datetime(2026, 6, 1, 12, 0, tzinfo=UTC)
    clock = _AdvancingClock(t0)
    sid, _uid, _learner = _timed_talk_voice_session(factory, clock, target_s=60)
    vad = FakeVAD(min_segment_ms=400)
    asr = SpyASR(session_factory=factory, data_dir=tmp, empty_text=True)
    base_mgr = _voice_manager(vad, asr)
    finished = asyncio.Event()

    async def on_talk_finished(_reason: str) -> None:
        finished.set()

    async def speak_close() -> None:
        finished.set()

    events: list[object] = []

    async def emit(ev: object) -> None:
        events.append(ev)

    loop = VoiceLoop(
        sid,
        session_factory=factory,
        model_manager=base_mgr,
        audio_store=AudioStore(tmp),
        settings=settings.model_copy(
            update={
                "turn_policy": TurnPolicySettings(
                    default_handsfree=False,
                    min_utterance_ms=400,
                    max_utterance_ms=30_000,
                    preroll_ms=300,
                ),
            },
        ),
        emit=emit,  # type: ignore[arg-type]
        speak_close=speak_close,
        on_talk_finished=on_talk_finished,
        clock=clock,
    )
    await asyncio.wait_for(loop.start(), timeout=2.0)
    clock.advance(60.05)
    await asyncio.wait_for(finished.wait(), timeout=2.0)
    await loop.close()
    engine.dispose()


def test_voice_loop_timer_finish_no_deadlock() -> None:
    asyncio.run(_run_timer_finish_test())


async def _run_talk_order_and_llm_test() -> None:
    settings = load_settings()
    run_migrations(settings)
    engine = create_engine_for_settings(settings)
    factory = sessionmaker(bind=engine, autoflush=False, autocommit=False)
    with factory() as db:
        sync_concepts(db, load_concepts(default_concepts_path()))
    tmp = settings.data_dir
    clock = FixedClock(datetime(2026, 6, 1, 12, tzinfo=UTC))
    sid, _uid, _learner = _timed_talk_voice_session(factory, clock, target_s=90)
    vad = FakeVAD(min_segment_ms=400)
    asr = SpyASR(session_factory=factory, data_dir=tmp, empty_text=True)
    inner = _voice_manager(vad, asr)
    mgr = _AcquireSpyManager(inner)
    order: list[str] = []
    finished = asyncio.Event()

    async def emit(ev: object) -> None:
        if isinstance(ev, TalkEndEvent):
            order.append("talk_end")
        elif isinstance(ev, CoachEvent):
            order.append("coach")

    async def emit_audio(_ev: object, _data: bytes) -> None:
        return None

    async def on_talk_finished(_reason: str) -> None:
        finished.set()

    engine_conv = ConversationEngine(
        sid,
        session_factory=factory,
        model_manager=mgr,
        settings=settings,
        emit=emit,  # type: ignore[arg-type]
        emit_audio=emit_audio,
        clock=clock,
    )
    loop = VoiceLoop(
        sid,
        session_factory=factory,
        model_manager=mgr,
        audio_store=AudioStore(tmp),
        settings=settings,
        emit=emit,  # type: ignore[arg-type]
        speak_close=engine_conv.speak_close,
        on_talk_finished=on_talk_finished,
        clock=clock,
    )
    await loop.start()
    await loop.on_end_turn()
    await asyncio.wait_for(finished.wait(), timeout=5.0)
    await loop.close()
    assert order.index("talk_end") < order.index("coach")
    assert "conversation_llm" not in mgr.acquire_roles
    assert "tts_coach" in mgr.acquire_roles
    assert "coach" in order
    engine.dispose()
    with factory() as db:
        coach_turn = db.scalars(
            select(Turn).where(Turn.session_id == sid, Turn.speaker == "coach"),
        ).first()
        assert coach_turn is not None
        assert coach_turn.text_display == "Thanks. I'll review that talk."


def test_talk_end_before_close_and_no_conversation_llm() -> None:
    asyncio.run(_run_talk_order_and_llm_test())


async def _run_one_buffer_one_turn() -> None:
    settings = load_settings()
    run_migrations(settings)
    engine = create_engine_for_settings(settings)
    factory = sessionmaker(bind=engine, autoflush=False, autocommit=False)
    with factory() as db:
        sync_concepts(db, load_concepts(default_concepts_path()))
    tmp = settings.data_dir
    clock = FixedClock(datetime(2026, 6, 1, 12, tzinfo=UTC))
    sid, _uid, _learner = _timed_talk_voice_session(factory, clock, target_s=90)
    vad = FakeVAD(min_segment_ms=400)
    asr = SpyASR(session_factory=factory, data_dir=tmp)
    mgr = _voice_manager(vad, asr)
    finished = asyncio.Event()

    async def emit(_ev: object) -> None:
        return None

    async def on_talk_finished(_reason: str) -> None:
        finished.set()

    loop = VoiceLoop(
        sid,
        session_factory=factory,
        model_manager=mgr,
        audio_store=AudioStore(tmp),
        settings=settings,
        emit=emit,  # type: ignore[arg-type]
        on_talk_finished=on_talk_finished,
        clock=clock,
    )
    await loop.start()
    for _ in range(50):
        await loop.on_audio(_loop_frame_20ms())
    await loop.on_audio(_loop_frame_20ms(loud=True))
    for _ in range(10):
        await loop.on_audio(_loop_frame_20ms(loud=True))
    await loop.on_end_turn()
    await asyncio.wait_for(finished.wait(), timeout=5.0)
    with factory() as db:
        turns = db.scalars(
            select(Turn).where(Turn.session_id == sid, Turn.speaker == "learner"),
        ).all()
        assert len(turns) == 1
        assert asr.pcm_at_first_call
    await loop.close()
    engine.dispose()


def test_one_learner_turn_holds_whole_buffer() -> None:
    asyncio.run(_run_one_buffer_one_turn())


async def _run_on_text_bad() -> None:
    settings = load_settings()
    run_migrations(settings)
    engine = create_engine_for_settings(settings)
    factory = sessionmaker(bind=engine, autoflush=False, autocommit=False)
    clock = FixedClock(datetime(2026, 6, 1, 12, tzinfo=UTC))
    sid, _uid, _learner = _timed_talk_voice_session(factory, clock)
    vad = FakeVAD(min_segment_ms=400)
    asr = SpyASR(session_factory=factory, data_dir=settings.data_dir)
    mgr = _voice_manager(vad, asr)
    errors: list[ErrorEvent] = []

    async def emit(ev: object) -> None:
        if isinstance(ev, ErrorEvent):
            errors.append(ev)

    loop = VoiceLoop(
        sid,
        session_factory=factory,
        model_manager=mgr,
        audio_store=AudioStore(settings.data_dir),
        settings=settings,
        emit=emit,  # type: ignore[arg-type]
        clock=clock,
    )
    await loop.start()
    await loop.on_text("hello this should not become a turn")
    await loop.close()
    assert errors and errors[0].code == "BAD_TEXT"
    with factory() as db:
        assert not db.scalars(select(Turn).where(Turn.session_id == sid)).all()
    engine.dispose()


def test_timed_talk_on_text_emits_bad_text() -> None:
    asyncio.run(_run_on_text_bad())


def test_persist_timed_talk_row_idempotent(session_factory: sessionmaker[Session]) -> None:
    settings = load_settings()
    clock = FixedClock(datetime(2026, 6, 1, 12, tzinfo=UTC))
    user_id = _local_user(session_factory, clock)
    learner = LearnerService(session_factory, clock, user_id=user_id)
    with session_factory() as db:
        conv = SessionRow(mode="conversation", status="analyzing", user_id=user_id)
        db.add(conv)
        db.add(SessionRow(mode="timed_talk", status="analyzing", user_id=user_id))
        db.commit()
    with session_factory() as db:
        talk = db.scalars(
            select(SessionRow).where(
                SessionRow.user_id == user_id,
                SessionRow.mode == "timed_talk",
            ),
        ).first()
        conv = db.scalars(
            select(SessionRow).where(
                SessionRow.user_id == user_id,
                SessionRow.mode == "conversation",
            ),
        ).first()
        assert talk is not None and conv is not None
        conv_id, talk_id = int(conv.id), int(talk.id)
    learner.upsert_timed_talk(
        user_id,
        talk_id,
        TimedTalkInput(prompt_id="tt.opinion", target_s=90),
    )
    stage7 = {"metrics": {"words": 42, "fillers_per_100w": 3.5}}
    stage8 = {
        "markers": [
            {"id": "point", "present": True, "quote": "I think so."},
            {"id": "reason", "present": False, "quote": None},
            {"id": "example", "present": False, "quote": None},
        ],
    }
    empty = {"turns": [], "findings": [], "edits": [], "sentences": []}
    run_persist_stage(
        session_factory=session_factory,
        learner=learner,
        session_id=talk_id,
        stage4=empty,
        stage5=empty,
        stage6=empty,
        stage8=stage8,
        stage7=stage7,
        grammar=settings.grammar,
        gmap_version="gmap.v1",
    )
    row = learner.get_timed_talk(user_id, talk_id)
    assert row is not None
    assert row.word_count == 42
    assert row.fillers_per_100 == 3.5
    with session_factory() as db:
        count = (
            db.scalar(
                select(func.count())
                .select_from(TimedTalk)
                .where(TimedTalk.session_id == talk_id),
            )
            or 0
        )
        assert count == 1
    run_persist_stage(
        session_factory=session_factory,
        learner=learner,
        session_id=talk_id,
        stage4=empty,
        stage5=empty,
        stage6=empty,
        stage8=stage8,
        stage7={"metrics": {"words": 50, "fillers_per_100w": 4.0}},
        grammar=settings.grammar,
        gmap_version="gmap.v1",
    )
    row2 = learner.get_timed_talk(user_id, talk_id)
    assert row2 is not None and row2.word_count == 50
    with session_factory() as db:
        count2 = (
            db.scalar(
                select(func.count())
                .select_from(TimedTalk)
                .where(TimedTalk.session_id == talk_id),
            )
            or 0
        )
        assert count2 == 1
    run_persist_stage(
        session_factory=session_factory,
        learner=learner,
        session_id=conv_id,
        stage4=empty,
        stage5=empty,
        stage6=empty,
        stage8=stage8,
        stage7=stage7,
        grammar=settings.grammar,
        gmap_version="gmap.v1",
    )
    assert learner.get_timed_talk(user_id, conv_id) is None


def test_marker_does_not_insert_observation(session_factory: sessionmaker[Session]) -> None:
    settings = load_settings()
    clock = FixedClock(datetime(2026, 6, 1, 12, tzinfo=UTC))
    user_id = _local_user(session_factory, clock)
    learner = LearnerService(session_factory, clock, user_id=user_id)
    with session_factory() as db:
        s = SessionRow(mode="timed_talk", status="analyzing", user_id=user_id)
        db.add(s)
        db.commit()
        sid = s.id
        learner.upsert_timed_talk(user_id, sid, TimedTalkInput(prompt_id="tt.opinion", target_s=90))
        before = db.scalar(select(func.count()).select_from(Observation)) or 0
    stage8 = {
        "markers": [
            {"id": "point", "present": True, "quote": "I think."},
            {"id": "reason", "present": True, "quote": "because."},
            {"id": "example", "present": False, "quote": None},
        ],
    }
    empty = {"turns": [], "findings": [], "edits": [], "sentences": []}
    run_persist_stage(
        session_factory=session_factory,
        learner=learner,
        session_id=sid,
        stage4=empty,
        stage5=empty,
        stage6=empty,
        stage8=stage8,
        stage7={"metrics": {"words": 10}},
        grammar=settings.grammar,
        gmap_version="gmap.v1",
    )
    with session_factory() as db:
        after = db.scalar(select(func.count()).select_from(Observation)) or 0
        assert after == before


class _ReviewCtx:
    def is_cancelled(self) -> bool:
        return False

    def is_stopping(self) -> bool:
        return False


def test_retell_delta_shape(session_factory: sessionmaker[Session]) -> None:
    settings = load_settings()
    clock = FixedClock(datetime(2026, 6, 10, 12, tzinfo=UTC))
    user_id = _local_user(session_factory, clock)
    learner = LearnerService(session_factory, clock, user_id=user_id)
    markers_orig = json.dumps(
        [
            {"id": "point", "present": False, "quote": None},
            {"id": "reason", "present": True, "quote": "because"},
            {"id": "example", "present": False, "quote": None},
        ],
        separators=(",", ":"),
    )
    markers_retell = [
        {"id": "point", "present": True, "quote": "I think"},
        {"id": "reason", "present": True, "quote": "because"},
        {"id": "example", "present": False, "quote": None},
    ]
    with session_factory() as db:
        orig = SessionRow(
            mode="timed_talk",
            status="analyzed",
            user_id=user_id,
            started_at="2026-06-10T12:00:00Z",
            ended_at="2026-06-10T12:05:00Z",
        )
        retell = SessionRow(
            mode="timed_talk",
            status="analyzing",
            user_id=user_id,
            started_at="2026-06-10T13:00:00Z",
        )
        db.add(orig)
        db.add(retell)
        db.commit()
        orig_id, retell_id = int(orig.id), int(retell.id)
    learner.upsert_timed_talk(
        user_id,
        orig_id,
        TimedTalkInput(
            prompt_id="tt.opinion",
            target_s=90,
            word_count=80,
            fillers_per_100=2.0,
            markers_json=markers_orig,
        ),
    )
    learner.upsert_timed_talk(
        user_id,
        retell_id,
        TimedTalkInput(
            prompt_id="tt.opinion",
            target_s=90,
            word_count=100,
            fillers_per_100=4.5,
            retell_of_session_id=orig_id,
            markers_json=json.dumps(markers_retell, separators=(",", ":")),
        ),
    )
    asyncio.run(
        run_review_stage(
            _ReviewCtx(),
            session_factory=session_factory,
            model_manager=ModelManager(),
            settings=settings,
            categories=load_review_categories(),
            prompts=load_review_prompts(),
            session_id=retell_id,
            stage1={"turns": []},
            stage3={"turns": []},
            stage4={"gec": "skipped"},
            stage6={"findings": []},
            stage7={"metrics": {"words": 100, "learner_turns": 0}},
            stage8={"markers": markers_retell, "new_words": []},
            clock=clock,
            learner=learner,
        )
    )
    with session_factory() as db:
        review = db.scalars(select(Review).where(Review.session_id == retell_id)).first()
        assert review is not None
        content = json.loads(review.content_json)
    delta = content["retell_delta"]
    assert set(delta.keys()) == {"word_count", "fillers_per_100", "markers_gained"}
    assert delta["word_count"] == 20
    assert delta["fillers_per_100"] == 2.5
    assert delta["markers_gained"] == ["point"]