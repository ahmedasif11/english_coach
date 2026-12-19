from __future__ import annotations

import asyncio
import logging
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session, sessionmaker

from backend.analysis.audio_pcm import load_pcm16_mono
from backend.analysis.fluency import run_fluency_stage
from backend.analysis.grammar import (
    build_corrector_prompt,
    corrector_json_schema,
    parse_corrector_response,
    run_grammar_stage4,
    run_grammar_stage5,
    run_grammar_stage6,
)
from backend.analysis.persist import run_persist_stage
from backend.analysis.pipeline import stage1_turn_row, stage3_aggregate_result, stage3_process_turn
from backend.analysis.review import ReviewCategoriesBundle, ReviewPromptBundle, run_review_stage
from backend.analysis.vocab import run_vocab_stage
from backend.core.clock import Clock
from backend.core.config import Settings
from backend.core.errors import ModelUnavailable, NotFound, ProviderTimeout, ProviderUnavailable
from backend.jobs.runner import Handler, JobContext  # Handler = async (ctx) -> None
from backend.learner.service import LearnerService
from backend.models_mgr.manager import ModelManager, transcribe
from backend.planner.planner import PlannerService
from backend.providers.base import LLMOptions, Msg, Transcript, Word
from backend.storage.models import Job, Turn
from backend.storage.models import Session as SessionRow

_LOG = logging.getLogger(__name__)

# Doc 08 §4 stages 1–8, 10, 11; stage 9 (pronunciation) omitted per D-13.
ANALYZE_STAGE_ORDER: tuple[str, ...] = (
    "1",
    "2",
    "3",
    "4",
    "5",
    "6",
    "7",
    "8",
    "10",
    "11",
)

@dataclass(frozen=True)
class AnalyzeDeps:
    session_factory: sessionmaker[Session]
    model_manager: ModelManager
    data_dir: Path
    asr_conf_floor: float
    gec_prompts: Any
    grammar_map: dict[str, str]
    grammar: Any
    grammar_runtime: Any
    learner: LearnerService
    settings: Settings
    review_categories: ReviewCategoriesBundle
    review_prompts: ReviewPromptBundle
    gmap_version: str
    clock: Clock
    planner: PlannerService | None = None


def _word_to_checkpoint(w: Word) -> dict[str, Any]:
    return {"w": w.text, "start_ms": w.start_ms, "end_ms": w.end_ms, "conf": w.conf}


def _job_started_at(
    session_factory: sessionmaker[Session],
    job_id: int,
) -> str | None:
    with session_factory() as db:
        job = db.get(Job, job_id)
        return job.started_at if job is not None else None


def _load_session_turns(
    session_factory: sessionmaker[Session],
    session_id: int,
) -> tuple[SessionRow, list[Turn]]:
    with session_factory() as db:
        session = db.get(SessionRow, session_id)
        if session is None:
            raise NotFound(f"session not found: {session_id}")
        turns = list(
            db.scalars(
                select(Turn)
                .where(Turn.session_id == session_id, Turn.speaker == "learner")
                .order_by(Turn.idx)
            ).all()
        )
        return session, turns


def _run_stage1(session_factory: sessionmaker[Session], session_id: int) -> dict[str, Any]:
    _session, turns = _load_session_turns(session_factory, session_id)
    rows = [
        stage1_turn_row(
            turn_id=t.id,
            idx=t.idx,
            text_display=t.text_display,
            words_json=t.words_json,
        )
        for t in turns
    ]
    _LOG.info(
        "analyze stage 1 session_id=%s learner_turns=%s",
        session_id,
        len(rows),
    )
    return {"turns": rows}


def _resolve_audio_path(data_dir: Path, audio_path: str | None) -> Path | None:
    if not audio_path:
        return None
    from backend.storage.temp_audio import resolve_learner_audio_file

    return resolve_learner_audio_file(data_dir, audio_path)


async def _transcribe_with_retry(
    handle: Any,
    pcm: bytes,
    sr: int,
) -> Transcript:
    try:
        return await transcribe(handle, pcm, sr)
    except ProviderTimeout:
        return await transcribe(handle, pcm, sr)


