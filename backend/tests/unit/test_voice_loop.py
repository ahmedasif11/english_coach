from __future__ import annotations

import asyncio
import json
import struct
import wave
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import pytest
from sqlalchemy import select
from sqlalchemy.orm import Session, sessionmaker

from backend.app.analysis.audio_pcm import load_pcm16_mono
from backend.app.core.config import TurnPolicySettings, load_settings
from backend.app.core.errors import Conflict, ProviderTimeout, ProviderUnavailable
from backend.app.models_mgr.manager import ModelManager
from backend.app.models_mgr.registry import ManagerYamlConfig, ModelRegistry, RoleName
from backend.app.providers.base import Transcript, Word
from backend.app.providers.fakes import FakeLLM, FakeTTS, FakeVAD
from backend.app.storage.audio_store import AudioStore
from backend.app.storage.db import create_engine_for_path, database_path, run_migrations
from backend.app.storage.models import Session as SessionRow
from backend.app.storage.models import Turn
from backend.app.voice.events import AsrEvent, ErrorEvent, StateEvent
from backend.app.voice.loop import LearnerTurn, VoiceLoop


def _frame_20ms(*, loud: bool = False) -> bytes:
    n = 320
    value = 9000 if loud else 0
    return struct.pack(f"<{n}h", *([value] * n))


def _session_factory() -> sessionmaker[Session]:
    settings = load_settings()
    run_migrations(settings)
    engine = create_engine_for_path(database_path(settings))
    return sessionmaker(bind=engine, autoflush=False, autocommit=False)


def _active_session(factory: sessionmaker[Session]) -> int:
    with factory() as db:
        row = SessionRow(mode="conversation", status="active")
        db.add(row)
        db.commit()
        db.refresh(row)
        return int(row.id)


def _inactive_session(factory: sessionmaker[Session]) -> int:
    with factory() as db:
        row = SessionRow(mode="conversation", status="ended")
        db.add(row)
        db.commit()
        db.refresh(row)
        return int(row.id)


@dataclass
class SpyASR:
    name: str = "spy-asr"
    timeout_once: bool = False
    unavailable: bool = False
    empty_text: bool = False
    nan_conf: bool = False
    calls: int = 0
    pcm_at_first_call: bytes = b""
    saw_wav_before_call: bool = False
    session_factory: sessionmaker[Session] | None = None
    data_dir: Path | None = None

    async def transcribe(
        self,
        pcm16: bytes,
        sr: int = 16_000,
        *,
        hints: list[str] | None = None,
    ) -> Transcript:
        self.calls += 1
        self.pcm_at_first_call = pcm16
        assert self.session_factory is not None
        assert self.data_dir is not None
        with self.session_factory() as db:
            turn = db.scalars(select(Turn).order_by(Turn.id.desc())).first()
            assert turn is not None
            assert turn.audio_path
            assert turn.words_json is None
            wav = self.data_dir / turn.audio_path
            assert wav.is_file()
            with wave.open(str(wav), "rb") as wf:
                assert wf.getnchannels() == 1
                assert wf.getsampwidth() == 2
                assert wf.getframerate() == 16_000
            self.saw_wav_before_call = True
        if self.unavailable:
            raise ProviderUnavailable("down")
        if self.timeout_once and self.calls == 1:
            raise ProviderTimeout("slow")
        if self.timeout_once and self.calls == 2:
            pass
        conf = float("nan") if self.nan_conf else 0.92
        text = "" if self.empty_text else "hello there"
        return Transcript(
            text=text,
            words=[Word(text="hello", start_ms=0, end_ms=100, conf=conf)],
            avg_conf=conf,
            model=self.name,
            verbatim=False,
        )


@dataclass
class HangingASR(SpyASR):
    """Blocks on first transcribe until cancelled or until timeout fires."""

    async def transcribe(
        self,
        pcm16: bytes,
        sr: int = 16_000,
        *,
        hints: list[str] | None = None,
    ) -> Transcript:
        self.calls += 1
        if self.calls == 1:
            await asyncio.Event().wait()
        assert self.session_factory is not None
        assert self.data_dir is not None
        with self.session_factory() as db:
            turn = db.scalars(select(Turn).order_by(Turn.id.desc())).first()
            assert turn is not None
            assert turn.audio_path
            wav = self.data_dir / turn.audio_path
            assert wav.is_file()
            self.saw_wav_before_call = True
        conf = float("nan") if self.nan_conf else 0.92
        return Transcript(
            text="hello there",
            words=[Word(text="hello", start_ms=0, end_ms=100, conf=conf)],
            avg_conf=conf,
            model=self.name,
            verbatim=False,
        )


