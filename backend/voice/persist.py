from __future__ import annotations

import asyncio
import io
import json
import math
import wave
from typing import Any

from sqlalchemy import func, select
from sqlalchemy.orm import Session, sessionmaker

from backend.providers.base import Transcript, Word
from backend.storage.audio_store import AudioStore
from backend.storage.models import Turn
from backend.storage.temp_audio import learner_temp_audio_relpath
from backend.voice.text_live import clean_text_live

_SAMPLE_RATE = 16_000


def pcm16_to_wav_bytes(pcm16: bytes, *, sample_rate: int = _SAMPLE_RATE) -> bytes:
    buf = io.BytesIO()
    with wave.open(buf, "wb") as wf:
        wf.setnchannels(1)
        wf.setsampwidth(2)
        wf.setframerate(sample_rate)
        wf.writeframes(pcm16)
    return buf.getvalue()


def _conf_json(value: float) -> float | None:
    if isinstance(value, float) and math.isnan(value):
        return None
    return value


def words_to_json(words: list[Word]) -> str:
    payload = [
        {
            "w": w.text,
            "start_ms": w.start_ms,
            "end_ms": w.end_ms,
            "conf": _conf_json(w.conf),
        }
        for w in words
    ]
    return json.dumps(payload)


def _next_turn_idx(db: Session, session_id: int) -> int:
    current = db.scalar(
        select(func.max(Turn.idx)).where(Turn.session_id == session_id)
    )
    return 0 if current is None else int(current) + 1


def _relative_audio_path(session_id: int, idx: int) -> str:
    return learner_temp_audio_relpath(session_id, idx)


def _insert_learner_turn_sync(
    session_factory: sessionmaker[Session],
    audio_store: AudioStore | None,
    session_id: int,
    *,
    started_ms: int | None,
    ended_ms: int | None,
    pcm16: bytes | None,
    text_display: str | None,
    text_live: str | None = None,
    asr_info: dict[str, Any],
) -> tuple[int, int, str | None]:
    with session_factory() as db:
        idx = _next_turn_idx(db, session_id)
        audio_rel: str | None = None
        if pcm16 is not None:
            if audio_store is None:
                msg = "audio_store required when persisting learner audio"
                raise RuntimeError(msg)
            wav = pcm16_to_wav_bytes(pcm16)
            audio_rel = _relative_audio_path(session_id, idx)
            audio_store.save(session_id, idx, wav, suffix="wav")
        turn = Turn(
            session_id=session_id,
            idx=idx,
            speaker="learner",
            text_display=text_display,
            text_live=text_live,
            started_ms=started_ms,
            ended_ms=ended_ms,
            audio_path=audio_rel,
            asr_info_json=json.dumps(asr_info),
        )
        db.add(turn)
        try:
            db.commit()
        except Exception:
            db.rollback()
            if pcm16 is not None:
                audio_store.delete(session_id, idx, suffix="wav")
            raise
        db.refresh(turn)
        return turn.id, idx, audio_rel


async def persist_learner_turn_audio(
    session_factory: sessionmaker[Session],
    audio_store: AudioStore,
    session_id: int,
    *,
    pcm16: bytes,
    started_ms: int,
    ended_ms: int,
) -> tuple[int, int, str]:
    turn_id, idx, audio_rel = await asyncio.to_thread(
        _insert_learner_turn_sync,
        session_factory,
        audio_store,
        session_id,
        started_ms=started_ms,
        ended_ms=ended_ms,
        pcm16=pcm16,
        text_display=None,
        text_live=None,
        asr_info={},
    )
    assert audio_rel is not None
    return turn_id, idx, audio_rel


async def persist_typed_turn(
    session_factory: sessionmaker[Session],
    session_id: int,
    *,
    text: str,
) -> tuple[int, int]:
    turn_id, idx, _audio = await asyncio.to_thread(
        _insert_learner_turn_sync,
        session_factory,
        None,
        session_id,
        started_ms=None,
        ended_ms=None,
        pcm16=None,
        text_display=text,
        text_live=text,
        asr_info={"source": "typed"},
    )
    return turn_id, idx


def _update_turn_asr_sync(
    session_factory: sessionmaker[Session],
    turn_id: int,
    transcript: Transcript,
    *,
    audio_ms: int,
    asr_ms: int,
    error_code: str | None = None,
) -> str | None:
    with session_factory() as db:
        turn = db.get(Turn, turn_id)
        if turn is None:
            msg = f"turn not found: {turn_id}"
            raise RuntimeError(msg)
        if error_code is not None:
            turn.asr_info_json = json.dumps({"error": error_code})
            db.commit()
            return None
        avg = transcript.avg_conf
        raw = transcript.text
        turn.text_display = raw
        turn.text_live = clean_text_live(raw)
        turn.words_json = words_to_json(transcript.words)
        turn.asr_info_json = json.dumps(
            {
                "model": transcript.model,
                "avg_conf": _conf_json(avg) if avg is not None else None,
                "verbatim": transcript.verbatim,
            }
        )
        turn.latency_json = json.dumps({"audio_ms": audio_ms, "asr_ms": asr_ms})
        db.commit()
        return turn.text_live


async def update_turn_after_asr(
    session_factory: sessionmaker[Session],
    turn_id: int,
    transcript: Transcript | None,
    *,
    audio_ms: int,
    asr_ms: int,
    error_code: str | None = None,
) -> str | None:
    return await asyncio.to_thread(
        _update_turn_asr_sync,
        session_factory,
        turn_id,
        transcript if transcript is not None else Transcript("", [], float("nan"), "", False),
        audio_ms=audio_ms,
        asr_ms=asr_ms,
        error_code=error_code,
    )
