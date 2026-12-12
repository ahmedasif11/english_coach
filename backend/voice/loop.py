from __future__ import annotations

import asyncio
import logging
import time
from collections.abc import Awaitable, Callable
from contextlib import suppress
from dataclasses import dataclass

from sqlalchemy import select
from sqlalchemy.orm import Session, sessionmaker

from backend.core.clock import Clock, SystemClock
from backend.core.config import Settings
from backend.core.errors import Conflict, NotFound, ProviderTimeout, ProviderUnavailable
from backend.models_mgr.manager import ModelHandle, ModelManager, transcribe
from backend.providers.base import Transcript
from backend.providers.models_config import load_models_roles
from backend.storage.audio_store import AudioStore
from backend.storage.models import Session as SessionRow
from backend.storage.models import TimedTalk
from backend.usage.meter import session_over_cap_sync
from backend.voice.events import AsrEvent, ErrorEvent, StateEvent, TalkEndEvent, VoiceEvent
from backend.voice.persist import (
    persist_learner_turn_audio,
    persist_typed_turn,
    update_turn_after_asr,
)
from backend.voice.timed_talk import TalkEndReason, TimedTalkBuffer
from backend.voice.turn_policy import CompletedUtterance, TurnPolicy

_LOG = logging.getLogger(__name__)
_PERSIST_TIMEOUT_S = 5.0
_CLOSE_TASK_WAIT_S = 70.0
_MIN_TYPED_LEN = 1
_MAX_TYPED_LEN = 2000


def asr_timeout_seconds(audio_ms: int) -> float:
    audio_s = audio_ms / 1000.0
    return max(5.0, audio_s * 1.0 + 5.0)


@dataclass(frozen=True)
class LearnerTurn:
    session_id: int
    turn_id: int
    idx: int
    text: str
    utterance_end_monotonic: float
    asr_ms: int | None = None


EmitFn = Callable[[VoiceEvent], Awaitable[None]]
ReplyFn = Callable[[LearnerTurn], Awaitable[None]]
StartHook = Callable[[], Awaitable[None]]
CloseHook = Callable[[], Awaitable[None]]
SpeakCloseFn = Callable[[], Awaitable[None]]
TalkFinishedFn = Callable[[TalkEndReason], Awaitable[None]]


