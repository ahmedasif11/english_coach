"""Stage 11: Review builder and persistence."""

from __future__ import annotations

import asyncio
import json
import logging
import re
from collections.abc import Awaitable, Callable
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any

import yaml
from pydantic import BaseModel, Field, ValidationError, field_validator
from sqlalchemy import select
from sqlalchemy.orm import Session, sessionmaker

from backend.analysis.correct_use import load_p2_card
from backend.analysis.fluency import median_metric, parse_fluency_metrics
from backend.analysis.gec_diff import GEC_CATEGORY_IDS
from backend.analysis.grammar import derive_edits_for_correction, load_grammar_runtime
from backend.analysis.scenario_goals import (
    resolve_scenario_goals,
    unmet_scenario_goals,
)
from backend.analysis.vocab import vocab_new_word_count
from backend.conversation.scenarios import ScenarioPack, lookup_scenario
from backend.core.config import Settings
from backend.core.errors import (
    ConfigError,
    ModelUnavailable,
    ProviderTimeout,
    ProviderUnavailable,
)
from backend.learner.schemas import ScenarioResultInput
from backend.learner.service import LearnerService
from backend.planner.planner import mark_plan_stale, utc_plan_date
from backend.providers.base import LLMOptions, Msg
from backend.storage.models import Concept, Job, Observation, Review, ScenarioResult, Turn
from backend.storage.models import Session as SessionRow

_LOG = logging.getLogger(__name__)
_STAGE_10B_SKIP_ELAPSED_S = 540.0
CorrectSentenceFn = Callable[[str], Awaitable[str]]
_REPO_ROOT = Path(__file__).resolve().parents[2]
_DEFAULT_CATEGORIES = _REPO_ROOT / "content" / "review" / "categories.yaml"
_DEFAULT_REVIEW_PROMPT = _REPO_ROOT / "content" / "prompts" / "review.yaml"
_SCENARIO_GOALS_SKIP_ELAPSED_S = 570.0
_SCENARIO_GOALS_CALL_TIMEOUT_S = 20.0
_DEFAULT_SCENARIO_GOALS_PROMPT = _REPO_ROOT / "content" / "prompts" / "scenario_goals.yaml"


class ReviewCategoryEntry(BaseModel):
    label: str
    why: str
    impact: float = Field(gt=0.0, le=1.0)
    learnability: float = Field(gt=0.0, le=1.0)


class ReviewCategoriesBundle(BaseModel):
    version: str
    reviewed_by_owner: bool = False
    categories: dict[str, ReviewCategoryEntry]


class ScenarioGoalsPromptBundle(BaseModel):
    version: str
    goals_user: str

    @field_validator("goals_user")
    @classmethod
    def must_contain_blocks(cls, v: str) -> str:
        if "{goals_block}" not in v or "{turns_block}" not in v:
            msg = "scenario goals prompt must contain {goals_block} and {turns_block}"
            raise ValueError(msg)
        return v


class ReviewPromptBundle(BaseModel):
    version: str
    summary_user: str

    @field_validator("summary_user")
    @classmethod
    def must_contain_facts(cls, v: str) -> str:
        if "{facts_json}" not in v:
            msg = "review summary_user must contain {facts_json}"
            raise ValueError(msg)
        return v


def default_review_categories_path() -> Path:
    return _DEFAULT_CATEGORIES


def default_review_prompts_path() -> Path:
    return _DEFAULT_REVIEW_PROMPT


def load_review_categories(path: Path | None = None) -> ReviewCategoriesBundle:
    resolved = path or default_review_categories_path()
    if not resolved.is_file():
        raise ConfigError(f"review categories not found: {resolved}")
    with resolved.open(encoding="utf-8") as fh:
        raw = yaml.safe_load(fh) or {}
    try:
        bundle = ReviewCategoriesBundle.model_validate(raw)
    except ValidationError as exc:
        raise ConfigError(f"invalid review categories: {exc}") from exc
    missing = GEC_CATEGORY_IDS - set(bundle.categories.keys())
    extra = set(bundle.categories.keys()) - GEC_CATEGORY_IDS
    if missing or extra:
        raise ConfigError(
            f"review categories must match GEC taxonomy; missing={missing!r} extra={extra!r}"
        )
    return bundle


def default_scenario_goals_prompts_path() -> Path:
    return _DEFAULT_SCENARIO_GOALS_PROMPT


