"""LLM practice-item propose at create_run (ADR-034, doc 10 §11.2)."""

from __future__ import annotations

import asyncio
import hashlib
import json
import logging
import uuid
from collections.abc import Awaitable, Callable
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Literal

import yaml
from sqlalchemy import select
from sqlalchemy.orm import Session, sessionmaker

from backend.analysis.grammar import (
    build_corrector_prompt,
    corrector_json_schema,
    derive_edits_for_correction,
    load_grammar_runtime,
    parse_corrector_response,
)
from backend.core.clock import Clock
from backend.core.errors import ModelUnavailable, ProviderTimeout, ProviderUnavailable
from backend.practice.items import (
    _TYPE_SCAFFOLD,
    _answer_strings_for_leakage,
    _card_version_str,
    _error_categories,
    filter_servable_items,
    is_item_servable,
    normalize_item_text,
    observation_category_id,
    validate_item_guards,
)
from backend.providers.base import LLMOptions, Msg
from backend.storage.models import Observation, PracticeRun

_LOG = logging.getLogger(__name__)
_REPO_ROOT = Path(__file__).resolve().parents[2]
_DEFAULT_PROMPT_PATH = _REPO_ROOT / "content" / "prompts" / "practice_propose.yaml"

PRACTICE_PROPOSE_PROMPT_VERSION = "practice_propose.v1"
PRACTICE_PROPOSE_WALL_S = 8.0
MAX_LIVE_CORRECTOR_CALLS = 2
_MAX_OBSERVATIONS = 5
_MAX_RECENT_RUNS = 5
_MAX_RECENT_HASHES = 20

ProposeLlmFn = Callable[[str, dict[str, Any] | None], Awaitable[str]]
CorrectorFn = Callable[[str], Awaitable[str]]


@dataclass(frozen=True, slots=True)
class PracticeProposePromptBundle:
    version: str
    propose_user: str


@dataclass(frozen=True, slots=True)
class ProposeResult:
    items: list[dict[str, Any]]
    served_hashes: list[str]
    dropped: list[dict[str, Any]] = field(default_factory=list)
    propose_ok: bool = True


def default_practice_propose_prompts_path() -> Path:
    return _DEFAULT_PROMPT_PATH


def load_practice_propose_prompts(path: Path | None = None) -> PracticeProposePromptBundle:
    resolved = path or default_practice_propose_prompts_path()
    raw = yaml.safe_load(resolved.read_text(encoding="utf-8")) or {}
    version = str(raw.get("version", PRACTICE_PROPOSE_PROMPT_VERSION))
    propose_user = str(raw.get("propose_user", ""))
    if not propose_user.strip():
        raise ValueError(f"missing propose_user in {resolved}")
    return PracticeProposePromptBundle(version=version, propose_user=propose_user)


def practice_propose_json_schema() -> dict[str, Any]:
    item_props: dict[str, Any] = {
        "type": {
            "type": "string",
            "enum": [
                "choose",
                "error_spot",
                "fill",
                "transform",
                "speak_guided",
                "speak_free",
            ],
        },
        "prompt": {"type": "string"},
        "difficulty": {"type": "integer"},
        "instructions": {"type": "string"},
        "hint": {"type": "string"},
        "incorrect_sentence": {"type": "string"},
        "correct_sentence": {"type": "string"},
        "error_category": {"type": "string"},
        "accepted_answers": {"type": "array", "items": {"type": "string"}},
        "distractors": {"type": "array", "items": {"type": "string"}},
        "options": {
            "type": "array",
            "items": {
                "type": "object",
                "properties": {
                    "text": {"type": "string"},
                    "keyed": {"type": "boolean"},
                },
                "required": ["text", "keyed"],
            },
        },
    }
    return {
        "type": "object",
        "properties": {
            "items": {
                "type": "array",
                "items": {
                    "type": "object",
                    "properties": item_props,
                    "required": ["type", "prompt", "difficulty"],
                },
            },
        },
        "required": ["items"],
    }


def item_served_hash(item: dict[str, Any]) -> str:
    """Stable hash for uniqueness vs recent runs (prompt + keyed answer)."""
    item_type = str(item.get("type", ""))
    prompt_norm = normalize_item_text(str(item.get("prompt") or ""))
    keys = [normalize_item_text(a) for a in _answer_strings_for_leakage(item)]
    key_norm = keys[0] if keys else ""
    payload = json.dumps(
        {"type": item_type, "prompt": prompt_norm, "key": key_norm},
        sort_keys=True,
        separators=(",", ":"),
    )
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()[:32]