class VoiceLoop:
    def __init__(
        self,
        session_id: int,
        *,
        session_factory: sessionmaker[Session],
        model_manager: ModelManager,
        audio_store: AudioStore,
        settings: Settings,
        emit: EmitFn,
        reply: ReplyFn | None = None,
        on_start: StartHook | None = None,
        on_close: CloseHook | None = None,
        speak_close: SpeakCloseFn | None = None,
        on_talk_finished: TalkFinishedFn | None = None,
        clock: Clock | None = None,
    ) -> None:
        self._session_id = session_id
        self._session_factory = session_factory
        self._model_manager = model_manager
        self._audio_store = audio_store
        self._settings = settings
        self._emit = emit
        self._reply = reply
        self._on_start = on_start
        self._on_close = on_close
        self._speak_close = speak_close
        self._on_talk_finished = on_talk_finished
        self._clock = clock or SystemClock()
        self._timed_talk = False
        self._timed_buffer: TimedTalkBuffer | None = None
        self._timer_task: asyncio.Task[None] | None = None
        self._talk_end_reason: TalkEndReason | None = None
        self._talk_session_finishing = False
        self._talk_close_emitted = False

        tp = settings.turn_policy
        vad_ms = load_models_roles().vad.min_segment_ms
        self._policy = TurnPolicy(
            default_handsfree=tp.default_handsfree,
            min_utterance_ms=tp.min_utterance_ms,
            max_utterance_ms=tp.max_utterance_ms,
            preroll_ms=tp.preroll_ms,
            vad_min_segment_ms=vad_ms,
        )

        self._state = "idle"
        self._accepting = False
        self._closed = False
        self._vad_handle: ModelHandle | None = None
        self._asr_handle: ModelHandle | None = None
        self._process_task: asyncio.Task[None] | None = None
        self._dropped_frames = 0

    @property
    def state(self) -> str:
        return self._state

    async def start(self) -> None:
        if self._accepting:
            return
        with self._session_factory() as db:
            row = db.get(SessionRow, self._session_id)
            if row is None:
                raise NotFound(f"session not found: {self._session_id}")
            if row.status != "active":
                raise Conflict(f"session {self._session_id} is not active")
            self._timed_talk = row.mode == "timed_talk"
            if self._timed_talk:
                talk = db.scalars(
                    select(TimedTalk).where(TimedTalk.session_id == self._session_id),
                ).first()
                if talk is None:
                    raise Conflict(f"timed_talk row missing for session {self._session_id}")
                self._timed_buffer = TimedTalkBuffer.create(
                    target_s=int(talk.target_s),
                    started_at=self._clock.now(),
                )

        self._vad_handle = await self._model_manager.acquire("vad")
        self._asr_handle = await self._model_manager.acquire("asr_a")
        vad = self._vad_handle.provider
        if hasattr(vad, "reset"):
            vad.reset()

        self._policy.reset_stream()
        self._accepting = True
        self._closed = False
        if self._on_start is not None:
            await self._on_start()
        self._state = "listening"
        await self._emit(StateEvent(v="listening"))
        if self._timed_talk and self._timed_buffer is not None:
            self._timer_task = asyncio.create_task(
                self._timed_talk_timer_loop(),
                name=f"timed-talk-{self._session_id}",
            )

    async def close(self) -> None:
        if self._closed:
            return
        self._accepting = False
        self._closed = True
        timer = self._timer_task
        if timer is not None and not timer.done():
            timer.cancel()
            with suppress(asyncio.CancelledError):
                await timer
        self._timer_task = None
        self._policy.discard_partial()
        task = self._process_task
        if task is not None and not task.done():
            try:
                await asyncio.wait_for(task, timeout=_CLOSE_TASK_WAIT_S)
            except TimeoutError:
                _LOG.warning(
                    "voice loop close cancelling in-flight turn session=%s",
                    self._session_id,
                )
                task.cancel()
                with suppress(asyncio.CancelledError):
                    await task
        self._process_task = None
        try:
            if self._on_close is not None:
                await self._on_close()
        finally:
            try:
                if self._vad_handle is not None:
                    await self._model_manager.release(self._vad_handle)
            finally:
                self._vad_handle = None
            try:
                if self._asr_handle is not None:
                    await self._model_manager.release(self._asr_handle)
            finally:
                self._asr_handle = None
        self._state = "idle"
        await self._emit(StateEvent(v="idle"))

    async def on_mode(self, handsfree: bool) -> None:
        if not self._accepting or self._state != "listening":
            return
        self._policy.set_handsfree(handsfree)

    async def on_ptt(self, on: bool) -> None:
        if not self._accepting or self._state != "listening":
            return
        if self._timed_talk:
            if self._timed_buffer is not None:
                self._timed_buffer.on_ptt(on)
            return
        result = self._policy.on_ptt(on)
        if result.utterance is not None:
            await self._enqueue_turn(result.utterance)

    async def on_end_turn(self) -> None:
        if not self._timed_talk or not self._accepting or self._talk_session_finishing:
            return
        if self._timed_buffer is None:
            return
        completed = self._timed_buffer.end_turn()
        if completed is not None:
            await self._complete_timed_talk(completed)

    async def on_audio(self, frame: bytes) -> None:
        if self._closed:
            return
        if self._state != "listening":
            if len(frame) > 0 and len(frame) % 2 == 0:
                self._dropped_frames += 1
                _LOG.debug(
                    "dropped audio frame session=%s state=%s count=%s",
                    self._session_id,
                    self._state,
                    self._dropped_frames,
                )
            return
        if not self._accepting:
            return

        if self._timed_talk:
            if self._timed_buffer is None:
                return
            result = self._timed_buffer.on_frame(frame)
            if result.bad_frame:
                await self._emit(ErrorEvent(code="BAD_FRAME", message="invalid audio frame"))
            return

        vad_event = None
        if self._policy.handsfree and self._vad_handle is not None:
            vad_event = self._vad_handle.provider.feed(frame)

        result = self._policy.on_frame(frame, vad_event=vad_event)
        if result.bad_frame:
            await self._emit(ErrorEvent(code="BAD_FRAME", message="invalid audio frame"))
            return
        if result.utterance is not None:
            await self._enqueue_turn(result.utterance)

    async def on_text(self, text: str) -> None:
        if not self._accepting or self._state != "listening":
            return
        if self._timed_talk:
            await self._emit(ErrorEvent(code="BAD_TEXT", message="invalid text input"))
            return
        cleaned = text.strip()
        if not (_MIN_TYPED_LEN <= len(cleaned) <= _MAX_TYPED_LEN):
            await self._emit(ErrorEvent(code="BAD_TEXT", message="invalid text input"))
            return
        await self._enqueue_text(cleaned)

    async def _enqueue_turn(self, utterance: CompletedUtterance) -> None:
        if self._process_task is not None and not self._process_task.done():
            _LOG.warning(
                "defensive: dropping utterance while turn in flight session=%s",
                self._session_id,
            )
            return
        self._state = "transcribing"
        self._accepting = False
        self._process_task = asyncio.create_task(
            self._process_audio_turn(utterance),
            name=f"voice-turn-{self._session_id}",
        )

    async def _enqueue_text(self, text: str) -> None:
        if self._process_task is not None and not self._process_task.done():
            _LOG.warning(
                "defensive: dropping typed turn while turn in flight session=%s",
                self._session_id,
            )
            return
        self._state = "transcribing"
        self._accepting = False
        self._process_task = asyncio.create_task(
            self._process_text_turn(text),
            name=f"voice-text-{self._session_id}",
        )

    async def _record_asr_failure(
        self,
        turn_id: int,
        *,
        audio_ms: int,
        asr_ms: int,
        error_code: str,
        message: str,
    ) -> None:
        await update_turn_after_asr(
            self._session_factory,
            turn_id,
            None,
            audio_ms=audio_ms,
            asr_ms=asr_ms,
            error_code=error_code,
        )
        await self._emit(ErrorEvent(code="ASR_FAILED", message=message))

    async def _run_asr(
        self,
        *,
        pcm: bytes,
        audio_ms: int,
        turn_id: int,
    ) -> tuple[Transcript | None, int, bool]:
        if self._asr_handle is None:
            return None, 0, True

        timeout = asr_timeout_seconds(audio_ms)
        t0 = time.monotonic()

        async def _call() -> Transcript:
            return await asyncio.wait_for(
                transcribe(self._asr_handle, pcm, 16_000),
                timeout=timeout,
            )

        _retryable = (ProviderTimeout, TimeoutError)

        try:
            transcript = await _call()
        except _retryable:
            try:
                transcript = await _call()
            except ProviderUnavailable as exc:
                asr_ms = int((time.monotonic() - t0) * 1000)
                await self._record_asr_failure(
                    turn_id,
                    audio_ms=audio_ms,
                    asr_ms=asr_ms,
                    error_code=exc.code,
                    message=exc.message,
                )
                return None, asr_ms, True
            except _retryable:
                asr_ms = int((time.monotonic() - t0) * 1000)
                await self._record_asr_failure(
                    turn_id,
                    audio_ms=audio_ms,
                    asr_ms=asr_ms,
                    error_code="PROVIDER_TIMEOUT",
                    message="ASR timed out",
                )
                return None, asr_ms, True
        except ProviderUnavailable as exc:
            asr_ms = int((time.monotonic() - t0) * 1000)
            await self._record_asr_failure(
                turn_id,
                audio_ms=audio_ms,
                asr_ms=asr_ms,
                error_code=exc.code,
                message=exc.message,
            )
            return None, asr_ms, True

        asr_ms = int((time.monotonic() - t0) * 1000)
        return transcript, asr_ms, False

    async def _learner_turn_blocked_by_cap(self) -> bool:
        if self._settings.profile != "hosted":
            return False
        cap = self._settings.session_cap_s
        if cap <= 0:
            return False
        over = await asyncio.to_thread(
            session_over_cap_sync,
            self._session_factory,
            self._session_id,
            self._clock.now(),
            cap,
        )
        if not over:
            return False
        await self._emit(
            ErrorEvent(
                code="SESSION_CAP_EXCEEDED",
                message="session time limit reached",
            )
        )
        return True

    async def _process_audio_turn(self, utterance: CompletedUtterance) -> None:
        end_mono = time.monotonic()
        idx = -1
        try:
            if await self._learner_turn_blocked_by_cap():
                return
            await self._emit(StateEvent(v="transcribing"))
            audio_ms = utterance.ended_ms - utterance.started_ms
            turn_id, idx, _path = await asyncio.wait_for(
                persist_learner_turn_audio(
                    self._session_factory,
                    self._audio_store,
                    self._session_id,
                    pcm16=utterance.pcm,
                    started_ms=utterance.started_ms,
                    ended_ms=utterance.ended_ms,
                ),
                timeout=_PERSIST_TIMEOUT_S,
            )

            transcript, asr_ms, asr_failed = await self._run_asr(
                pcm=utterance.pcm,
                audio_ms=audio_ms,
                turn_id=turn_id,
            )
            if asr_failed:
                return

            if transcript is None or not (transcript.text or "").strip():
                await update_turn_after_asr(
                    self._session_factory,
                    turn_id,
                    transcript,
                    audio_ms=audio_ms,
                    asr_ms=asr_ms,
                    error_code="empty_text",
                )
                return

            live_text = await update_turn_after_asr(
                self._session_factory,
                turn_id,
                transcript,
                audio_ms=audio_ms,
                asr_ms=asr_ms,
            )
            caption = live_text if live_text is not None else transcript.text
            await self._emit(AsrEvent(text=caption, final=True, turn=idx))
            await self._handle_reply(
                turn_id=turn_id,
                idx=idx,
                text=caption,
                end_mono=end_mono,
                asr_ms=asr_ms,
            )
        except Exception as exc:
            _LOG.warning(
                "turn failed session=%s turn_idx=%s error=%s",
                self._session_id,
                idx,
                type(exc).__name__,
            )
            await self._emit(
                ErrorEvent(code="TURN_FAILED", message="turn processing failed")
            )
        finally:
            await self._return_to_listening()

    async def _process_text_turn(self, text: str) -> None:
        end_mono = time.monotonic()
        idx = -1
        try:
            if await self._learner_turn_blocked_by_cap():
                return
            await self._emit(StateEvent(v="transcribing"))
            turn_id, idx = await asyncio.wait_for(
                persist_typed_turn(
                    self._session_factory,
                    self._session_id,
                    text=text,
                ),
                timeout=_PERSIST_TIMEOUT_S,
            )
            await self._emit(AsrEvent(text=text, final=True, turn=idx))
            await self._handle_reply(
                turn_id=turn_id,
                idx=idx,
                text=text,
                end_mono=end_mono,
                asr_ms=None,
            )
        except Exception as exc:
            _LOG.warning(
                "turn failed session=%s turn_idx=%s error=%s",
                self._session_id,
                idx,
                type(exc).__name__,
            )
            await self._emit(
                ErrorEvent(code="TURN_FAILED", message="turn processing failed")
            )
        finally:
            await self._return_to_listening()

    async def _handle_reply(
        self,
        *,
        turn_id: int,
        idx: int,
        text: str,
        end_mono: float,
        asr_ms: int | None,
    ) -> None:
        await self._emit(StateEvent(v="thinking"))
        self._state = "thinking"
        if self._reply is None:
            return
        try:
            await self._reply(
                LearnerTurn(
                    session_id=self._session_id,
                    turn_id=turn_id,
                    idx=idx,
                    text=text,
                    utterance_end_monotonic=end_mono,
                    asr_ms=asr_ms,
                )
            )
        except Exception as exc:
            _LOG.warning(
                "reply failed session=%s turn_idx=%s error=%s",
                self._session_id,
                idx,
                type(exc).__name__,
            )
            await self._emit(
                ErrorEvent(code="REPLY_FAILED", message="conversation reply failed")
            )

    async def _timed_talk_timer_loop(self) -> None:
        try:
            while not self._closed and self._timed_buffer is not None:
                completed = self._timed_buffer.try_timer(self._clock.now())
                if completed is not None:
                    await self._complete_timed_talk(completed)
                    return
                await asyncio.sleep(0.05)
        except asyncio.CancelledError:
            raise

    async def _complete_timed_talk(self, completed: object) -> None:
        from backend.voice.timed_talk import TimedTalkCompleteResult

        if not isinstance(completed, TimedTalkCompleteResult):
            return
        if self._talk_session_finishing:
            return
        self._talk_session_finishing = True
        self._talk_end_reason = completed.reason
        timer = self._timer_task
        current = asyncio.current_task()
        if timer is not None and not timer.done() and timer is not current:
            timer.cancel()
            with suppress(asyncio.CancelledError):
                await timer
        self._timer_task = None
        if completed.utterance is not None:
            await self._enqueue_turn(completed.utterance)
        else:
            await self._finish_timed_talk_after_turn()

    async def _finish_timed_talk_after_turn(self) -> None:
        if self._talk_close_emitted:
            return
        self._talk_close_emitted = True
        reason = self._talk_end_reason or "user"
        await self._emit(TalkEndEvent(reason=reason))
        if self._speak_close is not None:
            try:
                await self._speak_close()
            except Exception as exc:
                _LOG.warning(
                    "speak_close failed session=%s type=%s",
                    self._session_id,
                    type(exc).__name__,
                )
        if self._on_talk_finished is not None:
            await self._on_talk_finished(reason)
        self._accepting = False

    async def _return_to_listening(self) -> None:
        if self._closed:
            return
        if self._timed_talk and self._talk_session_finishing:
            await self._finish_timed_talk_after_turn()
            return
        if self._vad_handle is not None:
            vad = self._vad_handle.provider
            if hasattr(vad, "reset"):
                vad.reset()
        self._state = "listening"
        self._accepting = True
        await self._emit(StateEvent(v="listening"))
