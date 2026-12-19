from __future__ import annotations

import asyncio
import logging
import time
from collections.abc import Awaitable, Callable
from contextlib import suppress
from typing import Any

from sqlalchemy.orm import sessionmaker

from backend.conversation.brief import Brief, build_brief, load_coach_prompt
from backend.conversation.history import (
    ConversationHistory,
    RepeatFilterState,
    count_learner_turns,
    initial_turns_since_nudge,
    learner_user_content,
    maybe_nudge_for_turn,
    rebuild_from_rows,
)
from backend.conversation.live_gec import assess_live_turn
from backend.conversation.persist import (
    insert_coach_turn,
    load_session_context,
    next_turn_idx,
    save_session_meta,
    update_coach_turn,
)
from backend.conversation.plan import plan_stub
from backend.conversation.scenarios import lookup_scenario
from backend.conversation.topics import lookup_topic
from backend.core.clock import Clock, SystemClock
from backend.core.config import Settings
from backend.core.errors import ProviderTimeout, ProviderUnavailable
from backend.models_mgr.manager import ModelHandle, ModelManager
from backend.planner.planner import attach_lexicon_stretch_to_plan
from backend.providers.base import LLMOptions, Msg, ProviderCapabilities, Usage
from backend.providers.llm_select import effective_llm_provider_name
from backend.providers.models_config import load_models_roles, load_models_yaml
from backend.providers.provider_registry import default_provider_registry
from backend.storage.models import Session as SessionRow
from backend.usage.meter import maybe_record_conversation_llm_usage
from backend.voice.chunker import SentenceChunker, sanitise_for_tts
from backend.voice.events import (
    AudioEvent,
    CoachDoneEvent,
    CoachEvent,
    CorrectionEvent,
    ErrorEvent,
    MetricsEvent,
    StateEvent,
    VoiceEvent,
)
from backend.voice.loop import LearnerTurn

_LOG = logging.getLogger(__name__)
_MAX_AUDIO_BYTES = 48_000
_PERSIST_TIMEOUT_S = 5.0


async def _aclose_async_iter(stream: object) -> None:
    aclose = getattr(stream, "aclose", None)
    if aclose is None:
        return
    with suppress(Exception):
        await aclose()


EmitFn = Callable[[VoiceEvent], Awaitable[None]]
EmitAudioFn = Callable[[AudioEvent, bytes], Awaitable[None]]