def _form_name_tokens(card: dict[str, Any]) -> list[str]:
    forms = (card.get("explain") or {}).get("forms") or {}
    tokens: list[str] = []
    if isinstance(forms, dict):
        for key, val in forms.items():
            tokens.append(str(key))
            tokens.append(str(val))
    title = card.get("title")
    if isinstance(title, str) and title.strip():
        tokens.append(title.strip())
    what = (card.get("explain") or {}).get("what")
    if isinstance(what, str):
        for needle in ("past simple", "present perfect", "past continuous", "progressive"):
            if needle in what.casefold():
                tokens.append(needle)
    return tokens


def speak_free_contains_form_name(item: dict[str, Any], card: dict[str, Any]) -> bool:
    if str(item.get("type", "")) != "speak_free":
        return False
    hay = " ".join(
        normalize_item_text(str(item.get(field) or ""))
        for field in ("prompt", "hint")
    )
    for frag in _form_name_tokens(card):
        norm_frag = normalize_item_text(frag)
        if len(norm_frag) < 4:
            continue
        if norm_frag in hay:
            return True
    return False


def collect_recent_served_hashes(
    session_factory: sessionmaker[Session],
    user_id: int,
    concept_id: str,
) -> set[str]:
    with session_factory() as db:
        runs = db.scalars(
            select(PracticeRun)
            .where(
                PracticeRun.user_id == user_id,
                PracticeRun.concept_id == concept_id,
                PracticeRun.ended_at.is_not(None),
            )
            .order_by(PracticeRun.ended_at.desc(), PracticeRun.id.desc())
            .limit(_MAX_RECENT_RUNS),
        ).all()
        seen: list[str] = []
        for run in runs:
            if not run.stage_log_json:
                continue
            try:
                log = json.loads(run.stage_log_json)
            except json.JSONDecodeError:
                continue
            if not isinstance(log, list):
                continue
            for entry in log:
                if not isinstance(entry, dict) or entry.get("event") != "served_hashes":
                    continue
                for h in entry.get("hashes") or []:
                    seen.append(str(h))
        if len(seen) > _MAX_RECENT_HASHES:
            seen = seen[:_MAX_RECENT_HASHES]
        return set(seen)


def load_confirmed_observation_facts(
    session_factory: sessionmaker[Session],
    user_id: int,
    concept_id: str,
) -> list[dict[str, str]]:
    with session_factory() as db:
        rows = db.scalars(
            select(Observation)
            .where(
                Observation.user_id == user_id,
                Observation.concept_id == concept_id,
                Observation.status == "confirmed",
            )
            .order_by(Observation.ts.desc(), Observation.id.desc())
            .limit(_MAX_OBSERVATIONS),
        ).all()
        out: list[dict[str, str]] = []
        for obs in rows:
            original = (obs.original_text or "").strip()
            corrected = (obs.corrected_text or "").strip()
            cat = observation_category_id(obs) or ""
            if not original or not corrected:
                continue
            out.append(
                {
                    "original": original,
                    "corrected": corrected,
                    "category_id": cat,
                },
            )
        return out


def build_propose_facts_json(
    card: dict[str, Any],
    observations: list[dict[str, str]],
    recent_hashes: set[str],
) -> str:
    explain = card.get("explain") or {}
    facts = {
        "concept_id": str(card.get("id", "")),
        "when": explain.get("when") or [],
        "forms": explain.get("forms") or {},
        "error_categories": sorted(_error_categories(card)),
        "observations": observations[:_MAX_OBSERVATIONS],
        "recent_hashes": sorted(recent_hashes)[:_MAX_RECENT_HASHES],
    }
    return json.dumps(facts, ensure_ascii=False, separators=(",", ":"))


def _stamp_guard_json(
    item: dict[str, Any],
    card: dict[str, Any],
    *,
    model_name: str,
    prompt_version: str,
    source: Literal["generated", "corrector"],
) -> None:
    item["guard_json"] = {
        "edit_count": 0,
        "model": model_name,
        "prompt_version": prompt_version,
        "card_version": _card_version_str(card),
        "source": source,
    }


def _assign_generated_id(item: dict[str, Any], index: int) -> None:
    item["id"] = f"generated:{index}:{uuid.uuid4().hex[:8]}"


async def _run_corrector_zero_edits(
    sentence: str,
    corrector: CorrectorFn,
) -> bool:
    try:
        raw = await corrector(sentence)
    except Exception:
        _LOG.warning("practice propose corrector failed", exc_info=True)
        return False
    corrected = parse_corrector_response(str(raw)) if raw else None
    if corrected is None:
        return False
    return len(derive_edits_for_correction(sentence, corrected)) == 0