@dataclass
class VoiceHarness:
    vad: FakeVAD
    asr: SpyASR
    manager: ModelManager | None = None
    loop: VoiceLoop | None = None
    events: list[object] = field(default_factory=list)
    replies: list[LearnerTurn] = field(default_factory=list)
    reply_raises: bool = False


def _manager(
    vad: FakeVAD,
    asr: SpyASR,
    *,
    llm: FakeLLM | None = None,
    tts: FakeTTS | None = None,
) -> ModelManager:
    llm = llm or FakeLLM()
    tts = tts or FakeTTS()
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
        if role == "asr_a":
            return asr
        if role == "conversation_llm":
            return llm
        if role == "tts_coach":
            return tts
        return SpyASR(name=f"fake-{role}")

    async def unload(_p: Any, _r: RoleName) -> None:
        return None

    reg = ModelRegistry(
        config=cfg,
        create=create,
        load=lambda _p, _r: None,
        unload=unload,
    )
    return ModelManager(registry=reg, initial_profile="live")


def _settings(tmp_path: Path) -> Any:
    return load_settings().model_copy(
        update={
            "data_dir": tmp_path,
            "turn_policy": TurnPolicySettings(
                default_handsfree=False,
                min_utterance_ms=400,
                max_utterance_ms=30_000,
                preroll_ms=300,
            ),
        }
    )


async def _build_loop(
    factory: sessionmaker[Session],
    tmp_path: Path,
    *,
    vad: FakeVAD | None = None,
    asr: SpyASR | None = None,
    reply: bool = True,
) -> VoiceHarness:
    harness = VoiceHarness(
        vad=vad or FakeVAD(min_segment_ms=400),
        asr=asr or SpyASR(session_factory=factory, data_dir=tmp_path),
    )
    harness.asr.session_factory = factory
    harness.asr.data_dir = tmp_path
    harness.manager = _manager(harness.vad, harness.asr)

    async def emit(ev: object) -> None:
        harness.events.append(ev)

    async def reply_cb(turn: LearnerTurn) -> None:
        if harness.reply_raises:
            raise RuntimeError("reply broke")
        harness.replies.append(turn)

    settings = _settings(tmp_path)
    sid = _active_session(factory)
    loop = VoiceLoop(
        sid,
        session_factory=factory,
        model_manager=harness.manager,
        audio_store=AudioStore(tmp_path),
        settings=settings,
        emit=emit,  # type: ignore[arg-type]
        reply=reply_cb if reply else None,
    )
    harness.loop = loop
    await asyncio.wait_for(loop.start(), timeout=2.0)
    return harness


async def _ptt_turn(harness: VoiceHarness) -> None:
    assert harness.loop is not None
    loop = harness.loop
    await loop.on_ptt(True)
    for _ in range(25):
        await loop.on_audio(_frame_20ms(loud=True))
    await loop.on_ptt(False)
    await asyncio.sleep(0.05)


@pytest.fixture
def session_factory() -> sessionmaker[Session]:
    settings = load_settings()
    run_migrations(settings)
    engine = create_engine_for_path(database_path(settings))
    factory = sessionmaker(bind=engine, autoflush=False, autocommit=False)
    yield factory
    engine.dispose()


def test_event_order_and_persist_before_asr(
    session_factory: sessionmaker[Session], tmp_path: Path
) -> None:
    async def _run() -> None:
        harness = await _build_loop(session_factory, tmp_path)
        await _ptt_turn(harness)
        await asyncio.sleep(0.1)
        states = [e.v for e in harness.events if isinstance(e, StateEvent)]
        assert states[:4] == ["listening", "transcribing", "thinking", "listening"]
        assert any(isinstance(e, AsrEvent) for e in harness.events)
        assert harness.asr.saw_wav_before_call
        assert harness.loop is not None
        await harness.loop.close()

    asyncio.run(_run())