def load_scenario_goals_prompts(path: Path | None = None) -> ScenarioGoalsPromptBundle:
    resolved = path or default_scenario_goals_prompts_path()
    if not resolved.is_file():
        raise ConfigError(f"scenario goals prompts not found: {resolved}")
    with resolved.open(encoding="utf-8") as fh:
        raw = yaml.safe_load(fh) or {}
    try:
        return ScenarioGoalsPromptBundle.model_validate(raw)
    except ValidationError as exc:
        raise ConfigError(f"invalid scenario goals prompts: {exc}") from exc


def load_review_prompts(path: Path | None = None) -> ReviewPromptBundle:
    resolved = path or default_review_prompts_path()
    if not resolved.is_file():
        raise ConfigError(f"review prompts not found: {resolved}")
    with resolved.open(encoding="utf-8") as fh:
        raw = yaml.safe_load(fh) or {}
    try:
        return ReviewPromptBundle.model_validate(raw)
    except ValidationError as exc:
        raise ConfigError(f"invalid review prompts: {exc}") from exc


def _parse_ts(ts: str | None) -> datetime | None:
    if not ts:
        return None
    text = ts.replace("Z", "+00:00")
    try:
        return datetime.fromisoformat(text)
    except ValueError:
        return None


def _parse_detail(raw: str | None) -> dict[str, Any]:
    if not raw:
        return {}
    data = json.loads(raw)
    return data if isinstance(data, dict) else {}


def _digits_in_text(text: str) -> list[str]:
    return re.findall(r"\d+", text)


def _digit_set_in_facts(facts_json: str) -> set[str]:
    return set(_digits_in_text(facts_json))


def _sentence_count(text: str) -> int:
    parts = re.split(r"[.!?]+", text.strip())
    return len([p for p in parts if p.strip()])


def _summary_valid(text: str, facts_json: str) -> bool:
    if not text or len(text) > 400:
        return False
    if _sentence_count(text) > 3:
        return False
    if '"' in text:
        return False
    allowed = _digit_set_in_facts(facts_json)
    return all(seq in allowed for seq in _digits_in_text(text))


def _job_elapsed_seconds(
    session_factory: sessionmaker[Session],
    job_id: int | None,
    clock: Any,
) -> float:
    if job_id is None:
        return 0.0
    with session_factory() as db:
        job = db.get(Job, job_id)
        if job is None or not job.started_at:
            return 0.0
        started = _parse_ts(job.started_at)
    if started is None:
        return 0.0
    now = clock.now()
    if started.tzinfo is None and now.tzinfo is not None:
        started = started.replace(tzinfo=now.tzinfo)
    elif started.tzinfo is not None and now.tzinfo is None:
        now = now.replace(tzinfo=started.tzinfo)
    return max(0.0, (now - started).total_seconds())


async def _apply_stage_10b(
    focus: list[dict[str, Any]],
    *,
    session_factory: sessionmaker[Session],
    job_id: int | None,
    clock: Any,
    correct_sentence: CorrectSentenceFn | None,
) -> None:
    skip_guard = _job_elapsed_seconds(session_factory, job_id, clock) > _STAGE_10B_SKIP_ELAPSED_S
    corrector_calls = 0
    max_corrector_calls = 3
    for item in focus:
        concept_id = str(item.get("concept_id") or "")
        examples = item.get("examples") or []
        obs_id = examples[0].get("observation_id") if examples else None
        if load_p2_card(concept_id) is None:
            item["practise"] = None
            item["personal_item"] = False
            continue
        if obs_id is None:
            item["practise"] = None
            item["personal_item"] = False
            continue
        item["practise"] = {"concept_id": concept_id, "observation_id": int(obs_id)}
        item["personal_item"] = False
        if skip_guard or correct_sentence is None:
            continue
        if corrector_calls >= max_corrector_calls:
            continue
        corrected_text = examples[0].get("corrected") if examples else None
        if not isinstance(corrected_text, str) or not corrected_text.strip():
            continue
        corrector_calls += 1
        try:
            result = await correct_sentence(corrected_text)
        except Exception:
            _LOG.warning(
                "review stage 10b corrector failed concept_id=%s",
                concept_id,
                exc_info=True,
            )
            continue
        if not isinstance(result, str) or not result.strip():
            continue
        item["personal_item"] = len(derive_edits_for_correction(corrected_text, result)) == 0


def _template_summary(focus_labels: list[str], positives_texts: list[str]) -> str:
    pos = positives_texts[0] if positives_texts else "You spoke today."
    focus = focus_labels[0] if focus_labels else "grammar patterns"
    return f"{pos} Keep practicing {focus} in your next session."