def _asr_b_capability_fallbacks() -> list[str]:
    from backend.providers.models_config import load_models_yaml
    from backend.providers.provider_registry import (
        asr_capability_fallbacks,
        default_provider_registry,
    )

    doc = load_models_yaml()
    role = doc.provider_role("asr_b")
    caps = default_provider_registry().get_capabilities(role.provider)
    return asr_capability_fallbacks(caps)


async def _run_stage2(deps: AnalyzeDeps, session_id: int, stage1: dict[str, Any]) -> dict[str, Any]:
    turn_rows: list[dict[str, Any]] = list(stage1.get("turns") or [])
    provider_fallbacks = _asr_b_capability_fallbacks()
    if not turn_rows:
        empty: dict[str, Any] = {"turns": [], "asr_b_available": False}
        if provider_fallbacks:
            empty["provider_fallbacks"] = provider_fallbacks
        return empty

    if "verbatim" in provider_fallbacks:
        skipped = [
            _stage2_skipped_row(
                row,
                skip_reason="no_verbatim",
                words_json=row.get("words_json"),
            )
            for row in turn_rows
        ]
        return {
            "turns": skipped,
            "asr_b_available": False,
            "provider_fallbacks": provider_fallbacks,
        }

    mm = deps.model_manager
    asr_b_failed = False
    failure_reason = "asr_b_unavailable"
    handle = None

    try:
        handle = await mm.acquire("asr_b")
    except ModelUnavailable:
        asr_b_failed = True
    except ProviderUnavailable:
        asr_b_failed = True

    results: list[dict[str, Any]] = []

    try:
        if asr_b_failed:
            for row in turn_rows:
                results.append(
                    _stage2_skipped_row(
                        row,
                        skip_reason=failure_reason,
                        words_json=row.get("words_json"),
                    )
                )
        else:
            assert handle is not None
            for row in turn_rows:
                turn_id = row["turn_id"]
                audio_rel = await asyncio.to_thread(
                    _audio_path_for_turn, deps.session_factory, turn_id
                )
                resolved = _resolve_audio_path(deps.data_dir, audio_rel)
                if resolved is None:
                    results.append(
                        _stage2_skipped_row(
                            row,
                            skip_reason="no_audio",
                            words_json=row.get("words_json"),
                        )
                    )
                    continue

                pcm_outcome = await asyncio.to_thread(
                    load_pcm16_mono, resolved, data_dir=deps.data_dir
                )
                if pcm_outcome[0] is None:
                    skip = pcm_outcome[1]
                    results.append(
                        _stage2_skipped_row(
                            row,
                            skip_reason=skip,
                            words_json=row.get("words_json"),
                        )
                    )
                    continue

                pcm, sr = pcm_outcome
                try:
                    transcript = await _transcribe_with_retry(handle, pcm, sr)
                except (ModelUnavailable, ProviderUnavailable, ProviderTimeout):
                    results.append(
                        _stage2_skipped_row(
                            row,
                            skip_reason=failure_reason,
                            words_json=row.get("words_json"),
                        )
                    )
                    continue

                b_words = [_word_to_checkpoint(w) for w in transcript.words]
                await asyncio.to_thread(
                    _persist_text_verbatim,
                    deps.session_factory,
                    turn_id,
                    transcript.text,
                )
                results.append(
                    {
                        "turn_id": turn_id,
                        "idx": row["idx"],
                        "asr_b": "ok",
                        "skip_reason": None,
                        "reduced_confidence": False,
                        "b_words": b_words,
                        "words_json": row.get("words_json"),
                    }
                )
                _LOG.info(
                    "analyze stage 2 turn_id=%s asr_b=ok b_words=%s",
                    turn_id,
                    len(b_words),
                )
    finally:
        if handle is not None:
            await mm.release(handle)

    out: dict[str, Any] = {"turns": results, "asr_b_available": not asr_b_failed}
    if provider_fallbacks:
        out["provider_fallbacks"] = provider_fallbacks
    return out


def _audio_path_for_turn(session_factory: sessionmaker[Session], turn_id: int) -> str | None:
    with session_factory() as db:
        turn = db.get(Turn, turn_id)
        if turn is None:
            return None
        return turn.audio_path