class ConversationEngine:
    def __init__(
        self,
        session_id: int,
        *,
        session_factory: sessionmaker,
        model_manager: ModelManager,
        settings: Settings,
        emit: EmitFn,
        emit_audio: EmitAudioFn,
        clock: Clock | None = None,
    ) -> None:
        self._session_id = session_id
        self._session_factory = session_factory
        self._model_manager = model_manager
        self._settings = settings
        self._emit = emit
        self._emit_audio = emit_audio
        self._clock = clock or SystemClock()
        self._conv = settings.conversation
        self._prompt = load_coach_prompt()
        self._brief: Brief | None = None
        self._history: ConversationHistory | None = None
        self._llm_handle: ModelHandle | None = None
        self._tts_handle: ModelHandle | None = None
        self._prewarm_task: asyncio.Task[None] | None = None
        self._tts_task: asyncio.Task[None] | None = None
        self._closed = False
        self._plan_json: dict[str, Any] | None = None
        self._turns_since_nudge = 0
        self._learner_turn_count = 0
        self._guided_clean_turns = 0
        self._session_mode = "conversation"
        conv_role = load_models_yaml().provider_role("conversation_llm")
        self._llm_extra = dict(conv_role.options)
        self._llm_extra["keep_alive"] = self._conv.keep_alive
        provider_name = effective_llm_provider_name(conv_role)
        self._llm_caps: ProviderCapabilities = default_provider_registry().get_capabilities(
            provider_name
        )
        self._llm_voice = load_models_roles().tts_default_voice

    def _turn_options(self) -> LLMOptions:
        return LLMOptions(
            temperature=self._conv.temperature,
            max_tokens=self._conv.num_predict,
            extra=dict(self._llm_extra),
        )

    async def start(self) -> None:
        if self._closed:
            return
        ctx = await load_session_context(self._session_factory, self._session_id)
        stored_plan = ctx.plan_json
        if stored_plan and stored_plan.get("steer"):
            plan = dict(stored_plan)
        elif stored_plan and stored_plan.get("scenario_level") is not None:
            plan = plan_stub(ctx.scenario, ctx.profile.interests)
            plan["scenario_level"] = stored_plan["scenario_level"]
        else:
            plan = dict(stored_plan) if stored_plan else plan_stub(
                ctx.scenario, ctx.profile.interests
            )
        with self._session_factory() as db:
            sess_row = db.get(SessionRow, self._session_id)
            if sess_row is not None and sess_row.mode:
                self._session_mode = str(sess_row.mode)
            if (
                sess_row is not None
                and sess_row.mode in ("conversation", "guided_talk")
                and sess_row.user_id is not None
            ):
                plan = attach_lexicon_stretch_to_plan(
                    plan,
                    session_factory=self._session_factory,
                    user_id=int(sess_row.user_id),
                    now=self._clock.now(),
                )
        if ctx.brief_json and ctx.brief_json.get("text"):
            stored_text = str(ctx.brief_json["text"])
            default_est = len(stored_text) // 4
            self._brief = Brief(
                version=str(ctx.brief_json.get("version", self._prompt.version)),
                text=stored_text,
                est_tokens=int(ctx.brief_json.get("est_tokens", default_est)),
            )
        else:
            scenario_pack = lookup_scenario(ctx.scenario_id) if ctx.scenario_id else None
            if ctx.scenario_id:
                topic = None
            else:
                topic = lookup_topic(ctx.topic_id) if ctx.topic_id else None
            scenario_level = None
            if scenario_pack is not None:
                raw_level = (stored_plan or plan).get("scenario_level")
                if raw_level in ("easier", "default", "harder"):
                    scenario_level = raw_level
                else:
                    scenario_level = "default"
            self._brief = build_brief(
                ctx.profile,
                ctx.facts,
                plan,
                self._prompt,
                topic=topic,
                scenario=scenario_pack,
                scenario_level=scenario_level,
                brief_token_cap=self._conv.brief_token_cap,
            )
            await save_session_meta(
                self._session_factory,
                self._session_id,
                brief_json={
                    "version": self._brief.version,
                    "text": self._brief.text,
                    "est_tokens": self._brief.est_tokens,
                },
                plan_json=plan,
                model_info_json={
                    "llm": load_models_roles().conversation_llm,
                    "tts_voice": self._llm_voice,
                    "prompt_version": self._prompt.version,
                },
            )

        self._plan_json = dict(plan)
        if "nudges" not in self._plan_json:
            self._plan_json["nudges"] = []
        self._history = rebuild_from_rows(ctx.turns, plan_json=self._plan_json)
        assert self._brief is not None
        self._history.system_text = self._brief.text
        self._history.plan_json = self._plan_json
        self._learner_turn_count = count_learner_turns(ctx.turns)
        self._turns_since_nudge = initial_turns_since_nudge(self._plan_json, ctx.turns)

        self._llm_handle = await self._model_manager.acquire("conversation_llm")
        self._tts_handle = await self._model_manager.acquire("tts_coach")
        self._start_prewarm()

        if not ctx.turns:
            await self._play_greeting(ctx.profile.display_name)

    async def speak_close(self) -> None:
        """Timed-talk close: TTS only, no conversation LLM."""
        if self._closed:
            return
        text = "Thanks. I'll review that talk."
        if self._tts_handle is None:
            self._tts_handle = await self._model_manager.acquire("tts_coach")
        coach_idx = await next_turn_idx(self._session_factory, self._session_id)
        turn_id = await insert_coach_turn(
            self._session_factory,
            self._session_id,
            idx=coach_idx,
            text_display=None,
        )
        t0 = time.monotonic()
        await self._emit(CoachEvent(delta=text, turn=coach_idx))
        tts_first_ms: int | None = None
        total_ms: int | None = None
        try:
            tts_first_ms, total_ms = await self._speak_text(text, turn_idx=coach_idx, t0=t0)
        except (ProviderUnavailable, ProviderTimeout):
            await self._emit(
                ErrorEvent(code="TTS_FAILED", message="text to speech failed"),
            )
            total_ms = int((time.monotonic() - t0) * 1000)
        except Exception as exc:
            _LOG.warning(
                "speak_close tts error session=%s type=%s",
                self._session_id,
                type(exc).__name__,
            )
            await self._emit(
                ErrorEvent(code="TTS_FAILED", message="text to speech failed"),
            )
            total_ms = int((time.monotonic() - t0) * 1000)
        await self._emit(CoachDoneEvent(turn=coach_idx))
        await update_coach_turn(
            self._session_factory,
            turn_id,
            text_display=text,
            latency={
                "llm_first_ms": None,
                "tts_first_ms": tts_first_ms,
                "total_ms": total_ms,
                "close": True,
            },
        )
        await self._emit(
            MetricsEvent(
                turn=coach_idx,
                asr_ms=None,
                llm_first_ms=None,
                tts_first_ms=tts_first_ms,
                total_ms=total_ms or 0,
            )
        )
        if self._tts_handle is not None:
            try:
                await self._model_manager.release(self._tts_handle)
            finally:
                self._tts_handle = None

    async def close(self) -> None:
        if self._closed:
            return
        self._closed = True
        if self._prewarm_task is not None and not self._prewarm_task.done():
            self._prewarm_task.cancel()
            with suppress(asyncio.CancelledError):
                await self._prewarm_task
        self._prewarm_task = None
        if self._tts_task is not None and not self._tts_task.done():
            self._tts_task.cancel()
            with suppress(asyncio.CancelledError):
                await self._tts_task
        self._tts_task = None
        try:
            if self._llm_handle is not None:
                await self._model_manager.release(self._llm_handle)
        finally:
            self._llm_handle = None
        try:
            if self._tts_handle is not None:
                await self._model_manager.release(self._tts_handle)
        finally:
            self._tts_handle = None

    async def reply(self, turn: LearnerTurn) -> None:
        if self._closed or self._brief is None or self._history is None:
            return
        t0 = turn.utterance_end_monotonic
        try:
            await asyncio.wait_for(
                self._reply_inner(turn, t0),
                timeout=self._conv.reply_timeout_s,
            )
        except asyncio.CancelledError:
            raise
        except TimeoutError:
            _LOG.warning("conversation reply timeout session=%s", self._session_id)
            await self._emit(
                ErrorEvent(code="LLM_FAILED", message="conversation reply timed out")
            )
        except Exception as exc:
            _LOG.warning(
                "conversation reply error session=%s type=%s",
                self._session_id,
                type(exc).__name__,
            )

    async def _maybe_guided_correction(self, turn: LearnerTurn, t0: float) -> None:
        if self._session_mode != "guided_talk":
            return
        assert self._llm_handle is not None
        gt = self._conv.guided_talk
        assessment = await assess_live_turn(
            self._llm_handle.provider,
            turn.text,
            capabilities=self._llm_caps,
            llm_extra=self._llm_extra,
            timeout_s=gt.corrector_timeout_s,
            max_scan_sentences=gt.max_scan_sentences,
        )
        if assessment.status == "correction":
            result = assessment.correction
            assert result is not None
            await self._emit(
                CorrectionEvent(
                    turn=turn.idx,
                    original=result.original,
                    corrected=result.corrected,
                    note=result.note,
                    explanation=result.explanation,
                )
            )
            try:
                await self._speak_text(gt.lead_in, turn_idx=turn.idx, t0=t0)
                await self._speak_text(
                    result.corrected,
                    turn_idx=turn.idx,
                    t0=t0,
                    speed=gt.correction_tts_speed,
                )
                if gt.pause_ms > 0:
                    await asyncio.sleep(gt.pause_ms / 1000.0)
            except (ProviderUnavailable, ProviderTimeout):
                await self._emit(
                    ErrorEvent(code="TTS_FAILED", message="text to speech failed")
                )
            return
        if assessment.status == "clean":
            self._guided_clean_turns += 1
            if (
                gt.praise_every > 0
                and self._guided_clean_turns % gt.praise_every == 0
                and gt.praises
            ):
                praise_idx = (self._guided_clean_turns // gt.praise_every - 1) % len(
                    gt.praises
                )
                try:
                    await self._speak_text(
                        gt.praises[praise_idx],
                        turn_idx=turn.idx,
                        t0=t0,
                    )
                except (ProviderUnavailable, ProviderTimeout):
                    await self._emit(
                        ErrorEvent(code="TTS_FAILED", message="text to speech failed")
                    )

    async def _reply_inner(self, turn: LearnerTurn, t0: float) -> None:
        assert self._history is not None
        assert self._llm_handle is not None
        assert self._tts_handle is not None

        await self._await_prewarm()
        await self._maybe_guided_correction(turn, t0)
        prefix_reset = self._history.truncate_if_needed(
            history_token_budget=self._conv.history_token_budget,
            truncate_block_turns=self._conv.truncate_block_turns,
        )

        coach_idx = await asyncio.wait_for(
            next_turn_idx(self._session_factory, self._session_id),
            timeout=_PERSIST_TIMEOUT_S,
        )
        turn_id = await insert_coach_turn(
            self._session_factory,
            self._session_id,
            idx=coach_idx,
            text_display=None,
        )

        self._learner_turn_count += 1
        self._turns_since_nudge += 1
        learner_words = len(turn.text.split())
        nudge_target = maybe_nudge_for_turn(
            self._plan_json,
            learner_turn_number=self._learner_turn_count,
            learner_words=learner_words,
            turns_since_nudge=self._turns_since_nudge,
            cfg=self._conv.nudge,
        )
        if nudge_target is not None:
            self._turns_since_nudge = 0
            assert self._plan_json is not None
            nudges = self._plan_json.setdefault("nudges", [])
            if isinstance(nudges, list):
                entry: dict[str, Any] = {"coach_idx": coach_idx}
                if nudge_target.get("lexicon_item_id") is not None:
                    entry["lexicon_item_id"] = int(nudge_target["lexicon_item_id"])
                    entry["lemma"] = str(nudge_target["lemma"])
                else:
                    due = bool(nudge_target.get("due", False))
                    entry["concept_id"] = str(nudge_target["concept_id"])
                    entry["due"] = due
                nudges.append(entry)
                await save_session_meta(
                    self._session_factory,
                    self._session_id,
                    plan_json=self._plan_json,
                )
                if self._history is not None:
                    self._history.plan_json = self._plan_json

        user_content = learner_user_content(
            turn.text,
            following_coach_idx=coach_idx,
            plan_json=self._plan_json,
        )
        messages = self._history.to_messages()
        messages.append(Msg(role="user", content=user_content))

        repeat_state = RepeatFilterState.from_history(self._history)
        rep_cfg = self._conv.repeat_filter
        rep_dropped = 0
        kept_chunks: list[str] = []

        chunker = SentenceChunker(
            min_chunk_words=self._conv.min_chunk_words,
            max_chunk_chars=self._conv.max_chunk_chars,
        )
        audio_queue: asyncio.Queue[tuple[str, str] | None] = asyncio.Queue()
        llm_first_ms: int | None = None
        audio_metrics: dict[str, Any] = {
            "tts_first_ms": None,
            "total_ms": None,
            "tts_failed": False,
        }
        got_delta = False
        llm_failed = False

        self._tts_task = asyncio.create_task(
            self._tts_consumer(audio_queue, turn_idx=coach_idx, t0=t0, audio_metrics=audio_metrics)
        )

        llm = self._llm_handle.provider

        async def _enqueue_chunk(raw_chunk: str) -> None:
            nonlocal rep_dropped
            filtered, dropped = repeat_state.filter_chunk(
                raw_chunk,
                rep_cfg,
                reply_has_kept=bool(kept_chunks),
            )
            rep_dropped += dropped
            cleaned = sanitise_for_tts(filtered)
            if cleaned:
                kept_chunks.append(filtered)
                await audio_queue.put((cleaned, filtered))

        async def _process_delta(delta: str, accumulated: list[str]) -> None:
            accumulated.append(delta)
            for chunk in chunker.feed(delta):
                await _enqueue_chunk(chunk)

        async def _await_first_nonempty_delta(
            aiter: object,
            *,
            timeout_s: float,
        ) -> str:
            deadline = time.monotonic() + timeout_s
            while True:
                remaining = deadline - time.monotonic()
                if remaining <= 0:
                    raise TimeoutError
                try:
                    delta = await asyncio.wait_for(
                        aiter.__anext__(),  # type: ignore[union-attr]
                        timeout=remaining,
                    )
                except StopAsyncIteration as exc:
                    raise ProviderUnavailable("empty language model stream") from exc
                if delta:
                    return str(delta)

        async def _consume_llm_stream(stream: object) -> tuple[str, Usage | None]:
            nonlocal got_delta, llm_first_ms
            accumulated: list[str] = []
            reply_deadline = time.monotonic() + self._conv.reply_timeout_s
            aiter = stream.__aiter__()  # type: ignore[union-attr]
            try:
                first = await _await_first_nonempty_delta(
                    aiter,
                    timeout_s=self._conv.first_token_timeout_s,
                )
            except (TimeoutError, ProviderUnavailable):
                await _aclose_async_iter(stream)
                raise
            if not got_delta:
                llm_first_ms = int((time.monotonic() - t0) * 1000)
                got_delta = True
            await _process_delta(first, accumulated)
            while True:
                remaining = reply_deadline - time.monotonic()
                if remaining <= 0:
                    break
                try:
                    delta = await asyncio.wait_for(
                        aiter.__anext__(),  # type: ignore[union-attr]
                        timeout=remaining,
                    )
                except StopAsyncIteration:
                    break
                except TimeoutError:
                    break
                if not delta:
                    continue
                await _process_delta(str(delta), accumulated)
            for chunk in chunker.flush():
                await _enqueue_chunk(chunk)
            await _aclose_async_iter(stream)
            usage = getattr(llm, "last_usage", None)
            return "".join(accumulated), usage

        text = ""
        usage: Usage | None = None
        stream: object | None = None
        for attempt in range(2):
            try:
                opts = self._turn_options()
                stream = await llm.chat(messages, stream=True, options=opts)
                text, usage = await _consume_llm_stream(stream)
                break
            except asyncio.CancelledError:
                partial = " ".join(kept_chunks).strip()
                await asyncio.shield(
                    update_coach_turn(
                        self._session_factory,
                        turn_id,
                        text_display=partial or None,
                        latency={"error": "cancelled"},
                    )
                )
                await audio_queue.put(None)
                if self._tts_task is not None:
                    self._tts_task.cancel()
                    with suppress(asyncio.CancelledError):
                        await self._tts_task
                raise
            except (ProviderTimeout, ProviderUnavailable, TimeoutError):
                if stream is not None:
                    await _aclose_async_iter(stream)
                stream = None
                if not got_delta and attempt == 0:
                    continue
                llm_failed = True
                await self._emit(
                    ErrorEvent(code="LLM_FAILED", message="language model failed")
                )
                if not got_delta:
                    await update_coach_turn(
                        self._session_factory,
                        turn_id,
                        text_display=None,
                        latency={"error": "LLM_FAILED"},
                    )
                    await audio_queue.put(None)
                    if self._tts_task is not None:
                        await asyncio.wait_for(self._tts_task, timeout=5.0)
                    return
                break

        await audio_queue.put(None)
        if self._tts_task is not None:
            await asyncio.wait_for(self._tts_task, timeout=self._conv.reply_timeout_s)

        full_text = " ".join(kept_chunks).strip() if kept_chunks else text.strip()
        tts_first_ms = audio_metrics["tts_first_ms"]
        total_ms = audio_metrics["total_ms"]
        if total_ms is None:
            total_ms = int((time.monotonic() - t0) * 1000)

        latency: dict[str, Any] = {
            "asr_ms": turn.asr_ms,
            "llm_first_ms": llm_first_ms,
            "tts_first_ms": tts_first_ms,
            "total_ms": total_ms,
            "prefix_reset": prefix_reset,
        }
        if rep_dropped:
            latency["rep_dropped"] = rep_dropped
        if isinstance(usage, Usage):
            latency["prompt_eval_count"] = usage.input_tokens
            latency["eval_count"] = usage.output_tokens
            await asyncio.to_thread(
                maybe_record_conversation_llm_usage,
                session_factory=self._session_factory,
                settings=self._settings,
                session_id=self._session_id,
                usage=usage,
                clock=self._clock,
            )
        if llm_failed:
            latency["error"] = "LLM_FAILED"

        await update_coach_turn(
            self._session_factory,
            turn_id,
            text_display=full_text or None,
            latency=latency,
        )
        await self._emit(CoachDoneEvent(turn=coach_idx))
        await self._emit(
            MetricsEvent(
                turn=coach_idx,
                asr_ms=turn.asr_ms,
                llm_first_ms=llm_first_ms,
                tts_first_ms=tts_first_ms,
                total_ms=total_ms,
            )
        )
        _LOG.info(
            "turn metrics session=%s idx=%s asr_ms=%s llm_first_ms=%s tts_first_ms=%s total_ms=%s",
            self._session_id,
            coach_idx,
            turn.asr_ms,
            llm_first_ms,
            tts_first_ms,
            total_ms,
        )
        if full_text and not llm_failed:
            self._history.append_pair(turn.text, full_text, coach_idx=coach_idx)

        if self._history.would_reset_on_next(
            history_token_budget=self._conv.history_token_budget,
            truncate_block_turns=self._conv.truncate_block_turns,
        ):
            probe = ConversationHistory(
                system_text=self._history.system_text,
                leading_assistant=self._history.leading_assistant,
                pairs=list(self._history.pairs),
            )
            probe.truncate_if_needed(
                history_token_budget=self._conv.history_token_budget,
                truncate_block_turns=self._conv.truncate_block_turns,
            )
            self._start_prewarm(probe_history=probe)

    async def _tts_consumer(
        self,
        queue: asyncio.Queue[tuple[str, str] | None],
        *,
        turn_idx: int,
        t0: float,
        audio_metrics: dict[str, Any],
    ) -> None:
        assert self._tts_handle is not None
        tts = self._tts_handle.provider
        sr = int(getattr(tts, "sample_rate", 24_000))
        spoken = False
        while True:
            item = await queue.get()
            if item is None:
                break
            if audio_metrics.get("tts_failed"):
                continue
            tts_text, caption = item
            try:
                await self._emit(CoachEvent(delta=caption, turn=turn_idx))
                async for pcm in tts.synthesize(
                    tts_text,
                    voice=self._llm_voice,
                    speed=self._conv.tts_speed,
                ):
                    if not spoken:
                        spoken = True
                        audio_metrics["tts_first_ms"] = int((time.monotonic() - t0) * 1000)
                        await self._emit(StateEvent(v="speaking"))
                    offset = 0
                    while offset < len(pcm):
                        piece = pcm[offset : offset + _MAX_AUDIO_BYTES]
                        offset += len(piece)
                        await self._emit_audio(AudioEvent(turn=turn_idx, sr=sr), piece)
                        audio_metrics["total_ms"] = int((time.monotonic() - t0) * 1000)
            except (ProviderUnavailable, ProviderTimeout):
                if not audio_metrics.get("tts_failed"):
                    audio_metrics["tts_failed"] = True
                    await self._emit(
                        ErrorEvent(code="TTS_FAILED", message="text to speech failed")
                    )
            except Exception as exc:
                _LOG.warning(
                    "conversation tts error session=%s idx=%s type=%s",
                    self._session_id,
                    turn_idx,
                    type(exc).__name__,
                )
                if not audio_metrics.get("tts_failed"):
                    audio_metrics["tts_failed"] = True
                    await self._emit(
                        ErrorEvent(code="TTS_FAILED", message="text to speech failed")
                    )

    async def _play_greeting(self, display_name: str | None) -> None:
        if display_name:
            text = self._prompt.greeting.format(name=display_name)
        else:
            text = self._prompt.greeting_no_name
        coach_idx = 0
        turn_id = await insert_coach_turn(
            self._session_factory,
            self._session_id,
            idx=coach_idx,
            text_display=None,
        )
        t0 = time.monotonic()
        await self._emit(CoachEvent(delta=text, turn=coach_idx))
        tts_first_ms: int | None = None
        total_ms: int | None = None
        try:
            tts_first_ms, total_ms = await self._speak_text(text, turn_idx=coach_idx, t0=t0)
        except (ProviderUnavailable, ProviderTimeout):
            await self._emit(
                ErrorEvent(code="TTS_FAILED", message="greeting text to speech failed")
            )
            total_ms = int((time.monotonic() - t0) * 1000)
        except Exception as exc:
            _LOG.warning(
                "greeting tts error session=%s type=%s",
                self._session_id,
                type(exc).__name__,
            )
            await self._emit(
                ErrorEvent(code="TTS_FAILED", message="greeting text to speech failed")
            )
            total_ms = int((time.monotonic() - t0) * 1000)
        await self._emit(CoachDoneEvent(turn=coach_idx))
        await update_coach_turn(
            self._session_factory,
            turn_id,
            text_display=text,
            latency={
                "llm_first_ms": None,
                "tts_first_ms": tts_first_ms,
                "total_ms": total_ms,
                "greeting": True,
            },
        )
        await self._emit(
            MetricsEvent(
                turn=coach_idx,
                asr_ms=None,
                llm_first_ms=None,
                tts_first_ms=tts_first_ms,
                total_ms=total_ms or 0,
            )
        )
        assert self._history is not None
        self._history.leading_assistant = text

    async def _speak_text(
        self,
        text: str,
        *,
        turn_idx: int,
        t0: float,
        speed: float | None = None,
    ) -> tuple[int | None, int]:
        assert self._tts_handle is not None
        tts = self._tts_handle.provider
        sr = int(getattr(tts, "sample_rate", 24_000))
        cleaned = sanitise_for_tts(text)
        if not cleaned:
            return None, int((time.monotonic() - t0) * 1000)
        tts_first_ms: int | None = None
        tts_speed = speed if speed is not None else self._conv.tts_speed
        async for pcm in tts.synthesize(
            cleaned,
            voice=self._llm_voice,
            speed=tts_speed,
        ):
            if tts_first_ms is None:
                tts_first_ms = int((time.monotonic() - t0) * 1000)
                await self._emit(StateEvent(v="speaking"))
            offset = 0
            while offset < len(pcm):
                piece = pcm[offset : offset + _MAX_AUDIO_BYTES]
                offset += len(piece)
                await self._emit_audio(AudioEvent(turn=turn_idx, sr=sr), piece)
        total_ms = int((time.monotonic() - t0) * 1000)
        return tts_first_ms, total_ms

    def _start_prewarm(self, probe_history: ConversationHistory | None = None) -> None:
        if self._closed or self._llm_handle is None or self._history is None:
            return
        if not self._llm_caps.prewarm:
            return
        hist = probe_history or self._history
        messages = hist.to_messages()
        opts = self._turn_options()
        pre_opts = LLMOptions(
            temperature=opts.temperature,
            max_tokens=1,
            extra=dict(opts.extra or {}),
        )
        llm = self._llm_handle.provider

        async def _run() -> None:
            try:
                await llm.prewarm(messages, options=pre_opts)
            except Exception as exc:
                _LOG.info(
                    "conversation prewarm failed session=%s type=%s",
                    self._session_id,
                    type(exc).__name__,
                )

        if self._prewarm_task is not None and not self._prewarm_task.done():
            return
        self._prewarm_task = asyncio.create_task(_run())

    async def _await_prewarm(self) -> None:
        task = self._prewarm_task
        if task is None or task.done():
            return
        try:
            await asyncio.wait_for(task, timeout=self._conv.first_token_timeout_s)
        except (TimeoutError, Exception) as exc:
            _LOG.info(
                "conversation prewarm wait ignored session=%s type=%s",
                self._session_id,
                type(exc).__name__,
            )