def _recurrence_boost(
    session_factory: sessionmaker[Session],
    *,
    user_id: int,
    category_id: str,
    session_started: datetime,
    current_session_id: int,
) -> float:
    window_start = session_started - timedelta(days=14)
    with session_factory() as db:
        others = db.scalars(
            select(SessionRow).where(
                SessionRow.user_id == user_id,
                SessionRow.status == "analyzed",
                SessionRow.id != current_session_id,
            )
        ).all()
    count = 0
    for s in others:
        started = _parse_ts(s.started_at)
        if started is None or started >= session_started or started < window_start:
            continue
        with session_factory() as db:
            rows = db.scalars(
                select(Observation).where(
                    Observation.session_id == s.id,
                    Observation.status == "confirmed",
                    Observation.kind == "error",
                )
            ).all()
            if any(_parse_detail(r.detail_json).get("category_id") == category_id for r in rows):
                count += 1
    return 1.0 + 0.25 * min(4, count)


def _build_positives(
    *,
    stage4: dict[str, Any],
    stage6: dict[str, Any],
    stage7: dict[str, Any],
    stage8: dict[str, Any],
    fluency_baseline: dict[str, Any] | None,
    session_factory: sessionmaker[Session],
    session_id: int,
    words: int,
) -> list[dict[str, Any]]:
    out: list[dict[str, Any]] = []
    metrics = (stage7.get("metrics") or {}) if isinstance(stage7, dict) else {}

    if stage4.get("gec") != "skipped":
        findings = list(stage6.get("findings") or [])
        finding_keys = {(int(f["turn_id"]), int(f["sent_idx"])) for f in findings}
        clean = 0
        for sent in stage4.get("sentences") or []:
            if sent.get("skip_reason"):
                continue
            key = (int(sent["turn_id"]), int(sent["sent_idx"]))
            if key not in finding_keys and int(sent.get("n_valid_samples") or 0) > 0:
                clean += 1
        if clean > 0:
            noun = "sentence" if clean == 1 else "sentences"
            out.append(
                {
                    "kind": "clean_sentences",
                    "value": clean,
                    "text": f"You had {clean} {noun} with no grammar flags.",
                }
            )

    longest = int(metrics.get("longest_run") or 0)
    if longest >= 5:
        out.append(
            {
                "kind": "longest_run",
                "value": longest,
                "text": f"Your longest fluent run was {longest} words.",
            }
        )

    nw = vocab_new_word_count(stage8 if isinstance(stage8, dict) else {})
    if nw > 0:
        word_noun = "new word" if nw == 1 else "new words"
        out.append(
            {
                "kind": "new_words",
                "value": nw,
                "text": f"You used {nw} {word_noun} today.",
            }
        )

    base = fluency_baseline or {}
    improved = False

    def _better_up(key: str) -> bool:
        cur = metrics.get(key)
        med = base.get(key)
        if not isinstance(cur, (int, float)) or not isinstance(med, (int, float)) or med == 0:
            return False
        return cur >= med * 1.1

    def _better_down(key: str) -> bool:
        cur = metrics.get(key)
        med = base.get(key)
        if not isinstance(cur, (int, float)) or not isinstance(med, (int, float)) or med == 0:
            return False
        return cur <= med * 0.9

    if _better_up("speech_rate_wpm") or _better_up("mean_length_of_run"):
        improved = True
    if _better_down("fillers_per_100w") or _better_down("pauses_per_min"):
        improved = True
    if improved:
        out.append(
            {
                "kind": "fluency_trend",
                "value": 1,
                "text": "Your fluency looks better than your recent baseline.",
            }
        )

    if words >= 100:
        with session_factory() as db:
            cur = db.get(SessionRow, session_id)
            if cur and cur.started_at:
                prev = db.scalars(
                    select(SessionRow)
                    .where(
                        SessionRow.status == "analyzed",
                        SessionRow.id != session_id,
                        SessionRow.started_at < cur.started_at,
                    )
                    .order_by(SessionRow.started_at.desc())
                    .limit(1)
                ).first()
                if prev:
                    prev_cats: set[str] = set()
                    cur_cats: set[str] = set()
                    for sid, target in ((prev.id, prev_cats), (session_id, cur_cats)):
                        obs_rows = db.scalars(
                            select(Observation).where(
                                Observation.session_id == sid,
                                Observation.status == "confirmed",
                                Observation.kind == "error",
                            )
                        ).all()
                        for o in obs_rows:
                            cat = _parse_detail(o.detail_json).get("category_id")
                            if isinstance(cat, str):
                                target.add(cat)
                    cleared = prev_cats - cur_cats
                    if cleared:
                        out.append(
                            {
                                "kind": "cleared_categories",
                                "value": len(cleared),
                                "text": "Some past focus areas did not show up today.",
                            }
                        )

    if not out:
        word_noun = "word" if words == 1 else "words"
        out.append(
            {
                "kind": "words",
                "value": words,
                "text": f"You spoke {words} {word_noun} in this session.",
            }
        )
    return out