def _persist_text_verbatim(
    session_factory: sessionmaker[Session],
    turn_id: int,
    text: str,
) -> None:
    with session_factory() as db:
        turn = db.get(Turn, turn_id)
        if turn is None:
            return
        turn.text_verbatim = text
        db.commit()


def _stage2_skipped_row(
    row: dict[str, Any],
    *,
    skip_reason: str,
    words_json: str | None,
) -> dict[str, Any]:
    _LOG.info(
        "analyze stage 2 turn_id=%s asr_b=skipped skip_reason=%s",
        row["turn_id"],
        skip_reason,
    )
    return {
        "turn_id": row["turn_id"],
        "idx": row["idx"],
        "asr_b": "skipped",
        "skip_reason": skip_reason,
        "reduced_confidence": True,
        "b_words": None,
        "words_json": words_json,
    }


def _run_stage3(
    deps: AnalyzeDeps,
    stage1: dict[str, Any],
    stage2: dict[str, Any],
) -> dict[str, Any]:
    s1_by_id = {int(r["turn_id"]): r for r in (stage1.get("turns") or [])}
    s2_by_id = {int(r["turn_id"]): r for r in (stage2.get("turns") or [])}
    turn_results: list[dict[str, Any]] = []
    raw_total = 0
    kept_total = 0

    for turn_id, s1 in sorted(s1_by_id.items(), key=lambda x: x[1]["idx"]):
        s2 = s2_by_id.get(turn_id)
        if s2 is None:
            s2 = _stage2_skipped_row(
                s1,
                skip_reason="asr_b_unavailable",
                words_json=s1.get("words_json"),
            )
        row = stage3_process_turn(
            stage1_turn=s1,
            stage2_turn={**s2, "words_json": s1.get("words_json")},
            asr_conf_floor=deps.asr_conf_floor,
            vocab=None,
        )
        turn_results.append(row)
        raw_total += int(row["raw_candidates"])
        kept_total += int(row["kept_after_conf"])

    _LOG.info(
        "analyze stage 3 turns=%s raw_total=%s kept_total=%s",
        len(turn_results),
        raw_total,
        kept_total,
    )
    return stage3_aggregate_result(
        turns=turn_results,
        raw_total=raw_total,
        kept_total=kept_total,
        stage2=stage2,
    )


def _stage_result_from_payload(payload: dict[str, Any], stage: str) -> dict[str, Any] | None:
    stages = payload.get("stages", {})
    entry = stages.get(stage)
    if isinstance(entry, dict) and entry.get("done"):
        result = entry.get("result")
        if isinstance(result, dict):
            return result
    return None