def test_idx_increments_and_pcm_roundtrip(
    session_factory: sessionmaker[Session], tmp_path: Path
) -> None:
    async def _run() -> None:
        harness = await _build_loop(session_factory, tmp_path)
        for _ in range(3):
            await _ptt_turn(harness)
            await asyncio.sleep(0.08)
        assert harness.loop is not None
        await harness.loop.close()

    asyncio.run(_run())
    with session_factory() as db:
        idxs = [
            t.idx
            for t in db.scalars(
                select(Turn).where(Turn.speaker == "learner").order_by(Turn.idx)
            ).all()
        ]
    assert idxs == [0, 1, 2]
    with session_factory() as db:
        turn = db.scalars(select(Turn).where(Turn.idx == 0)).first()
        assert turn is not None
        assert turn.audio_path and not turn.audio_path.startswith("/")
        assert turn.audio_path.endswith(".wav")
        pcm, sr = load_pcm16_mono(tmp_path / turn.audio_path, data_dir=tmp_path)  # type: ignore[arg-type]
    assert sr == 16_000
    assert pcm and len(pcm) % 2 == 0


def test_nan_conf_stored_as_null(
    session_factory: sessionmaker[Session], tmp_path: Path
) -> None:
    async def _run() -> None:
        asr = SpyASR(session_factory=session_factory, data_dir=tmp_path, nan_conf=True)
        harness = await _build_loop(session_factory, tmp_path, asr=asr)
        await _ptt_turn(harness)
        await asyncio.sleep(0.1)
        assert harness.loop is not None
        await harness.loop.close()

    asyncio.run(_run())
    with session_factory() as db:
        turn = db.scalars(select(Turn).order_by(Turn.id.desc())).first()
        assert turn is not None
        words = json.loads(turn.words_json or "[]")
        assert words[0]["conf"] is None


def test_asr_timeout_retried_once(
    session_factory: sessionmaker[Session], tmp_path: Path
) -> None:
    async def _run() -> None:
        asr = SpyASR(session_factory=session_factory, data_dir=tmp_path, timeout_once=True)
        harness = await _build_loop(session_factory, tmp_path, asr=asr)
        await _ptt_turn(harness)
        await asyncio.sleep(0.12)
        assert harness.asr.calls == 2
        assert harness.loop is not None
        await harness.loop.close()

    asyncio.run(_run())


def test_asr_empty_text_no_event_no_reply(
    session_factory: sessionmaker[Session], tmp_path: Path
) -> None:
    async def _run() -> None:
        asr = SpyASR(session_factory=session_factory, data_dir=tmp_path, empty_text=True)
        harness = await _build_loop(session_factory, tmp_path, asr=asr)
        await _ptt_turn(harness)
        await asyncio.sleep(0.1)
        assert harness.replies == []
        assert not any(isinstance(e, AsrEvent) for e in harness.events)
        assert harness.loop is not None
        await harness.loop.close()

    asyncio.run(_run())


def test_asr_unavailable_keeps_row_no_reply(
    session_factory: sessionmaker[Session], tmp_path: Path
) -> None:
    async def _run() -> None:
        asr = SpyASR(session_factory=session_factory, data_dir=tmp_path, unavailable=True)
        harness = await _build_loop(session_factory, tmp_path, asr=asr)
        await _ptt_turn(harness)
        await asyncio.sleep(0.1)
        assert harness.replies == []
        assert any(isinstance(e, ErrorEvent) and e.code == "ASR_FAILED" for e in harness.events)
        assert harness.loop is not None
        await harness.loop.close()

    asyncio.run(_run())
    with session_factory() as db:
        turn = db.scalars(select(Turn).order_by(Turn.id.desc())).first()
        assert turn is not None
        assert turn.audio_path
        info = json.loads(turn.asr_info_json or "{}")
        assert "error" in info


def test_reply_failure_emits_error(
    session_factory: sessionmaker[Session], tmp_path: Path
) -> None:
    async def _run() -> None:
        harness = await _build_loop(session_factory, tmp_path)
        harness.reply_raises = True
        await _ptt_turn(harness)
        await asyncio.sleep(0.1)
        assert any(isinstance(e, ErrorEvent) and e.code == "REPLY_FAILED" for e in harness.events)
        assert harness.loop is not None
        assert harness.loop.state == "listening"
        await harness.loop.close()

    asyncio.run(_run())