def _scenario_goals_review_rows_from_db(
    pack: ScenarioPack,
    rows: list[ScenarioResult],
) -> list[dict[str, Any]]:
    by_goal = {r.goal_id: r for r in rows}
    out: list[dict[str, Any]] = []
    for goal in pack.goals:
        row = by_goal.get(goal.id)
        if row is None:
            out.append({"id": goal.id, "met": False, "quote": None})
        else:
            out.append(
                {
                    "id": goal.id,
                    "met": bool(row.met),
                    "quote": row.quote,
                }
            )
    return out


def _scenario_goals_job_elapsed_seconds(job_started_at: str | None, clock: Any) -> float | None:
    if not job_started_at:
        return None
    started = _parse_ts(job_started_at)
    if started is None:
        return None
    now = clock.now()
    if started.tzinfo is None and now.tzinfo is not None:
        started = started.replace(tzinfo=now.tzinfo)
    elif started.tzinfo is not None and now.tzinfo is None:
        now = now.replace(tzinfo=started.tzinfo)
    return max(0.0, (now - started).total_seconds())


def _build_scenario_goals_user_message(
    pack: ScenarioPack,
    turns: list[Turn],
    template: str,
) -> str:
    goals_block = "\n".join(f"- {g.id}: {g.text}" for g in pack.goals)
    turn_lines = [
        f"{int(t.idx)}: {t.text_display}"
        for t in turns
        if t.text_display
    ]
    turns_block = "\n".join(turn_lines) if turn_lines else "(none)"
    return template.replace("{goals_block}", goals_block).replace("{turns_block}", turns_block)


async def _scenario_goals_llm_proposals(
    *,
    pack: ScenarioPack,
    turns: list[Turn],
    prompts: ScenarioGoalsPromptBundle,
    handle: Any,
    settings: Settings,
) -> list[dict[str, Any]]:
    runtime = load_grammar_runtime(grammar_seeds=settings.grammar.seeds)
    llm = handle.provider
    user_content = _build_scenario_goals_user_message(pack, turns, prompts.goals_user)
    schema = {
        "type": "object",
        "properties": {
            "goals": {
                "type": "array",
                "items": {
                    "type": "object",
                    "properties": {
                        "id": {"type": "string"},
                        "quote": {"type": "string"},
                    },
                    "required": ["id"],
                },
            },
        },
        "required": ["goals"],
    }
    schema_for_provider = schema if runtime.capabilities.structured_output else None
    opts = LLMOptions(
        temperature=0.0,
        max_tokens=400,
        extra=dict(runtime.llm_extra),
    )

    async def _chat() -> str:
        raw = await llm.chat(
            [Msg(role="user", content=user_content)],
            schema=schema_for_provider,
            stream=False,
            options=opts,
        )
        return str(raw)

    try:
        raw = await asyncio.wait_for(_chat(), timeout=_SCENARIO_GOALS_CALL_TIMEOUT_S)
    except (TimeoutError, ModelUnavailable, ProviderTimeout, ProviderUnavailable):
        return []
    try:
        data = json.loads(raw)
    except json.JSONDecodeError:
        return []
    if not isinstance(data, dict):
        return []
    goals = data.get("goals")
    if not isinstance(goals, list):
        return []
    return [g for g in goals if isinstance(g, dict)]


