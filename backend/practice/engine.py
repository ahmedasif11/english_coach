"""Practice stage machine (doc 10 §11.1). Persists state on practice_run."""

from __future__ import annotations

import asyncio
import json
import logging
from collections.abc import Awaitable, Callable
from pathlib import Path
from typing import Any, Literal

from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session, sessionmaker

from backend.core.clock import Clock
from backend.core.errors import Conflict, ModelUnavailable, NotFound, ProviderUnavailable
from backend.learner.mastery import load_mastery_yaml
from backend.learner.schemas import PracticeItemRef
from backend.learner.service import LearnerService
from backend.learner.vocab_schedule import VocabRating, outcome_to_rating
from backend.practice.evaluator import (
    SpokenEvalResult,
    correct_answer_text,
    item_is_scorable,
    score_lexicon_answer,
    score_spoken_transcripts,
    score_text_answer,
)
from backend.practice.items import (
    PracticeQueueItem,
    build_controlled_queue,
    build_guided_queue,
    build_lexicon_queue_item,
    build_transfer_queue,
    load_concept_card,
    normalize_item_text,
    pick_extra_s3_items,
    resolve_personal_error_spot_items,
)
from backend.practice.propose import PracticeProposer
from backend.storage.models import LexiconItem, Observation, PracticeRun
from backend.storage.models import Session as SessionRow
from backend.storage.temp_audio import (
    delete_practice_attempt_clip,
    practice_attempt_audio_relpath,
)

_LOG = logging.getLogger(__name__)

Stage = Literal[
    "diagnose",
    "teach",
    "noticing",
    "controlled",
    "guided",
    "transfer",
    "verdict",
    "abandoned",
]
AdvanceAction = Literal["start", "continue", "back"]


class PracticeEngineError(Exception):
    pass


class DiagnoseStep(BaseModel):
    kind: Literal["diagnose"] = "diagnose"
    evidence: list[dict[str, Any]]
    error_count: int
    message: str | None = None


class TeachStep(BaseModel):
    kind: Literal["teach"] = "teach"
    concept_id: str
    card_reviewed: bool
    sections: dict[str, Any]


class NoticingStep(BaseModel):
    kind: Literal["noticing"] = "noticing"
    pairs: list[dict[str, str]]


class ItemStep(BaseModel):
    kind: Literal["item"] = "item"
    item_id: int
    item_type: str
    scaffold: str
    spoken: bool
    prompt: str
    instructions: str | None = None
    incorrect_sentence: str | None = None
    choices: list[dict[str, str]] | None = None
    stage: Stage


class VerdictStep(BaseModel):
    kind: Literal["verdict"] = "verdict"
    verdict: Literal["improving", "needs_more"]
    mean_credit: float
    evidence: list[str]


class AbandonedStep(BaseModel):
    kind: Literal["abandoned"] = "abandoned"


PracticeStep = DiagnoseStep | TeachStep | NoticingStep | ItemStep | VerdictStep | AbandonedStep


class AttemptFeedback(BaseModel):
    kind: Literal["prompt", "hint", "explicit"]
    text: str
    when_excerpt: list[str] | None = None


class AttemptResult(BaseModel):
    outcome: Literal["correct", "incorrect", "retry", "advance", "ended"]
    rung: int | None = None
    credit: float | None = None
    feedback: AttemptFeedback | None = None
    you_said: str | None = None
    spoken_unavailable: bool = False
    next_step: PracticeStep | None = None


SpokenTranscribeFn = Callable[[bytes], Awaitable[tuple[str, str]]]


class _ActiveItem(BaseModel):
    item_id: int
    try_no: int = 1


class _RunRuntime(BaseModel):
    controlled_queue: list[dict[str, Any]] = Field(default_factory=list)
    guided_queue: list[dict[str, Any]] = Field(default_factory=list)
    transfer_queue: list[dict[str, Any]] = Field(default_factory=list)
    stage_requeue: list[dict[str, Any]] = Field(default_factory=list)
    requeued_item_ids: list[int] = Field(default_factory=list)
    controlled_index: int = 0
    guided_index: int = 0
    transfer_index: int = 0
    active: _ActiveItem | None = None
    credits: list[float] = Field(default_factory=list)
    consecutive_rung3_fails: int = 0
    spoken_success_rung12: bool = False
    asr_b_preacquired: bool = False
    show_when_excerpt: bool = False
    skipped_noticing: bool = False
    source_observation_id: int | None = None
    lexicon_hint_shown: bool = False
    attempt_events: int = 0


def _iso_now(clock: Clock) -> str:
    return clock.now().isoformat().replace("+00:00", "Z")


def _queue_item_to_dict(item: PracticeQueueItem) -> dict[str, Any]:
    return {
        "item_id": item.item_id,
        "seed_id": item.seed_id,
        "item_type": item.item_type,
        "scaffold": item.scaffold,
        "source": item.source,
        "payload": item.payload,
    }


def _queue_item_from_dict(data: dict[str, Any]) -> PracticeQueueItem:
    return PracticeQueueItem(
        item_id=int(data["item_id"]),
        seed_id=str(data["seed_id"]),
        item_type=str(data["item_type"]),
        scaffold=str(data["scaffold"]),
        source=data["source"],
        payload=dict(data["payload"]),
    )


def _append_stage_log(run: PracticeRun, entry: dict[str, Any]) -> None:
    existing: list[Any] = []
    if run.stage_log_json:
        parsed = json.loads(run.stage_log_json)
        if isinstance(parsed, list):
            existing = parsed
    existing.append(entry)
    run.stage_log_json = json.dumps(existing, separators=(",", ":"))