class PracticeProposer:
    """One structured propose per create_run; inject fakes in tests."""

    def __init__(
        self,
        *,
        session_factory: sessionmaker[Session],
        clock: Clock,
        propose_llm: ProposeLlmFn | None = None,
        corrector: CorrectorFn | None = None,
        prompts: PracticeProposePromptBundle | None = None,
        gec_prompts: Any | None = None,
        grammar_seeds: list[int] | None = None,
    ) -> None:
        self._session_factory = session_factory
        self._clock = clock
        self._propose_llm = propose_llm
        self._corrector = corrector
        self._prompts = prompts or load_practice_propose_prompts()
        self._gec_prompts = gec_prompts
        self._grammar_seeds = grammar_seeds

    def propose_sync(
        self,
        user_id: int,
        *,
        concept_id: str,
        card: dict[str, Any],
    ) -> ProposeResult:
        if self._propose_llm is None:
            return ProposeResult(items=[], served_hashes=[], propose_ok=False)
        return asyncio.run(self._propose_async(user_id, concept_id=concept_id, card=card))

    async def _propose_async(
        self,
        user_id: int,
        *,
        concept_id: str,
        card: dict[str, Any],
    ) -> ProposeResult:
        observations = load_confirmed_observation_facts(
            self._session_factory,
            user_id,
            concept_id,
        )
        recent_hashes = collect_recent_served_hashes(
            self._session_factory,
            user_id,
            concept_id,
        )
        facts_json = build_propose_facts_json(card, observations, recent_hashes)
        user_content = self._prompts.propose_user.replace("{facts_json}", facts_json)
        schema = practice_propose_json_schema()
        if self._grammar_seeds is not None:
            grammar_seeds = self._grammar_seeds
        else:
            from backend.core.config import load_settings

            grammar_seeds = list(load_settings().grammar.seeds)
        runtime = load_grammar_runtime(grammar_seeds=grammar_seeds)
        schema_for_provider = schema if runtime.capabilities.structured_output else schema

        async def _call_llm() -> str:
            assert self._propose_llm is not None
            return await self._propose_llm(user_content, schema_for_provider)

        try:
            raw = await asyncio.wait_for(_call_llm(), timeout=PRACTICE_PROPOSE_WALL_S)
        except (TimeoutError, ModelUnavailable, ProviderTimeout, ProviderUnavailable):
            return ProposeResult(items=[], served_hashes=[], propose_ok=False)
        try:
            data = json.loads(raw)
        except json.JSONDecodeError:
            return ProposeResult(items=[], served_hashes=[], propose_ok=False)
        if not isinstance(data, dict):
            return ProposeResult(items=[], served_hashes=[], propose_ok=False)
        raw_items = data.get("items")
        if not isinstance(raw_items, list):
            return ProposeResult(items=[], served_hashes=[], propose_ok=False)

        return await self._dispose_items(
            raw_items,
            card=card,
            recent_hashes=recent_hashes,
            model_name="analysis_llm",
        )

    async def _dispose_items(
        self,
        raw_items: list[Any],
        *,
        card: dict[str, Any],
        recent_hashes: set[str],
        model_name: str,
    ) -> ProposeResult:
        dropped: list[dict[str, Any]] = []
        accepted: list[dict[str, Any]] = []
        corrector_calls = 0
        any_g4 = False

        for idx, raw in enumerate(raw_items):
            if not isinstance(raw, dict):
                continue
            item = dict(raw)
            _assign_generated_id(item, idx)
            item_type = str(item.get("type", ""))
            scaffold = _TYPE_SCAFFOLD.get(item_type)
            if scaffold:
                item["scaffold"] = scaffold

            if speak_free_contains_form_name(item, card):
                dropped.append(
                    {
                        "seed_id": item.get("id"),
                        "guard": "G4",
                        "message": "speak_free names grammar form",
                    },
                )
                any_g4 = True
                continue

            issues = validate_item_guards(item, card)
            g4_only = issues and all(i.guard == "G4" for i in issues)
            if g4_only:
                any_g4 = True
                dropped.append(
                    {
                        "seed_id": str(item.get("id", "?")),
                        "guard": issues[0].guard,
                        "message": issues[0].message,
                    },
                )
                continue

            needs_corrector = item_type in ("error_spot", "transform")
            if needs_corrector:
                if corrector_calls >= MAX_LIVE_CORRECTOR_CALLS or self._corrector is None:
                    dropped.append(
                        {
                            "seed_id": str(item.get("id", "?")),
                            "guard": "G2",
                            "message": "corrector budget exhausted",
                        },
                    )
                    continue
                if item_type == "error_spot":
                    sentence = str(item.get("correct_sentence") or "").strip()
                else:
                    answers = item.get("accepted_answers") or []
                    sentence = str(answers[0]).strip() if answers else ""
                if not sentence:
                    dropped.append(
                        {
                            "seed_id": str(item.get("id", "?")),
                            "guard": "G2",
                            "message": "missing correct form for corrector",
                        },
                    )
                    continue
                corrector_calls += 1
                ok = await _run_corrector_zero_edits(sentence, self._corrector)
                if not ok:
                    dropped.append(
                        {
                            "seed_id": str(item.get("id", "?")),
                            "guard": "G2",
                            "message": "corrector reported edits on correct form",
                        },
                    )
                    continue
                _stamp_guard_json(
                    item,
                    card,
                    model_name=model_name,
                    prompt_version="corrector.v1",
                    source="corrector",
                )
            else:
                _stamp_guard_json(
                    item,
                    card,
                    model_name=model_name,
                    prompt_version=self._prompts.version,
                    source="generated",
                )

            issues = validate_item_guards(item, card)
            if issues:
                dropped.append(
                    {
                        "seed_id": str(item.get("id", "?")),
                        "guard": issues[0].guard,
                        "message": issues[0].message,
                    },
                )
                if any(i.guard == "G4" for i in issues):
                    any_g4 = True
                continue

            item_hash = item_served_hash(item)
            if item_hash in recent_hashes:
                dropped.append(
                    {
                        "seed_id": str(item.get("id", "?")),
                        "guard": "unique",
                        "message": "hash matches recent served item",
                    },
                )
                continue

            if not is_item_servable(item, card):
                continue
            accepted.append(item)

        if any_g4 and not accepted:
            return ProposeResult(
                items=[],
                served_hashes=[],
                dropped=dropped,
                propose_ok=True,
            )

        servable = filter_servable_items(card, accepted, log_dropped=dropped)
        hashes = [item_served_hash(i) for i in servable]
        return ProposeResult(items=servable, served_hashes=hashes, dropped=dropped, propose_ok=True)