def test_frames_dropped_during_thinking(
    session_factory: sessionmaker[Session], tmp_path: Path
) -> None:
    async def _run() -> None:
        slow: list[LearnerTurn] = []

        async def slow_reply(turn: LearnerTurn) -> None:
            slow.append(turn)
            await asyncio.sleep(0.15)

        asr = SpyASR(session_factory=session_factory, data_dir=tmp_path)
        harness = await _build_loop(session_factory, tmp_path, asr=asr, reply=True)
        assert harness.loop is not None
        harness.loop._reply = slow_reply
        await harness.loop.on_ptt(True)
        for _ in range(25):
            await harness.loop.on_audio(_frame_20ms(loud=True))
        await harness.loop.on_ptt(False)
        await asyncio.sleep(0.02)
        dropped = harness.loop._dropped_frames
        await harness.loop.on_audio(_frame_20ms(loud=True))
        assert harness.loop._dropped_frames > dropped
        await asyncio.sleep(0.2)
        await harness.loop.close()

    asyncio.run(_run())


def test_typed_turn(session_factory: sessionmaker[Session], tmp_path: Path) -> None:
    async def _run() -> None:
        harness = await _build_loop(session_factory, tmp_path)
        assert harness.loop is not None
        await harness.loop.on_text("  hello typed  ")
        await asyncio.sleep(0.08)
        assert harness.replies and harness.replies[0].text == "hello typed"
        await harness.loop.close()

    asyncio.run(_run())
    with session_factory() as db:
        turn = db.scalars(select(Turn).order_by(Turn.id.desc())).first()
        assert turn is not None
        assert turn.audio_path is None
        assert json.loads(turn.asr_info_json or "{}") == {"source": "typed"}


def test_start_conflict_on_inactive(
    session_factory: sessionmaker[Session], tmp_path: Path
) -> None:
    async def _run() -> None:
        settings = _settings(tmp_path)
        sid = _inactive_session(session_factory)
        events: list[object] = []

        async def emit(ev: object) -> None:
            events.append(ev)

        loop = VoiceLoop(
            sid,
            session_factory=session_factory,
            model_manager=_manager(FakeVAD(), SpyASR()),
            audio_store=AudioStore(tmp_path),
            settings=settings,
            emit=emit,  # type: ignore[arg-type]
        )
        with pytest.raises(Conflict):
            await loop.start()

    asyncio.run(_run())


def test_close_during_processing_releases_handles(
    session_factory: sessionmaker[Session], tmp_path: Path
) -> None:
    async def _run() -> None:
        harness = await _build_loop(session_factory, tmp_path)
        assert harness.loop is not None
        await harness.loop.on_ptt(True)
        for _ in range(25):
            await harness.loop.on_audio(_frame_20ms(loud=True))
        await harness.loop.on_ptt(False)
        await asyncio.sleep(0.02)
        await harness.loop.close()
        assert harness.manager.health()["roles"]["vad"]["refcount"] == 0
        assert harness.manager.health()["roles"]["asr_a"]["refcount"] == 0

    asyncio.run(_run())


def test_vad_reset_on_start_and_after_turn(
    session_factory: sessionmaker[Session], tmp_path: Path
) -> None:
    async def _run() -> None:
        vad = FakeVAD(min_segment_ms=400)
        harness = await _build_loop(session_factory, tmp_path, vad=vad)
        assert vad.reset_calls >= 1
        before = vad.reset_calls
        await _ptt_turn(harness)
        await asyncio.sleep(0.1)
        assert vad.reset_calls > before
        assert harness.loop is not None
        await harness.loop.close()

    asyncio.run(_run())