class PracticeEngine:
    def __init__(
        self,
        session_factory: sessionmaker[Session],
        clock: Clock,
        learner: LearnerService,
        *,
        data_dir: Path | None = None,
        model_manager: Any | None = None,
        spoken_transcribe: SpokenTranscribeFn | None = None,
        practice_proposer: PracticeProposer | None = None,
    ) -> None:
        self._session_factory = session_factory
        self._clock = clock
        self._learner = learner
        self._data_dir = data_dir
        self._model_manager = model_manager
        self._spoken_transcribe = spoken_transcribe
        self._practice_proposer = practice_proposer
        self._asr_b_handle: Any | None = None

    def configure_speech(
        self,
        *,
        data_dir: Path,
        model_manager: Any,
        spoken_transcribe: SpokenTranscribeFn | None = None,
    ) -> None:
        self._data_dir = data_dir
        self._model_manager = model_manager
        if spoken_transcribe is not None:
            self._spoken_transcribe = spoken_transcribe

    def asr_b_available(self) -> bool:
        if self._spoken_transcribe is not None:
            return True
        return self._asr_b_handle is not None

    def _run_async(self, coro: Awaitable[Any]) -> Any:
        return asyncio.run(coro)

    async def _default_spoken_transcribe(self, pcm16: bytes) -> tuple[str, str]:
        if self._spoken_transcribe is not None:
            return await self._spoken_transcribe(pcm16)
        mm = self._model_manager
        if mm is None or self._asr_b_handle is None:
            raise ProviderUnavailable("spoken ASR unavailable")
        asr_a = await mm.acquire("asr_a")
        try:
            ta = await asr_a.provider.transcribe(pcm16, 16_000)
        finally:
            await mm.release(asr_a)
        tb = await self._asr_b_handle.provider.transcribe(pcm16, 16_000)
        return ta.text, tb.text

    def _preacquire_asr_b_sync(self, runtime: _RunRuntime) -> None:
        if runtime.asr_b_preacquired or self._spoken_transcribe is not None:
            runtime.asr_b_preacquired = True
            return
        mm = self._model_manager
        if mm is None:
            return

        async def _acquire() -> Any:
            return await mm.acquire("asr_b")

        try:
            self._asr_b_handle = self._run_async(_acquire())
            runtime.asr_b_preacquired = True
        except (ModelUnavailable, ProviderUnavailable):
            self._asr_b_handle = None
            runtime.asr_b_preacquired = False

    def _release_asr_b_sync(self) -> None:
        handle = self._asr_b_handle
        self._asr_b_handle = None
        if handle is None or self._model_manager is None:
            return

        async def _release() -> None:
            await self._model_manager.release(handle)

        try:
            self._run_async(_release())
        except Exception:
            _LOG.exception("practice ASR-B release failed")

    def create_run(
        self,
        user_id: int,
        *,
        session_id: int,
        concept_id: str,
        source_observation_id: int | None = None,
        personal_items: list[dict[str, Any]] | None = None,
    ) -> int:
        card = load_concept_card(concept_id)
        if card is None:
            raise NotFound(f"no card for concept {concept_id}")

        if personal_items is None:
            personal_items = resolve_personal_error_spot_items(
                self._session_factory,
                user_id,
                concept_id=concept_id,
                card=card,
                source_observation_id=source_observation_id,
            )

        dropped: list[dict[str, Any]] = []
        generated_items: list[dict[str, Any]] = []
        served_hashes: list[str] = []
        propose_dropped: list[dict[str, Any]] = []
        if self._practice_proposer is not None:
            propose_result = self._practice_proposer.propose_sync(
                user_id,
                concept_id=concept_id,
                card=card,
            )
            generated_items = propose_result.items
            served_hashes = propose_result.served_hashes
            propose_dropped = propose_result.dropped

        controlled = build_controlled_queue(
            card,
            personal_items=personal_items,
            generated_items=generated_items,
            log_dropped=dropped,
        )
        runtime = _RunRuntime(
            controlled_queue=[_queue_item_to_dict(i) for i in controlled],
            guided_queue=[
                _queue_item_to_dict(i)
                for i in build_guided_queue(card, generated_items=generated_items)
            ],
            transfer_queue=[
                _queue_item_to_dict(i)
                for i in build_transfer_queue(card, generated_items=generated_items)
            ],
            source_observation_id=source_observation_id,
        )
        now = _iso_now(self._clock)
        with self._session_factory() as db:
            sess = db.get(SessionRow, session_id)
            if sess is None or int(sess.user_id) != user_id:
                raise NotFound(f"session not found: {session_id}")
            run = PracticeRun(
                user_id=user_id,
                session_id=session_id,
                concept_id=concept_id,
                card_version=str(card.get("card_version", "1")),
                card_reviewed=1 if card.get("reviewed_by_owner") else 0,
                source_observation_id=source_observation_id,
                stage="diagnose",
                scaffold_level="S3",
                item_queue_json=runtime.model_dump_json(),
                started_at=now,
            )
            db.add(run)
            db.flush()
            for entry in dropped:
                _append_stage_log(run, {"event": "guard_drop", **entry})
            for entry in propose_dropped:
                _append_stage_log(run, {"event": "propose_drop", **entry})
            if served_hashes:
                _append_stage_log(
                    run,
                    {"event": "served_hashes", "hashes": served_hashes, "ts": now},
                )
            db.commit()
            return int(run.id)

    def create_lexicon_run(
        self,
        user_id: int,
        *,
        session_id: int,
        lexicon_item_id: int,
    ) -> int:
        with self._session_factory() as db:
            sess = db.get(SessionRow, session_id)
            if sess is None or int(sess.user_id) != user_id:
                raise NotFound(f"session not found: {session_id}")
            row = db.get(LexiconItem, lexicon_item_id)
            if row is None or int(row.user_id) != user_id:
                raise NotFound(f"lexicon item not found: {lexicon_item_id}")
            if row.status in ("proposed", "skipped"):
                raise Conflict("lexicon item is not scheduled")
            if row.status not in ("learning", "used_unprompted", "established"):
                raise Conflict("lexicon item is not scheduled")
            lemma = str(row.lemma)
            item = build_lexicon_queue_item(lemma)
            runtime = _RunRuntime(
                controlled_queue=[_queue_item_to_dict(item)],
                controlled_index=0,
            )
            now = _iso_now(self._clock)
            run = PracticeRun(
                user_id=user_id,
                session_id=session_id,
                lexicon_item_id=lexicon_item_id,
                concept_id=None,
                card_version=None,
                card_reviewed=0,
                stage="controlled",
                scaffold_level="S0",
                item_queue_json=runtime.model_dump_json(),
                started_at=now,
            )
            db.add(run)
            db.flush()
            runtime.active = _ActiveItem(item_id=item.item_id, try_no=1)
            self._save(run, runtime)
            db.commit()
            return int(run.id)

    def _load(
        self,
        db: Session,
        user_id: int,
        run_id: int,
    ) -> tuple[PracticeRun, _RunRuntime, dict[str, Any]]:
        run = db.get(PracticeRun, run_id)
        if run is None or int(run.user_id) != user_id:
            raise NotFound(f"practice run not found: {run_id}")
        raw = json.loads(run.item_queue_json or "{}")
        runtime = _RunRuntime.model_validate(raw)
        if run.lexicon_item_id is not None:
            return run, runtime, {}
        card = load_concept_card(str(run.concept_id or ""))
        if card is None:
            raise PracticeEngineError(f"missing card for run {run_id}")
        return run, runtime, card

    def _save(self, run: PracticeRun, runtime: _RunRuntime) -> None:
        run.item_queue_json = runtime.model_dump_json()

    def _can_go_back(self, run: PracticeRun, runtime: _RunRuntime) -> bool:
        if runtime.credits or runtime.attempt_events > 0:
            return False
        stage = str(run.stage or "")
        if stage in ("teach", "noticing"):
            return True
        return stage == "controlled" and runtime.controlled_index == 0

    def get_run_status(self, user_id: int, run_id: int) -> dict[str, Any]:
        with self._session_factory() as db:
            run, runtime, _card = self._load(db, user_id, run_id)
            done = len(runtime.credits)
            remaining = len(runtime.stage_requeue)
            for stage in ("controlled", "guided", "transfer"):
                queue, _kind = self._current_queue(runtime, stage)
                idx = self._queue_index(runtime, stage)
                remaining += max(0, len(queue) - idx)
            status: dict[str, Any] = {
                "stage": run.stage,
                "progress": {"done": done, "total": done + remaining},
                "scaffold_level": run.scaffold_level,
                "card_reviewed": bool(run.card_reviewed),
            }
            if run.verdict:
                status["verdict"] = run.verdict
            status["can_go_back"] = self._can_go_back(run, runtime)
            return status

    def end_run(self, user_id: int, run_id: int) -> AbandonedStep:
        now = _iso_now(self._clock)
        with self._session_factory() as db:
            run, runtime, _card = self._load(db, user_id, run_id)
            if run.stage == "abandoned":
                return AbandonedStep()
            _append_stage_log(
                run,
                {"event": "abandoned", "from_stage": run.stage, "ts": now},
            )
            run.stage = "abandoned"
            run.ended_at = now
            runtime.active = None
            self._save(run, runtime)
            db.commit()
        self._release_asr_b_sync()
        return AbandonedStep()

    def advance(self, user_id: int, run_id: int, action: AdvanceAction) -> PracticeStep:
        with self._session_factory() as db:
            run, runtime, card = self._load(db, user_id, run_id)
            stage = str(run.stage or "diagnose")
            if stage == "abandoned":
                return AbandonedStep()
            if stage == "verdict":
                return self._verdict_step(run, runtime)

            if action == "back":
                step = self._advance_back(db, run, runtime, card, user_id)
                self._save(run, runtime)
                db.commit()
                return step

            if stage == "diagnose":
                if action != "start":
                    raise Conflict("diagnose expects action start")
                run.stage = "teach"
                self._save(run, runtime)
                db.commit()
                return self._teach_step(run, card)

            if stage == "teach":
                if action != "continue":
                    raise Conflict("teach expects action continue")
                if self._has_own_errors(db, user_id, str(run.concept_id)):
                    run.stage = "noticing"
                else:
                    run.stage = "controlled"
                    runtime.skipped_noticing = True
                self._save(run, runtime)
                db.commit()
                return self.get_step(user_id, run_id)

            if stage == "noticing":
                if action != "continue":
                    raise Conflict("noticing expects action continue")
                run.stage = "controlled"
                self._save(run, runtime)
                db.commit()
                return self.get_step(user_id, run_id)

            if stage in ("controlled", "guided", "transfer"):
                step = self._pass_spoken_active(db, run, runtime, card, user_id)
                if step is not None:
                    self._save(run, runtime)
                    db.commit()
                    return step
                raise Conflict(f"stage {stage} uses item attempts, not advance")

            raise PracticeEngineError(f"cannot advance from stage {stage}")

    def _advance_back(
        self,
        db: Session,
        run: PracticeRun,
        runtime: _RunRuntime,
        card: dict[str, Any],
        user_id: int,
    ) -> PracticeStep:
        if runtime.credits or runtime.attempt_events > 0:
            raise Conflict("cannot go back after attempts")
        stage = str(run.stage or "")
        runtime.active = None
        if stage == "teach":
            run.stage = "diagnose"
            return self._diagnose_step(db, user_id, run)
        if stage == "noticing":
            run.stage = "teach"
            return self._teach_step(run, card)
        if stage == "controlled":
            if runtime.controlled_index > 0:
                raise Conflict("cannot go back past first item")
            if runtime.skipped_noticing:
                run.stage = "teach"
                return self._teach_step(run, card)
            run.stage = "noticing"
            return self._noticing_step(db, user_id, run)
        raise Conflict(f"cannot go back from stage {stage}")

    def get_step(self, user_id: int, run_id: int) -> PracticeStep:
        with self._session_factory() as db:
            run, runtime, card = self._load(db, user_id, run_id)
            stage = str(run.stage or "diagnose")
            step: PracticeStep
            if stage == "abandoned":
                step = AbandonedStep()
            elif stage == "diagnose":
                step = self._diagnose_step(db, user_id, run)
            elif stage == "teach":
                step = self._teach_step(run, card)
            elif stage == "noticing":
                step = self._noticing_step(db, user_id, run)
            elif stage == "controlled":
                step = self._item_step(db, run, runtime, card, "controlled")
            elif stage == "guided":
                step = self._item_step(db, run, runtime, card, "guided")
            elif stage == "transfer":
                step = self._item_step(db, run, runtime, card, "transfer")
            elif stage == "verdict":
                step = self._verdict_step(run, runtime)
            else:
                raise PracticeEngineError(f"unknown stage {stage}")
            self._save(run, runtime)
            db.commit()
            return step

    def submit_attempt(
        self,
        user_id: int,
        run_id: int,
        item_id: int,
        answer: str,
    ) -> AttemptResult:
        with self._session_factory() as db:
            run, runtime, card = self._load(db, user_id, run_id)
            stage = str(run.stage or "")
            if stage in ("abandoned", "verdict", "diagnose", "teach", "noticing"):
                raise Conflict(f"cannot attempt in stage {stage}")

            item, queue_kind = self._resolve_item(runtime, item_id, stage)
            if item is None:
                raise NotFound(f"item {item_id} not active in run {run_id}")

            if run.lexicon_item_id is not None:
                result = self._submit_lexicon_attempt(
                    db,
                    run,
                    runtime,
                    user_id,
                    item,
                    answer,
                )
                db.commit()
                return result

            runtime.attempt_events += 1
            self._save(run, runtime)

            if not item_is_scorable(item.item_type):
                if self.asr_b_available():
                    return self._submit_spoken_typed_answer(
                        db,
                        run,
                        runtime,
                        card,
                        user_id,
                        item,
                        item_id,
                        answer,
                    )
                return self._submit_spoken_text_fallback(
                    db,
                    run,
                    runtime,
                    card,
                    user_id,
                    item,
                    answer,
                )

            active = runtime.active or _ActiveItem(item_id=item_id, try_no=1)
            if active.item_id != item_id:
                raise Conflict("item_id does not match active item")

            correct = score_text_answer(item.payload, answer)
            if correct:
                self._finalize_item(
                    db,
                    run,
                    runtime,
                    card,
                    user_id,
                    item,
                    final_rung=active.try_no,
                    outcome="correct",
                    response_text=answer,
                )
                db.commit()
                next_step = self.get_step(user_id, run_id)
                return AttemptResult(
                    outcome="correct",
                    rung=active.try_no,
                    credit=runtime.credits[-1] if runtime.credits else None,
                    next_step=next_step,
                )

            if active.try_no >= 3:
                explicit = self._explicit_feedback(item, card)
                self._finalize_item(
                    db,
                    run,
                    runtime,
                    card,
                    user_id,
                    item,
                    final_rung=3,
                    outcome="incorrect",
                    response_text=answer,
                )
                db.commit()
                next_step = self.get_step(user_id, run_id)
                return AttemptResult(
                    outcome="ended" if run.stage == "verdict" else "advance",
                    rung=3,
                    credit=0.2,
                    feedback=explicit,
                    next_step=next_step,
                )

            feedback = self._wrong_feedback(item, card, active.try_no)
            if runtime.show_when_excerpt:
                when = (card.get("explain") or {}).get("when") or []
                feedback = AttemptFeedback(
                    kind=feedback.kind,
                    text=feedback.text,
                    when_excerpt=[str(w) for w in when],
                )
                runtime.show_when_excerpt = False
            active.try_no += 1
            runtime.active = active
            self._save(run, runtime)
            db.commit()
            return AttemptResult(outcome="retry", rung=active.try_no - 1, feedback=feedback)

    def submit_spoken_attempt(
        self,
        user_id: int,
        run_id: int,
        item_id: int,
        wav_pcm16: bytes,
    ) -> AttemptResult:
        if self._data_dir is None:
            raise PracticeEngineError("practice speech is not configured")
        with self._session_factory() as db:
            run, runtime, card = self._load(db, user_id, run_id)
            stage = str(run.stage or "")
            if stage in ("abandoned", "verdict", "diagnose", "teach", "noticing"):
                raise Conflict(f"cannot attempt in stage {stage}")

            item, _ = self._resolve_item(runtime, item_id, stage)
            if item is None:
                raise NotFound(f"item {item_id} not active in run {run_id}")

            active = runtime.active or _ActiveItem(item_id=item_id, try_no=1)
            if active.item_id != item_id:
                raise Conflict("item_id does not match active item")

            runtime.attempt_events += 1
            self._save(run, runtime)

            if item.item_type == "lexicon":
                if not self.asr_b_available():
                    db.commit()
                    feedback = AttemptFeedback(
                        kind="prompt",
                        text="spoken check unavailable — type your answer instead.",
                    )
                    return AttemptResult(
                        outcome="retry",
                        rung=active.try_no,
                        feedback=feedback,
                        spoken_unavailable=True,
                    )
                rel = practice_attempt_audio_relpath(run_id, item_id, active.try_no)
                path = self._data_dir / rel
                path.parent.mkdir(parents=True, exist_ok=True)
                path.write_bytes(wav_pcm16)
                try:
                    display, verbatim = self._run_async(
                        self._default_spoken_transcribe(wav_pcm16),
                    )
                    transcript = display or verbatim
                    result = self._submit_lexicon_attempt(
                        db,
                        run,
                        runtime,
                        user_id,
                        item,
                        transcript,
                        you_said=transcript,
                    )
                    db.commit()
                    if result.next_step is None and run.stage == "verdict":
                        result.next_step = self.get_step(user_id, run_id)
                    return result
                finally:
                    delete_practice_attempt_clip(self._data_dir, rel)

            if item_is_scorable(item.item_type):
                raise Conflict("text items require submit_attempt")

            if not self.asr_b_available():
                self._save(run, runtime)
                db.commit()
                feedback = AttemptFeedback(
                    kind="prompt",
                    text="spoken check unavailable — type your answer instead.",
                )
                return AttemptResult(
                    outcome="retry",
                    rung=active.try_no,
                    feedback=feedback,
                    spoken_unavailable=True,
                )

            rel = practice_attempt_audio_relpath(run_id, item_id, active.try_no)
            path = self._data_dir / rel
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(wav_pcm16)
            try:
                display, verbatim = self._run_async(self._default_spoken_transcribe(wav_pcm16))
                spoken = score_spoken_transcripts(
                    concept_id=str(run.concept_id or ""),
                    item=item.payload,
                    text_display=display,
                    text_verbatim=verbatim,
                )
                result = self._apply_spoken_eval(
                    db,
                    run,
                    runtime,
                    card,
                    user_id,
                    item,
                    active,
                    spoken,
                    response_text=verbatim,
                )
                db.commit()
                if result.outcome != "retry":
                    result.next_step = self.get_step(user_id, run_id)
                return result
            finally:
                delete_practice_attempt_clip(self._data_dir, rel)

    def _submit_spoken_typed_answer(
        self,
        db: Session,
        run: PracticeRun,
        runtime: _RunRuntime,
        card: dict[str, Any],
        user_id: int,
        item: PracticeQueueItem,
        item_id: int,
        answer: str,
    ) -> AttemptResult:
        active = runtime.active or _ActiveItem(item_id=item_id, try_no=1)
        if active.item_id != item_id:
            raise Conflict("item_id does not match active item")

        pasted = answer.strip()
        if not pasted:
            raise Conflict("spoken items require audio or a typed answer")

        if item.item_type == "speak_free":
            self._learner.record_item_outcome(
                user_id,
                int(run.id),
                PracticeItemRef(item_id=item.item_id),
                final_rung=active.try_no,
                outcome="not_attempted",
                scaffold=item.scaffold,
                card_version=str(run.card_version or "1"),
                quote=pasted,
                try_no=active.try_no,
                response_text=pasted,
                skip_observation=True,
            )
            runtime.active = None
            self._advance_after_item(
                db,
                run,
                runtime,
                card,
                user_id,
                item,
                recorded=False,
            )
            db.commit()
            next_step = self.get_step(user_id, int(run.id))
            return AttemptResult(
                outcome="advance",
                rung=active.try_no,
                next_step=next_step,
            )

        spoken = score_spoken_transcripts(
            concept_id=str(run.concept_id or ""),
            item=item.payload,
            text_display=pasted,
            text_verbatim=pasted,
        )
        result = self._apply_spoken_eval(
            db,
            run,
            runtime,
            card,
            user_id,
            item,
            active,
            spoken,
            response_text=pasted,
        )
        db.commit()
        if result.outcome != "retry":
            result.next_step = self.get_step(user_id, int(run.id))
        return result

    def _submit_spoken_text_fallback(
        self,
        db: Session,
        run: PracticeRun,
        runtime: _RunRuntime,
        card: dict[str, Any],
        user_id: int,
        item: PracticeQueueItem,
        answer: str,
    ) -> AttemptResult:
        active = runtime.active or _ActiveItem(item_id=item.item_id, try_no=1)
        unavailable_note = "spoken check unavailable — type your answer instead."
        if item.item_type == "speak_free":
            self._learner.record_item_outcome(
                user_id,
                int(run.id),
                PracticeItemRef(item_id=item.item_id),
                final_rung=active.try_no,
                outcome="not_attempted",
                scaffold=item.scaffold,
                card_version=str(run.card_version or "1"),
                quote=answer,
                try_no=active.try_no,
                response_text=answer,
                skip_observation=True,
            )
            runtime.active = None
            self._advance_after_item(
                db,
                run,
                runtime,
                card,
                user_id,
                item,
                recorded=False,
            )
            db.commit()
            next_step = self.get_step(user_id, int(run.id))
            return AttemptResult(
                outcome="advance",
                rung=active.try_no,
                feedback=AttemptFeedback(kind="prompt", text=unavailable_note),
                spoken_unavailable=True,
                next_step=next_step,
            )

        ref = str(item.payload.get("correct_sentence") or "")
        correct = (
            normalize_item_text(answer) == normalize_item_text(ref)
            if ref
            else False
        )
        if correct:
            self._finalize_item(
                db,
                run,
                runtime,
                card,
                user_id,
                item,
                final_rung=active.try_no,
                outcome="correct",
                response_text=answer,
                observation_status="suspected",
            )
            db.commit()
            next_step = self.get_step(user_id, int(run.id))
            return AttemptResult(
                outcome="correct",
                rung=active.try_no,
                credit=runtime.credits[-1] if runtime.credits else None,
                feedback=AttemptFeedback(kind="prompt", text=unavailable_note),
                you_said=answer,
                spoken_unavailable=True,
                next_step=next_step,
            )

        if active.try_no >= 3:
            explicit = self._explicit_feedback(item, card)
            self._finalize_item(
                db,
                run,
                runtime,
                card,
                user_id,
                item,
                final_rung=3,
                outcome="incorrect",
                response_text=answer,
                observation_status="suspected",
            )
            db.commit()
            next_step = self.get_step(user_id, int(run.id))
            return AttemptResult(
                outcome="ended" if run.stage == "verdict" else "advance",
                rung=3,
                credit=0.2,
                feedback=AttemptFeedback(
                    kind="explicit",
                    text=f"{unavailable_note} {explicit.text}".strip(),
                ),
                you_said=answer,
                spoken_unavailable=True,
                next_step=next_step,
            )

        feedback = self._wrong_feedback(item, card, active.try_no)
        feedback = AttemptFeedback(
            kind=feedback.kind,
            text=f"{unavailable_note} {feedback.text}".strip(),
        )
        active.try_no += 1
        runtime.active = active
        self._save(run, runtime)
        db.commit()
        return AttemptResult(
            outcome="retry",
            rung=active.try_no - 1,
            feedback=feedback,
            you_said=answer,
            spoken_unavailable=True,
        )

    def _apply_spoken_eval(
        self,
        db: Session,
        run: PracticeRun,
        runtime: _RunRuntime,
        card: dict[str, Any],
        user_id: int,
        item: PracticeQueueItem,
        active: _ActiveItem,
        spoken: SpokenEvalResult,
        *,
        response_text: str,
    ) -> AttemptResult:
        if spoken.outcome == "correct":
            self._finalize_item(
                db,
                run,
                runtime,
                card,
                user_id,
                item,
                final_rung=active.try_no,
                outcome="correct",
                response_text=response_text,
                observation_status=spoken.observation_status,
            )
            return AttemptResult(
                outcome="correct",
                rung=active.try_no,
                credit=runtime.credits[-1] if runtime.credits else None,
                you_said=spoken.you_said,
            )

        if spoken.outcome == "not_attempted":
            if active.try_no >= 3:
                explicit = self._explicit_feedback(item, card)
                self._finalize_item(
                    db,
                    run,
                    runtime,
                    card,
                    user_id,
                    item,
                    final_rung=3,
                    outcome="not_attempted",
                    response_text=response_text,
                    skip_observation=True,
                )
                return AttemptResult(
                    outcome="ended" if run.stage == "verdict" else "advance",
                    rung=3,
                    credit=0.2,
                    feedback=explicit,
                    you_said=spoken.you_said,
                )
            feedback = self._wrong_feedback(item, card, active.try_no)
            active.try_no += 1
            runtime.active = active
            self._save(run, runtime)
            return AttemptResult(
                outcome="retry",
                rung=active.try_no - 1,
                feedback=feedback,
                you_said=spoken.you_said,
            )

        if active.try_no >= 3:
            explicit = self._explicit_feedback(item, card)
            self._finalize_item(
                db,
                run,
                runtime,
                card,
                user_id,
                item,
                final_rung=3,
                outcome="incorrect",
                response_text=response_text,
                observation_status=spoken.observation_status,
            )
            return AttemptResult(
                outcome="ended" if run.stage == "verdict" else "advance",
                rung=3,
                credit=0.2,
                feedback=explicit,
                you_said=spoken.you_said,
            )

        feedback = self._wrong_feedback(item, card, active.try_no)
        active.try_no += 1
        runtime.active = active
        self._save(run, runtime)
        return AttemptResult(
            outcome="retry",
            rung=active.try_no - 1,
            feedback=feedback,
            you_said=spoken.you_said,
        )

    def pass_spoken_item(self, user_id: int, run_id: int, item_id: int) -> AttemptResult:
        with self._session_factory() as db:
            run, runtime, card = self._load(db, user_id, run_id)
            stage = str(run.stage or "")
            item, _ = self._resolve_item(runtime, item_id, stage)
            if item is None:
                raise NotFound(f"item {item_id} not active in run {run_id}")
            if item_is_scorable(item.item_type):
                raise Conflict("text items require submit_attempt")
            runtime.active = None
            self._advance_after_item(db, run, runtime, card, user_id, item, recorded=False)
            db.commit()
        next_step = self.get_step(user_id, run_id)
        return AttemptResult(outcome="advance", next_step=next_step)

    def _resolve_item(
        self,
        runtime: _RunRuntime,
        item_id: int,
        stage: str,
    ) -> tuple[PracticeQueueItem | None, str]:
        if runtime.active and runtime.active.item_id == item_id:
            q, kind = self._current_queue(runtime, stage)
            for raw in q:
                if int(raw["item_id"]) == item_id:
                    return _queue_item_from_dict(raw), kind
        return None, ""

    def _current_queue(self, runtime: _RunRuntime, stage: str) -> tuple[list[dict[str, Any]], str]:
        if stage == "controlled":
            return runtime.controlled_queue, "controlled"
        if stage == "guided":
            return runtime.guided_queue, "guided"
        return runtime.transfer_queue, "transfer"

    def _queue_index(self, runtime: _RunRuntime, stage: str) -> int:
        if stage == "controlled":
            return runtime.controlled_index
        if stage == "guided":
            return runtime.guided_index
        return runtime.transfer_index

    def _set_queue_index(self, runtime: _RunRuntime, stage: str, value: int) -> None:
        if stage == "controlled":
            runtime.controlled_index = value
        elif stage == "guided":
            runtime.guided_index = value
        else:
            runtime.transfer_index = value

    def _diagnose_step(self, db: Session, user_id: int, run: PracticeRun) -> DiagnoseStep:
        cid = str(run.concept_id or "")
        rows = db.scalars(
            select(Observation)
            .where(
                Observation.user_id == user_id,
                Observation.concept_id == cid,
                Observation.status == "confirmed",
            )
            .order_by(Observation.ts.desc())
            .limit(3),
        ).all()
        evidence = [
            {
                "quote": o.original_text,
                "date": o.ts,
                "kind": o.kind,
                "observation_id": o.id,
            }
            for o in rows
            if o.original_text
        ]
        error_rows = db.scalars(
            select(Observation).where(
                Observation.user_id == user_id,
                Observation.concept_id == cid,
                Observation.kind == "error",
                Observation.status == "confirmed",
            )
        ).all()
        count = len(error_rows)
        msg = None if count else "No mistakes recorded yet"
        return DiagnoseStep(evidence=evidence, error_count=count, message=msg)

    def _has_own_errors(self, db: Session, user_id: int, concept_id: str) -> bool:
        row = db.scalars(
            select(Observation.id)
            .where(
                Observation.user_id == user_id,
                Observation.concept_id == concept_id,
                Observation.kind == "error",
                Observation.status == "confirmed",
                Observation.original_text.is_not(None),
            )
            .limit(1),
        ).first()
        return row is not None

    def _teach_step(self, run: PracticeRun, card: dict[str, Any]) -> TeachStep:
        explain = card.get("explain") or {}
        return TeachStep(
            concept_id=str(run.concept_id),
            card_reviewed=bool(run.card_reviewed),
            sections={
                "explain": explain,
                "contrast": card.get("contrast"),
                "examples": card.get("examples"),
                "common_mistakes": card.get("common_mistakes"),
                "l1_notes": card.get("l1_notes"),
            },
        )

    def _noticing_step(self, db: Session, user_id: int, run: PracticeRun) -> NoticingStep:
        cid = str(run.concept_id or "")
        rows = db.scalars(
            select(Observation)
            .where(
                Observation.user_id == user_id,
                Observation.concept_id == cid,
                Observation.kind == "error",
                Observation.status == "confirmed",
                Observation.original_text.is_not(None),
            )
            .order_by(Observation.ts.desc())
            .limit(3),
        ).all()
        pairs: list[dict[str, str]] = []
        for o in rows:
            pairs.append(
                {
                    "original_text": str(o.original_text or ""),
                    "corrected_text": str(o.corrected_text or o.original_text or ""),
                    "observation_id": str(o.id),
                },
            )
        return NoticingStep(pairs=pairs)

    def _item_step(
        self,
        db: Session,
        run: PracticeRun,
        runtime: _RunRuntime,
        card: dict[str, Any],
        stage: Stage,
    ) -> PracticeStep:
        item = self._next_item_in_stage(run, runtime, stage)
        if item is None:
            return self._enter_next_stage(db, run, runtime, card, stage)

        payload = item.payload
        choices = None
        if item.item_type == "choose":
            choices = [
                {"text": str(o.get("text", ""))}
                for o in (payload.get("options") or [])
                if isinstance(o, dict)
            ]
        spoken = item.item_type in ("speak_guided", "speak_free", "lexicon")
        if runtime.active and runtime.active.item_id == item.item_id:
            try_no = runtime.active.try_no
        else:
            try_no = 1
        runtime.active = _ActiveItem(item_id=item.item_id, try_no=try_no)
        prompt = str(payload.get("prompt") or "")
        if item.item_type == "lexicon":
            lemma = str(payload.get("lemma") or "")
            prompt = f'Say or type one sentence that contains "{lemma}".'
        instructions = payload.get("instructions")
        instructions_str = str(instructions).strip() if instructions is not None else ""
        incorrect = payload.get("incorrect_sentence")
        incorrect_str = str(incorrect).strip() if incorrect is not None else ""
        return ItemStep(
            item_id=item.item_id,
            item_type=item.item_type,
            scaffold=item.scaffold,
            spoken=spoken,
            prompt=prompt,
            instructions=instructions_str or None,
            incorrect_sentence=incorrect_str or None,
            choices=choices,
            stage=stage,
        )

    def _next_item_in_stage(
        self,
        run: PracticeRun,
        runtime: _RunRuntime,
        stage: str,
    ) -> PracticeQueueItem | None:
        queue, _ = self._current_queue(runtime, stage)
        idx = self._queue_index(runtime, stage)
        if idx < len(queue):
            return _queue_item_from_dict(queue[idx])
        if runtime.stage_requeue and stage == str(run.stage):
            for rq in runtime.stage_requeue:
                queue.append(rq)
            runtime.stage_requeue.clear()
            if idx < len(queue):
                return _queue_item_from_dict(queue[idx])
        return None

    def _enter_next_stage(
        self,
        db: Session,
        run: PracticeRun,
        runtime: _RunRuntime,
        card: dict[str, Any],
        from_stage: str,
    ) -> PracticeStep:
        runtime.stage_requeue.clear()
        runtime.requeued_item_ids.clear()
        runtime.active = None
        if run.lexicon_item_id is not None:
            step = self._finish_lexicon_verdict(run, runtime)
            self._release_asr_b_sync()
            return step
        if from_stage == "controlled":
            run.stage = "guided"
            self._preacquire_asr_b_sync(runtime)
            self._save(run, runtime)
            return self._item_step(db, run, runtime, card, "guided")
        if from_stage == "guided":
            run.stage = "transfer"
            return self._item_step(db, run, runtime, card, "transfer")
        if from_stage == "transfer":
            step = self._finish_verdict(run, runtime, card)
            self._release_asr_b_sync()
            return step
        raise PracticeEngineError(f"cannot leave stage {from_stage}")

    def _submit_lexicon_attempt(
        self,
        db: Session,
        run: PracticeRun,
        runtime: _RunRuntime,
        user_id: int,
        item: PracticeQueueItem,
        answer: str,
        *,
        you_said: str | None = None,
    ) -> AttemptResult:
        lemma = str(item.payload.get("lemma") or "")
        correct = score_lexicon_answer(item.payload, answer)
        if correct:
            rating = outcome_to_rating(correct=True, hinted=runtime.lexicon_hint_shown)
            self._complete_lexicon_review(db, run, runtime, user_id, rating)
            verdict = self._verdict_step(run, runtime)
            return AttemptResult(outcome="correct", next_step=verdict, you_said=you_said)
        if not runtime.lexicon_hint_shown:
            runtime.lexicon_hint_shown = True
            runtime.active = _ActiveItem(item_id=item.item_id, try_no=2)
            self._save(run, runtime)
            return AttemptResult(
                outcome="retry",
                rung=1,
                feedback=AttemptFeedback(
                    kind="hint",
                    text=f'Use the word "{lemma}" in your sentence.',
                ),
                you_said=you_said,
            )
        rating = outcome_to_rating(correct=False, hinted=True)
        self._complete_lexicon_review(db, run, runtime, user_id, rating)
        verdict = self._verdict_step(run, runtime)
        return AttemptResult(
            outcome="ended",
            rung=2,
            feedback=AttemptFeedback(
                kind="explicit",
                text=f'Your sentence should include "{lemma}".',
            ),
            you_said=you_said,
            next_step=verdict,
        )

    def _complete_lexicon_review(
        self,
        db: Session,
        run: PracticeRun,
        runtime: _RunRuntime,
        user_id: int,
        rating: VocabRating,
    ) -> None:
        lex_id = int(run.lexicon_item_id or 0)
        if lex_id:
            self._learner.record_lexicon_review(user_id, lex_id, rating)
        runtime.active = None
        self._finish_lexicon_verdict(run, runtime, rating=rating)
        _ = db

    def _finish_lexicon_verdict(
        self,
        run: PracticeRun,
        runtime: _RunRuntime,
        *,
        rating: VocabRating | None = None,
    ) -> VerdictStep:
        if rating is None:
            rating = VocabRating.AGAIN
        improving = rating in (VocabRating.GOOD, VocabRating.HARD)
        verdict: Literal["improving", "needs_more"] = (
            "improving" if improving else "needs_more"
        )
        run.stage = "verdict"
        run.verdict = verdict
        run.ended_at = _iso_now(self._clock)
        run.verdict_json = json.dumps({"lexicon": True, "rating": rating.value})
        self._save(run, runtime)
        return VerdictStep(
            verdict=verdict,
            mean_credit=1.0 if improving else 0.0,
            evidence=[f"lexicon review: {rating.value}"],
        )

    def _wrong_feedback(
        self,
        item: PracticeQueueItem,
        card: dict[str, Any],
        rung: int,
    ) -> AttemptFeedback:
        ladder = card.get("ladder") or {}
        prompts = ladder.get("prompt") or {}
        if rung == 1:
            text = str(prompts.get(item.item_type) or prompts.get("choose") or "Check your answer.")
            return AttemptFeedback(kind="prompt", text=text)
        if rung == 2:
            if item.item_type == "speak_free":
                text = str(prompts.get("speak_free") or "Say a bit more about the topic.")
                return AttemptFeedback(kind="prompt", text=text)
            hint = str(item.payload.get("hint") or "").strip()
            if hint:
                return AttemptFeedback(kind="hint", text=hint)
            text = str(
                prompts.get(item.item_type) or prompts.get("choose") or "Check your answer.",
            )
            return AttemptFeedback(kind="hint", text=text)
        return AttemptFeedback(kind="explicit", text="")

    def _explicit_feedback(
        self,
        item: PracticeQueueItem,
        card: dict[str, Any],
    ) -> AttemptFeedback:
        answer = correct_answer_text(item.payload) or ""
        why = ""
        if item.item_type == "error_spot":
            cat = item.payload.get("error_category")
            for ex in (card.get("examples") or {}).get("incorrect") or []:
                inc = item.payload.get("incorrect_sentence")
                if isinstance(ex, dict) and ex.get("text") == inc:
                    why = str(ex.get("why") or "")
                    break
            if not why:
                why = str(cat or "")
        else:
            why = str((card.get("explain") or {}).get("what") or "")
        text = f"{answer} — {why}".strip(" —")
        when = None
        return AttemptFeedback(kind="explicit", text=text, when_excerpt=when)

    def _finalize_item(
        self,
        db: Session,
        run: PracticeRun,
        runtime: _RunRuntime,
        card: dict[str, Any],
        user_id: int,
        item: PracticeQueueItem,
        *,
        final_rung: int,
        outcome: str,
        response_text: str,
        observation_status: Literal["confirmed", "suspected"] = "confirmed",
        skip_observation: bool = False,
    ) -> None:
        credit = {1: 1.0, 2: 0.6, 3: 0.2}[final_rung]
        runtime.credits.append(credit)
        quote = response_text or correct_answer_text(item.payload)
        self._learner.record_item_outcome(
            user_id,
            int(run.id),
            PracticeItemRef(item_id=item.item_id),
            final_rung=final_rung,
            outcome=outcome,
            scaffold=item.scaffold,
            card_version=str(run.card_version or "1"),
            quote=quote,
            try_no=final_rung,
            response_text=response_text,
            observation_status=observation_status,
            skip_observation=skip_observation,
        )
        if final_rung == 3:
            runtime.consecutive_rung3_fails += 1
            if item.item_id not in runtime.requeued_item_ids:
                pending = any(r["item_id"] == item.item_id for r in runtime.stage_requeue)
                if not pending:
                    runtime.stage_requeue.append(_queue_item_to_dict(item))
                runtime.requeued_item_ids.append(item.item_id)
        else:
            runtime.consecutive_rung3_fails = 0
            if item.item_type in ("speak_guided", "speak_free") and outcome == "correct":
                runtime.spoken_success_rung12 = True

        cfg = load_mastery_yaml().practice
        if runtime.consecutive_rung3_fails >= cfg.consecutive_rung3_fails:
            self._finish_verdict(run, runtime, card, forced_needs_more=True)
            runtime.active = None
            self._save(run, runtime)
            return

        if str(run.stage) == "controlled":
            self._apply_controlled_adaptation(run, runtime, card, cfg)

        runtime.active = None
        self._advance_after_item(
            db,
            run,
            runtime,
            card,
            user_id,
            item,
            recorded=True,
        )

    def _apply_controlled_adaptation(
        self,
        run: PracticeRun,
        runtime: _RunRuntime,
        card: dict[str, Any],
        cfg: Any,
    ) -> None:
        window = runtime.credits[-cfg.rolling_window :]
        if len(window) < cfg.rolling_window:
            return
        accuracy = sum(window) / len(window)
        next_idx = runtime.controlled_index + 1
        if accuracy >= cfg.raise_accuracy:
            upcoming = runtime.controlled_queue[next_idx:]
            filtered = [q for q in upcoming if str(q.get("scaffold")) != "S3"]
            runtime.controlled_queue = runtime.controlled_queue[:next_idx] + filtered
            _append_stage_log(
                run,
                {"event": "adaptation_raise", "accuracy": accuracy, "skipped_s3": True},
            )
        elif accuracy <= cfg.drop_accuracy:
            extras = pick_extra_s3_items(card, count=2)
            upcoming = list(runtime.controlled_queue[next_idx:])
            for extra in extras:
                if len(upcoming) >= cfg.queue_cap:
                    break
                upcoming.append(_queue_item_to_dict(extra))
            runtime.controlled_queue = runtime.controlled_queue[:next_idx] + upcoming
            runtime.show_when_excerpt = True
            _append_stage_log(run, {"event": "adaptation_drop", "accuracy": accuracy})

    def _advance_after_item(
        self,
        db: Session,
        run: PracticeRun,
        runtime: _RunRuntime,
        card: dict[str, Any],
        user_id: int,
        item: PracticeQueueItem,
        *,
        recorded: bool,
    ) -> None:
        stage = str(run.stage or "")
        idx = self._queue_index(runtime, stage) + 1
        self._set_queue_index(runtime, stage, idx)
        self._save(run, runtime)
        if self._next_item_in_stage(run, runtime, stage) is None and not runtime.stage_requeue:
            self._enter_next_stage(db, run, runtime, card, stage)

    def _pass_spoken_active(
        self,
        db: Session,
        run: PracticeRun,
        runtime: _RunRuntime,
        card: dict[str, Any],
        user_id: int,
    ) -> PracticeStep | None:
        item = self._next_item_in_stage(run, runtime, str(run.stage))
        if item is None:
            return self._enter_next_stage(db, run, runtime, card, str(run.stage))
        if not item_is_scorable(item.item_type):
            return self._item_step(db, run, runtime, card, str(run.stage))  # type: ignore[arg-type]
        return None

    def _finish_verdict(
        self,
        run: PracticeRun,
        runtime: _RunRuntime,
        card: dict[str, Any],
        *,
        forced_needs_more: bool = False,
    ) -> VerdictStep:
        cfg = load_mastery_yaml().thresholds
        credits = runtime.credits
        mean_credit = sum(credits) / len(credits) if credits else 0.0
        improving = (
            not forced_needs_more
            and mean_credit >= cfg.needs_practice_mean
            and runtime.spoken_success_rung12
        )
        verdict: Literal["improving", "needs_more"] = (
            "improving" if improving else "needs_more"
        )
        run.stage = "verdict"
        run.verdict = verdict
        run.ended_at = _iso_now(self._clock)
        run.verdict_json = json.dumps(
            {"mean_credit": mean_credit, "spoken_success_rung12": runtime.spoken_success_rung12},
        )
        self._save(run, runtime)
        if run.concept_id:
            self._learner.recompute(int(run.user_id), [str(run.concept_id)])
        evidence = [
            f"mean item credit {mean_credit:.2f}",
            "spoken success at rung 1–2" if runtime.spoken_success_rung12 else "no spoken success",
        ]
        return VerdictStep(verdict=verdict, mean_credit=mean_credit, evidence=evidence)

    def _verdict_step(self, run: PracticeRun, runtime: _RunRuntime) -> VerdictStep:
        payload = json.loads(run.verdict_json or "{}")
        mean_credit = float(payload.get("mean_credit", 0.0))
        spoken = bool(payload.get("spoken_success_rung12"))
        improving = run.verdict == "improving"
        return VerdictStep(
            verdict="improving" if improving else "needs_more",
            mean_credit=mean_credit,
            evidence=[
                f"mean item credit {mean_credit:.2f}",
                "spoken success at rung 1–2" if spoken else "no spoken success",
            ],
        )