def build_analyze_handler(deps: AnalyzeDeps) -> Handler:
    async def analyze_session_handler(ctx: JobContext) -> None:
        session_id = ctx.payload.get("session_id")
        if not isinstance(session_id, int):
            msg = "analyze_session payload missing session_id"
            raise NotFound(msg)

        total = len(ANALYZE_STAGE_ORDER)
        stage1_result: dict[str, Any] | None = None
        stage2_result: dict[str, Any] | None = None
        stage3_result: dict[str, Any] | None = None
        stage4_result: dict[str, Any] | None = None
        stage5_result: dict[str, Any] | None = None
        stage6_result: dict[str, Any] | None = None

        def _stage_fraction(stage: str) -> tuple[float, float]:
            idx = ANALYZE_STAGE_ORDER.index(stage)
            return idx / total, (idx + 1) / total

        for index, stage in enumerate(ANALYZE_STAGE_ORDER):
            if ctx.is_cancelled() or ctx.is_stopping():
                return
            stages = ctx.payload.get("stages", {})
            entry = stages.get(stage)
            if isinstance(entry, dict) and entry.get("done"):
                cached = _stage_result_from_payload(ctx.payload, stage)
                if stage == "1" and cached is not None:
                    stage1_result = cached
                if stage == "2" and cached is not None:
                    stage2_result = cached
                if stage == "3" and cached is not None:
                    stage3_result = cached
                if stage == "4" and cached is not None:
                    stage4_result = cached
                if stage == "5" and cached is not None:
                    stage5_result = cached
                if stage == "6" and cached is not None:
                    stage6_result = cached
                continue

            if stage == "1":
                try:
                    result = await asyncio.to_thread(_run_stage1, deps.session_factory, session_id)
                except NotFound:
                    raise
                stage1_result = result
            elif stage == "2":
                if stage1_result is None:
                    stage1_result = _stage_result_from_payload(ctx.payload, "1") or {
                        "turns": [],
                    }
                result = await _run_stage2(deps, session_id, stage1_result)
                stage2_result = result
            elif stage == "3":
                if stage1_result is None:
                    stage1_result = _stage_result_from_payload(ctx.payload, "1") or {"turns": []}
                if stage2_result is None:
                    stage2_result = _stage_result_from_payload(ctx.payload, "2") or {"turns": []}
                result = _run_stage3(deps, stage1_result, stage2_result)
                stage3_result = result
            elif stage == "4":
                if stage1_result is None:
                    stage1_result = _stage_result_from_payload(ctx.payload, "1") or {"turns": []}
                if stage3_result is None:
                    stage3_result = _stage_result_from_payload(ctx.payload, "3") or {"turns": []}
                p0, p1 = _stage_fraction("4")
                result = await run_grammar_stage4(
                    ctx,
                    session_factory=deps.session_factory,
                    model_manager=deps.model_manager,
                    prompts=deps.gec_prompts,
                    grammar=deps.grammar,
                    runtime=deps.grammar_runtime,
                    stage1=stage1_result,
                    stage3=stage3_result,
                    progress_start=p0,
                    progress_end=p1,
                )
                if not result:
                    return
                stage4_result = result
            elif stage == "5":
                if stage4_result is None:
                    stage4_result = _stage_result_from_payload(ctx.payload, "4") or {}
                p0, p1 = _stage_fraction("5")
                result = await run_grammar_stage5(
                    ctx,
                    model_manager=deps.model_manager,
                    prompts=deps.gec_prompts,
                    grammar=deps.grammar,
                    runtime=deps.grammar_runtime,
                    stage4=stage4_result,
                    progress_start=p0,
                    progress_end=p1,
                )
                if not result:
                    return
                stage5_result = result
            elif stage == "6":
                if stage4_result is None:
                    stage4_result = _stage_result_from_payload(ctx.payload, "4") or {}
                if stage5_result is None:
                    stage5_result = _stage_result_from_payload(ctx.payload, "5") or {}
                result = run_grammar_stage6(
                    grammar=deps.grammar,
                    grammar_map=deps.grammar_map,
                    stage4=stage4_result,
                    stage5=stage5_result,
                )
                stage6_result = result
            elif stage == "7":
                if stage1_result is None:
                    stage1_result = _stage_result_from_payload(ctx.payload, "1") or {"turns": []}
                result = await asyncio.to_thread(
                    run_fluency_stage,
                    stage1_result,
                    settings=deps.settings.fluency,
                )
            elif stage == "8":
                if stage1_result is None:
                    stage1_result = _stage_result_from_payload(ctx.payload, "1") or {"turns": []}
                if stage6_result is None:
                    stage6_result = _stage_result_from_payload(ctx.payload, "6") or {}
                result = await asyncio.to_thread(
                    run_vocab_stage,
                    stage1_result,
                    session_factory=deps.session_factory,
                    session_id=session_id,
                    new_words_max=deps.settings.review.new_words_max,
                    stage6=stage6_result,
                    data_dir=deps.data_dir,
                )
            elif stage == "10":
                if stage4_result is None:
                    stage4_result = _stage_result_from_payload(ctx.payload, "4") or {}
                if stage5_result is None:
                    stage5_result = _stage_result_from_payload(ctx.payload, "5") or {}
                if stage6_result is None:
                    stage6_result = _stage_result_from_payload(ctx.payload, "6") or {}
                stage8_for_10 = _stage_result_from_payload(ctx.payload, "8") or {}
                stage7_for_10 = _stage_result_from_payload(ctx.payload, "7") or {}
                result = await asyncio.to_thread(
                    run_persist_stage,
                    session_factory=deps.session_factory,
                    learner=deps.learner,
                    session_id=session_id,
                    stage4=stage4_result,
                    stage5=stage5_result,
                    stage6=stage6_result,
                    stage8=stage8_for_10,
                    stage7=stage7_for_10,
                    grammar=deps.settings.grammar,
                    gmap_version=deps.gmap_version,
                )
                if deps.planner is not None:
                    with deps.session_factory() as db:
                        sess_row = db.get(SessionRow, session_id)
                        uid = (
                            int(sess_row.user_id)
                            if sess_row is not None and sess_row.user_id is not None
                            else None
                        )
                    if uid is not None:
                        deps.planner.mark_stale(uid)
            elif stage == "11":
                if stage1_result is None:
                    stage1_result = _stage_result_from_payload(ctx.payload, "1") or {"turns": []}
                if stage3_result is None:
                    stage3_result = _stage_result_from_payload(ctx.payload, "3") or {"turns": []}
                if stage4_result is None:
                    stage4_result = _stage_result_from_payload(ctx.payload, "4") or {}
                if stage6_result is None:
                    stage6_result = _stage_result_from_payload(ctx.payload, "6") or {}
                s7 = _stage_result_from_payload(ctx.payload, "7") or {}
                s8 = _stage_result_from_payload(ctx.payload, "8") or {}
                if not s7:
                    s7 = await asyncio.to_thread(
                        run_fluency_stage,
                        stage1_result,
                        settings=deps.settings.fluency,
                    )
                if not s8:
                    s8 = await asyncio.to_thread(
                        run_vocab_stage,
                        stage1_result,
                        session_factory=deps.session_factory,
                        session_id=session_id,
                        new_words_max=deps.settings.review.new_words_max,
                        stage6=stage6_result,
                        data_dir=deps.data_dir,
                    )
                review_llm_handle: Any = None

                async def _correct_sentence_for_10b(text: str) -> str:
                    nonlocal review_llm_handle
                    if review_llm_handle is None:
                        try:
                            review_llm_handle = await deps.model_manager.acquire("analysis_llm")
                        except (ModelUnavailable, ProviderUnavailable, ProviderTimeout):
                            return ""
                    llm = review_llm_handle.provider
                    runtime = deps.grammar_runtime
                    prompt = build_corrector_prompt(text, deps.gec_prompts)
                    seed_eff = (
                        deps.settings.grammar.seeds[0]
                        if runtime.capabilities.seed
                        else None
                    )
                    schema_for_provider = (
                        corrector_json_schema()
                        if runtime.capabilities.structured_output
                        else None
                    )
                    opts = LLMOptions(
                        temperature=0.0,
                        seed=seed_eff,
                        max_tokens=deps.settings.grammar.num_predict,
                        extra=dict(runtime.llm_extra),
                    )
                    try:
                        raw = await llm.chat(
                            [Msg(role="user", content=prompt)],
                            schema=schema_for_provider,
                            stream=False,
                            options=opts,
                        )
                    except (ModelUnavailable, ProviderUnavailable, ProviderTimeout):
                        return ""
                    parsed = parse_corrector_response(str(raw))
                    return parsed or ""

                job_started_at = await asyncio.to_thread(
                    _job_started_at,
                    deps.session_factory,
                    ctx.job_id,
                )
                try:
                    result = await run_review_stage(
                        ctx,
                        session_factory=deps.session_factory,
                        model_manager=deps.model_manager,
                        settings=deps.settings,
                        categories=deps.review_categories,
                        prompts=deps.review_prompts,
                        session_id=session_id,
                        stage1=stage1_result,
                        stage3=stage3_result,
                        stage4=stage4_result,
                        stage6=stage6_result,
                        stage7=s7,
                        stage8=s8,
                        clock=deps.clock,
                        correct_sentence=_correct_sentence_for_10b,
                        learner=deps.learner,
                        job_started_at=job_started_at,
                    )
                finally:
                    if review_llm_handle is not None:
                        try:
                            await deps.model_manager.release(review_llm_handle)
                        except (
                            ModelUnavailable,
                            ProviderUnavailable,
                            ProviderTimeout,
                            Exception,
                        ):
                            _LOG.warning("analyze stage 11 corrector release failed")
            else:
                result = {}

            await ctx.checkpoint(stage, result)
            await ctx.progress((index + 1) / total)
            if ctx.is_cancelled() or ctx.is_stopping():
                return

    return analyze_session_handler