def _upsert_review_sync(
    session_factory: sessionmaker[Session],
    *,
    session_id: int,
    content: dict[str, Any],
    generated_at: str,
    prompt_version: str,
    model_name: str | None,
    fluency_metrics: dict[str, Any],
    vocab_checkpoint: dict[str, Any],
) -> None:
    with session_factory() as db:
        existing = db.scalars(select(Review).where(Review.session_id == session_id)).first()
        metrics = {
            "fluency": fluency_metrics,
            "vocab": {
                "distinct_words": vocab_checkpoint.get("distinct_words", 0),
                "new_words": vocab_new_word_count(vocab_checkpoint),
            },
        }
        sess = db.get(SessionRow, session_id)
        user_id: int | None = None
        if sess is not None:
            sess.metrics_json = json.dumps(metrics, separators=(",", ":"))
            sess.status = "analyzed"
            user_id = int(sess.user_id)
        payload = json.dumps(content, separators=(",", ":"))
        if existing:
            existing.content_json = payload
            existing.generated_at = generated_at
            existing.prompt_version = prompt_version
            existing.model_name = model_name
        else:
            if sess is None:
                msg = f"session not found: {session_id}"
                raise RuntimeError(msg)
            db.add(
                Review(
                    user_id=int(sess.user_id),
                    session_id=session_id,
                    content_json=payload,
                    generated_at=generated_at,
                    prompt_version=prompt_version,
                    model_name=model_name,
                )
            )
        db.commit()
    if user_id is not None:
        mark_plan_stale(session_factory, user_id, utc_plan_date(datetime.now(UTC)))