def _grammar_analysis_llm_opts(
    grammar_seeds: list[int],
    *,
    max_tokens: int,
    use_grammar_seed: bool = False,
) -> tuple[Any, LLMOptions]:
    runtime = load_grammar_runtime(grammar_seeds=grammar_seeds)
    seed_eff = (
        grammar_seeds[0] if use_grammar_seed and runtime.capabilities.seed else None
    )
    opts = LLMOptions(
        temperature=0.0,
        seed=seed_eff,
        max_tokens=max_tokens,
        extra=dict(runtime.llm_extra),
    )
    return runtime, opts


def make_model_manager_propose_llm(model_manager: Any, *, grammar_seeds: list[int]) -> ProposeLlmFn:
    _runtime, opts = _grammar_analysis_llm_opts(grammar_seeds, max_tokens=1200)

    async def _propose(user_content: str, schema: dict[str, Any] | None) -> str:
        handle = await model_manager.acquire("analysis_llm")
        try:
            raw = await handle.provider.chat(
                [Msg(role="user", content=user_content)],
                schema=schema,
                stream=False,
                options=opts,
            )
            return str(raw)
        finally:
            await model_manager.release(handle)

    return _propose


def make_model_manager_corrector_fn(
    model_manager: Any,
    *,
    gec_prompts: Any,
    grammar_seeds: list[int],
    grammar_num_predict: int,
) -> CorrectorFn:
    runtime, opts = _grammar_analysis_llm_opts(
        grammar_seeds,
        max_tokens=grammar_num_predict,
        use_grammar_seed=True,
    )

    async def _corrector(sentence: str) -> str:
        handle = await model_manager.acquire("analysis_llm")
        try:
            prompt = build_corrector_prompt(sentence, gec_prompts)
            schema_for_provider = (
                corrector_json_schema() if runtime.capabilities.structured_output else None
            )
            raw = await handle.provider.chat(
                [Msg(role="user", content=prompt)],
                schema=schema_for_provider,
                stream=False,
                options=opts,
            )
            parsed = parse_corrector_response(str(raw))
            return parsed or ""
        finally:
            await model_manager.release(handle)

    return _corrector


def make_gec_corrector_fn(
    corrector_llm: Callable[[str], Awaitable[str]],
) -> CorrectorFn:
    return corrector_llm


def build_corrector_prompt_text(sentence: str, gec_prompts: Any) -> str:
    return build_corrector_prompt(sentence, gec_prompts)