def test_reply_not_cancelled_when_longer_than_5s_simulated(
    session_factory: sessionmaker[Session], tmp_path: Path
) -> None:
    async def _run() -> None:
        gate = asyncio.Event()
        harness = await _build_loop(session_factory, tmp_path)

        async def long_reply(turn: LearnerTurn) -> None:
            await gate.wait()
            harness.replies.append(turn)

        assert harness.loop is not None
        harness.loop._reply = long_reply
        await harness.loop.on_ptt(True)
        for _ in range(25):
            await harness.loop.on_audio(_frame_20ms(loud=True))
        await harness.loop.on_ptt(False)
        await asyncio.sleep(0)
        gate.set()
        await asyncio.sleep(0.08)
        assert not any(
            isinstance(e, ErrorEvent) and e.code == "REPLY_FAILED" for e in harness.events
        )
        assert harness.loop.state == "listening"
        assert harness.replies
        await harness.loop.close()

    asyncio.run(_run())


def test_asr_hang_times_out_retries_and_transcribes(
    session_factory: sessionmaker[Session], tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    async def _run() -> None:
        asr = HangingASR(session_factory=session_factory, data_dir=tmp_path)
        harness = await _build_loop(session_factory, tmp_path, asr=asr)
        monkeypatch.setattr("backend.app.voice.loop.asr_timeout_seconds", lambda _ms: 0.02)
        await _ptt_turn(harness)
        await asyncio.sleep(0.15)
        assert asr.calls == 2
        assert any(isinstance(e, AsrEvent) for e in harness.events)
        assert harness.loop is not None
        await harness.loop.close()

    asyncio.run(_run())


def test_persist_failure_emits_turn_failed(
    session_factory: sessionmaker[Session], tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    async def _boom(*_a: object, **_k: object) -> tuple[int, int, str]:
        raise RuntimeError("db down")

    monkeypatch.setattr(
        "backend.app.voice.loop.persist_learner_turn_audio",
        _boom,
    )

    async def _run() -> None:
        harness = await _build_loop(session_factory, tmp_path)
        await _ptt_turn(harness)
        await asyncio.sleep(0.05)
        assert any(
            isinstance(e, ErrorEvent) and e.code == "TURN_FAILED" for e in harness.events
        )
        assert harness.loop is not None
        assert harness.loop.state == "listening"
        await harness.loop.close()

    asyncio.run(_run())


def test_frames_after_enqueue_dropped_no_second_turn(
    session_factory: sessionmaker[Session], tmp_path: Path
) -> None:
    async def _run() -> None:
        harness = await _build_loop(session_factory, tmp_path)
        assert harness.loop is not None
        loop = harness.loop
        await loop.on_ptt(True)
        for _ in range(25):
            await loop.on_audio(_frame_20ms(loud=True))
        await loop.on_ptt(False)
        assert loop.state == "transcribing"
        await loop.on_audio(_frame_20ms(loud=True))
        await loop.on_ptt(True)
        await asyncio.sleep(0.12)
        await loop.close()

    asyncio.run(_run())
    with session_factory() as db:
        count = len(
            list(db.scalars(select(Turn).where(Turn.speaker == "learner")).all())
        )
    assert count == 1


def test_close_cancels_stuck_reply_releases_handles(
    session_factory: sessionmaker[Session],
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr("backend.app.voice.loop._CLOSE_TASK_WAIT_S", 0.05)

    async def _run() -> None:
        gate = asyncio.Event()
        harness = await _build_loop(session_factory, tmp_path)

        async def stuck_reply(turn: LearnerTurn) -> None:
            await gate.wait()

        assert harness.loop is not None
        harness.loop._reply = stuck_reply
        await harness.loop.on_ptt(True)
        for _ in range(25):
            await harness.loop.on_audio(_frame_20ms(loud=True))
        await harness.loop.on_ptt(False)
        await asyncio.sleep(0.08)
        await harness.loop.close()
        assert harness.manager is not None
        assert harness.manager.health()["roles"]["vad"]["refcount"] == 0
        assert harness.manager.health()["roles"]["asr_a"]["refcount"] == 0

    asyncio.run(_run())


def test_voice_module_does_not_touch_learner_writer_tables() -> None:
    root = Path(__file__).resolve().parents[2] / "app" / "voice"
    banned = ("Observation", "Dispute", "ProfileFact")
    for path in root.glob("*.py"):
        text = path.read_text(encoding="utf-8")
        for token in banned:
            assert token not in text, f"{path.name} references {token}"