async def run_review_stage(
    ctx: Any,
    *,
    session_factory: sessionmaker[Session],
    model_manager: Any,
    settings: Settings,
    categories: ReviewCategoriesBundle,
    prompts: ReviewPromptBundle,
    session_id: int,
    stage1: dict[str, Any],
    stage3: dict[str, Any],
    stage4: dict[str, Any],
    stage6: dict[str, Any],
    stage7: dict[str, Any],
    stage8: dict[str, Any],
    clock: Any,
    correct_sentence: CorrectSentenceFn | None = None,
    learner: LearnerService | None = None,
    job_started_at: str | None = None,
    scenario_goals_prompts: ScenarioGoalsPromptBundle | None = None,
) -> dict[str, Any]:
    with session_factory() as db:
        session_row = db.get(SessionRow, session_id)
        if session_row is None:
            from backend.core.errors import NotFound

            raise NotFound(f"session not found: {session_id}")
        turns = db.scalars(
            select(Turn)
            .where(Turn.session_id == session_id, Turn.speaker == "learner")
            .order_by(Turn.idx)
        ).all()
        turn_by_id = {int(t.id): t for t in turns}
        concepts = {c.id: c for c in db.scalars(select(Concept)).all()}
        obs_rows = db.scalars(
            select(Observation).where(
                Observation.session_id == session_id,
                Observation.kind == "error",
            )
        ).all()

    metrics = stage7.get("metrics") or {}
    words = int(metrics.get("words") or 0)
    learner_turns = int(metrics.get("learner_turns") or 0)
    duration_ms = 0
    if session_row.started_at and session_row.ended_at:
        a = _parse_ts(session_row.started_at)
        b = _parse_ts(session_row.ended_at)
        if a and b:
            duration_ms = int((b - a).total_seconds() * 1000)

    confirmed = [o for o in obs_rows if o.status == "confirmed"]
    suspected_count = sum(1 for o in obs_rows if o.status == "suspected")

    by_cat: dict[str, list[Observation]] = {}
    for o in confirmed:
        cat = _parse_detail(o.detail_json).get("category_id")
        if isinstance(cat, str):
            by_cat.setdefault(cat, []).append(o)

    max_count = max((len(v) for v in by_cat.values()), default=0)
    started = _parse_ts(session_row.started_at) or clock.now()
    ranked: list[tuple[float, int, str, list[Observation]]] = []
    for cat_id, group in by_cat.items():
        meta = categories.categories.get(cat_id)
        if meta is None:
            continue
        count = len(group)
        freq_norm = count / max_count if max_count else 0.0
        boost = _recurrence_boost(
            session_factory,
            user_id=int(session_row.user_id),
            category_id=cat_id,
            session_started=started,
            current_session_id=session_id,
        )
        priority = freq_norm * meta.impact * meta.learnability * boost * 1.0
        ranked.append((priority, count, cat_id, group))
    ranked.sort(key=lambda x: (-x[0], -x[1], x[2]))

    focus: list[dict[str, Any]] = []
    also: list[dict[str, Any]] = []
    for rank_i, (priority, count, cat_id, group) in enumerate(ranked):
        meta = categories.categories[cat_id]
        concept_ids = {o.concept_id for o in group if o.concept_id}
        concept_id = next(iter(concept_ids), "gram.other.general")
        concept_title = concepts.get(concept_id).title if concept_id in concepts else concept_id
        def _obs_sort_key(o: Observation) -> tuple[float, int]:
            turn = turn_by_id.get(int(o.turn_id or 0))
            idx = int(turn.idx) if turn is not None else 0
            return (-(o.confidence or 0.0), idx)

        sorted_obs = sorted(group, key=_obs_sort_key)
        examples: list[dict[str, Any]] = []
        for o in sorted_obs[:2]:
            turn = turn_by_id.get(int(o.turn_id or 0))
            det = _parse_detail(o.detail_json)
            examples.append(
                {
                    "observation_id": o.id,
                    "turn_id": o.turn_id,
                    "turn_idx": turn.idx if turn else 0,
                    "turn_text": turn.text_display if turn else "",
                    "start": o.span_start,
                    "end": o.span_end,
                    "sentence": o.original_text,
                    "corrected": o.corrected_text,
                    "original": det.get("original"),
                    "replacement": det.get("replacement"),
                    "audio": False,
                }
            )
        item = {
            "rank": rank_i + 1,
            "category_id": cat_id,
            "concept_id": concept_id,
            "concept_title": concept_title,
            "label": meta.label,
            "why": meta.why,
            "count": count,
            "priority": round(priority, 4),
            "examples": examples,
        }
        if rank_i < 3:
            focus.append(item)
        else:
            also.append(
                {
                    "category_id": cat_id,
                    "label": meta.label,
                    "count": count,
                    "priority": item["priority"],
                }
            )

    await _apply_stage_10b(
        focus,
        session_factory=session_factory,
        job_id=getattr(ctx, "job_id", None),
        clock=clock,
        correct_sentence=correct_sentence,
    )

    baseline_flu: list[dict[str, Any]] = []
    with session_factory() as db:
        earlier = db.scalars(
            select(SessionRow)
            .where(
                SessionRow.status == "analyzed",
                SessionRow.id != session_id,
                SessionRow.started_at.is_not(None),
                SessionRow.started_at < (session_row.started_at or ""),
            )
            .order_by(SessionRow.started_at.desc())
            .limit(5)
        ).all()
        for s in earlier:
            flu = parse_fluency_metrics(s.metrics_json)
            if flu:
                baseline_flu.append(flu)

    baseline_block: dict[str, Any] = {
        "this": metrics,
        "baseline": {
            "speech_rate_wpm": median_metric(baseline_flu, "speech_rate_wpm"),
            "articulation_rate_wpm": median_metric(baseline_flu, "articulation_rate_wpm"),
            "pauses_per_min": median_metric(baseline_flu, "pauses_per_min"),
            "mean_pause_ms": median_metric(baseline_flu, "mean_pause_ms"),
            "mean_length_of_run": median_metric(baseline_flu, "mean_length_of_run"),
            "longest_run": median_metric(baseline_flu, "longest_run"),
            "fillers_per_100w": median_metric(baseline_flu, "fillers_per_100w"),
            "repetitions_per_100w": median_metric(baseline_flu, "repetitions_per_100w"),
            "mtld": median_metric(baseline_flu, "mtld"),
        },
        "baseline_sessions": len(baseline_flu),
    }

    positives = _build_positives(
        stage4=stage4,
        stage6=stage6,
        stage7=stage7,
        stage8=stage8,
        fluency_baseline=baseline_block["baseline"],
        session_factory=session_factory,
        session_id=session_id,
        words=words,
    )

    notices: list[str] = []
    if stage4.get("gec") == "skipped":
        notices.append("grammar_skipped")
    elif stage4.get("gec") == "partial":
        notices.append("grammar_partial")
    if any(bool(t.get("reduced_confidence")) for t in (stage3.get("turns") or [])):
        notices.append("reduced_precision")
    if learner_turns == 0:
        notices.append("no_learner_speech")

    minutes = round(duration_ms / 60_000.0, 1) if duration_ms else 0.0
    facts = {
        "words": words,
        "minutes": minutes,
        "positives": [p["text"] for p in positives],
        "focus": [{"label": f["label"], "count": f["count"]} for f in focus],
        "new_words": vocab_new_word_count(stage8),
    }
    facts_json = json.dumps(facts, separators=(",", ":"))

    summary_text = _template_summary(
        [f["label"] for f in focus],
        [p["text"] for p in positives],
    )
    summary_source = "template"
    model_name: str | None = None
    analysis_handle: Any = None
    mm = model_manager

    if learner_turns > 0:
        runtime = load_grammar_runtime(grammar_seeds=settings.grammar.seeds)
        try:
            try:
                analysis_handle = await mm.acquire("analysis_llm")
            except (ModelUnavailable, ProviderUnavailable, ProviderTimeout):
                analysis_handle = None
            if analysis_handle is not None:
                llm = analysis_handle.provider
                model_name = getattr(llm, "name", None)
                schema = {
                    "type": "object",
                    "properties": {"summary": {"type": "string"}},
                    "required": ["summary"],
                }
                for _attempt, seed in enumerate(
                    (settings.review.seed, settings.review.seed + 1)
                ):
                    prompt = prompts.summary_user.replace("{facts_json}", facts_json)
                    seed_eff = seed if runtime.capabilities.seed else None
                    schema_for_provider = (
                        schema if runtime.capabilities.structured_output else None
                    )
                    opts = LLMOptions(
                        temperature=settings.review.temperature,
                        seed=seed_eff,
                        max_tokens=settings.review.num_predict,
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
                        break
                    candidate = ""
                    try:
                        data = json.loads(str(raw))
                        if isinstance(data, dict):
                            raw_summary = data.get("summary")
                            if isinstance(raw_summary, str):
                                candidate = raw_summary.strip()
                    except json.JSONDecodeError:
                        candidate = ""
                    if _summary_valid(candidate, facts_json):
                        summary_text = candidate
                        summary_source = "llm"
                        break
        except (ModelUnavailable, ProviderUnavailable, ProviderTimeout):
            pass

    plan_disclosure = None
    lexicon_nudges: list[dict[str, str]] = []
    if session_row.plan_json:
        try:
            plan = json.loads(session_row.plan_json)
            if isinstance(plan, dict):
                plan_disclosure = plan.get("steer")
                raw_nudges = plan.get("nudges")
                if isinstance(raw_nudges, list):
                    for entry in raw_nudges:
                        if not isinstance(entry, dict):
                            continue
                        lemma = entry.get("lemma")
                        has_lex = entry.get("lexicon_item_id") is not None
                        if isinstance(lemma, str) and lemma and has_lex:
                            lexicon_nudges.append({"lemma": lemma})
        except json.JSONDecodeError:
            plan_disclosure = None

    recommended = None
    if focus:
        f0 = focus[0]
        recommended = {
            "concept_id": f0["concept_id"],
            "concept_title": f0["concept_title"],
            "reason": "Most frequent confirmed pattern today",
        }

    absent_markers = [
        {"id": "point", "present": False, "quote": None},
        {"id": "reason", "present": False, "quote": None},
        {"id": "example", "present": False, "quote": None},
    ]
    content = {
        "version": "review.v1",
        "session": {
            "id": session_id,
            "mode": session_row.mode,
            "started_at": session_row.started_at,
            "ended_at": session_row.ended_at,
            "duration_ms": duration_ms,
            "learner_turns": learner_turns,
            "words": words,
        },
        "notices": notices,
        "summary": {"text": summary_text, "source": summary_source},
        "focus": focus,
        "also_noticed": also,
        "suspected_count": suspected_count,
        "positives": positives,
        "fluency": baseline_block,
        "vocab": stage8,
        "recommended": recommended,
        "plan_disclosure": plan_disclosure,
        "categories_version": categories.version,
        "model_name": model_name,
    }
    if lexicon_nudges:
        content["lexicon_nudges"] = lexicon_nudges
    if learner is not None:
        proposed_rows = learner.list_lexicon(
            int(session_row.user_id),
            status="proposed",
            source_session_id=session_id,
        )
        proposed_rows.sort(
            key=lambda row: (0 if row.source == "gap" else 1, int(row.id)),
        )
        if proposed_rows:
            content["lexicon_candidates"] = [
                {
                    "id": int(row.id),
                    "lemma": str(row.lemma),
                    "source": row.source,
                    "cefr_band": row.cefr_band,
                    "zipf": row.zipf,
                }
                for row in proposed_rows[:5]
            ]
    if session_row.mode == "timed_talk":
        raw_markers = stage8.get("markers") if isinstance(stage8, dict) else None
        if isinstance(raw_markers, list) and raw_markers:
            content["markers"] = raw_markers
        else:
            content["markers"] = absent_markers
        if learner is not None:
            current_talk = learner.get_timed_talk(int(session_row.user_id), session_id)
            if (
                current_talk is not None
                and current_talk.retell_of_session_id is not None
            ):
                original = learner.get_timed_talk(
                    int(session_row.user_id),
                    int(current_talk.retell_of_session_id),
                )
                if original is not None:
                    this_wc = current_talk.word_count or 0
                    orig_wc = original.word_count or 0
                    this_fill = current_talk.fillers_per_100 or 0.0
                    orig_fill = original.fillers_per_100 or 0.0
                    orig_markers = absent_markers
                    if original.markers_json:
                        try:
                            parsed = json.loads(original.markers_json)
                            if isinstance(parsed, list):
                                orig_markers = parsed
                        except json.JSONDecodeError:
                            pass
                    this_markers = content["markers"]
                    orig_present = {
                        str(m.get("id")): bool(m.get("present"))
                        for m in orig_markers
                        if isinstance(m, dict)
                    }
                    gained = [
                        mid
                        for mid in ("point", "reason", "example")
                        if any(
                            str(m.get("id")) == mid and bool(m.get("present"))
                            for m in this_markers
                            if isinstance(m, dict)
                        )
                        and not orig_present.get(mid, False)
                    ]
                    content["retell_delta"] = {
                        "word_count": int(this_wc - orig_wc),
                        "fillers_per_100": round(float(this_fill - orig_fill), 1),
                        "markers_gained": gained,
                    }

    generated_at = clock.now().isoformat().replace("+00:00", "Z")
    upsert_kwargs = dict(
        session_id=session_id,
        content=content,
        generated_at=generated_at,
        prompt_version=prompts.version,
        model_name=model_name,
        fluency_metrics=metrics,
        vocab_checkpoint=stage8,
    )

    scenario_pack = (
        lookup_scenario(session_row.scenario_id) if session_row.scenario_id else None
    )
    sg_prompts = scenario_goals_prompts
    if scenario_pack is not None and sg_prompts is None:
        sg_prompts = load_scenario_goals_prompts()

    try:
        if scenario_pack is None or learner is None:
            await asyncio.to_thread(_upsert_review_sync, session_factory, **upsert_kwargs)
        else:
            user_id = int(session_row.user_id)
            existing = learner.list_scenario_results(user_id, session_id)
            if existing:
                content["scenario_goals"] = _scenario_goals_review_rows_from_db(
                    scenario_pack,
                    existing,
                )
                await asyncio.to_thread(_upsert_review_sync, session_factory, **upsert_kwargs)
            else:
                goal_ids = [g.id for g in scenario_pack.goals]
                learner_texts = [t.text_display for t in turns if t.text_display]
                content["scenario_goals"] = unmet_scenario_goals(goal_ids)
                await asyncio.to_thread(_upsert_review_sync, session_factory, **upsert_kwargs)

                final_goals = content["scenario_goals"]
                elapsed = _scenario_goals_job_elapsed_seconds(job_started_at, clock)
                should_call = (
                    elapsed is not None and elapsed < _SCENARIO_GOALS_SKIP_ELAPSED_S
                )
                if should_call:
                    if analysis_handle is None:
                        try:
                            analysis_handle = await mm.acquire("analysis_llm")
                        except (ModelUnavailable, ProviderUnavailable, ProviderTimeout):
                            analysis_handle = None
                    if analysis_handle is not None:
                        proposals = await _scenario_goals_llm_proposals(
                            pack=scenario_pack,
                            turns=list(turns),
                            prompts=sg_prompts,
                            handle=analysis_handle,
                            settings=settings,
                        )
                        final_goals = resolve_scenario_goals(
                            goal_ids,
                            proposals,
                            learner_texts,
                        )

                learner.replace_scenario_results(
                    user_id,
                    session_id,
                    scenario_pack.id,
                    [
                        ScenarioResultInput(
                            goal_id=str(g["id"]),
                            met=1 if g["met"] else 0,
                            quote=g["quote"] if g.get("quote") else None,
                        )
                        for g in final_goals
                    ],
                )
                content["scenario_goals"] = final_goals
                upsert_kwargs["content"] = content
                await asyncio.to_thread(_upsert_review_sync, session_factory, **upsert_kwargs)
    finally:
        if analysis_handle is not None:
            try:
                await mm.release(analysis_handle)
            except (ModelUnavailable, ProviderUnavailable, ProviderTimeout, Exception):
                _LOG.warning("review stage release failed")

    _LOG.info(
        "analyze stage 11 session_id=%s focus=%s summary_source=%s",
        session_id,
        len(focus),
        summary_source,
    )
    return {
        "review": "ok",
        "summary_source": summary_source,
        "focus": len(focus),
    }
