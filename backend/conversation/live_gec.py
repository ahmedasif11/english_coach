"""Live guided-talk grammar correction (ADR-035, ADR-037)."""

from __future__ import annotations

import asyncio
import logging
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path
from typing import Any, Literal

import yaml
from pydantic import BaseModel, ValidationError

from backend.analysis.gec_diff import ERROR_TYPE_IDS, DiffEdit
from backend.analysis.grammar import (
    build_classifier_v2_prompt,
    build_corrector_prompt,
    corrector_json_schema,
    derive_edits_for_correction,
    load_gec_prompts,
    parse_corrector_response,
    parse_type_classifier_response,
    split_sentences,
    type_classifier_json_schema,
    word_count,
)
from backend.core.errors import ConfigError, ProviderTimeout, ProviderUnavailable
from backend.providers.base import LLMOptions, Msg, ProviderCapabilities

_LOG = logging.getLogger(__name__)

_REPO_ROOT = Path(__file__).resolve().parents[2]
_DEFAULT_GUIDED_EXPLANATIONS = _REPO_ROOT / "content" / "prompts" / "guided_explanations.yaml"

_LIVE_GEC_TIMEOUT_S = 4.0
_MIN_WORDS = 3
_MAX_WORDS = 60
_CORRECTOR_MAX_TOKENS = 512
_CLASSIFIER_MAX_TOKENS = 256

LiveTurnStatus = Literal["no_sentence", "error", "clean", "correction"]


class GuidedExplanationsBundle(BaseModel):
    version: str
    explanations: dict[str, str]


@dataclass(frozen=True)
class LiveCorrection:
    original: str
    corrected: str
    note: str | None = None
    explanation: str | None = None


@dataclass(frozen=True)
class LiveTurnAssessment:
    sentence: str | None
    correction: LiveCorrection | None
    status: LiveTurnStatus


def default_guided_explanations_path() -> Path:
    return _DEFAULT_GUIDED_EXPLANATIONS


@lru_cache(maxsize=1)
def load_guided_explanations(path: Path | None = None) -> dict[str, str]:
    resolved = path or default_guided_explanations_path()
    if not resolved.is_file():
        raise ConfigError(f"guided explanations not found: {resolved}")
    with resolved.open(encoding="utf-8") as fh:
        raw = yaml.safe_load(fh) or {}
    try:
        bundle = GuidedExplanationsBundle.model_validate(
            {
                "version": raw.get("version", "1"),
                "explanations": {
                    k: v
                    for k, v in raw.items()
                    if k not in ("version",) and isinstance(v, str)
                },
            }
        )
    except ValidationError as exc:
        raise ConfigError(f"invalid guided explanations: {exc}") from exc
    missing = set(ERROR_TYPE_IDS) - set(bundle.explanations.keys())
    extra = set(bundle.explanations.keys()) - set(ERROR_TYPE_IDS)
    if missing or extra:
        raise ConfigError(
            f"guided_explanations must cover ERROR_TYPE_IDS exactly; "
            f"missing={sorted(missing)!r} extra={sorted(extra)!r}"
        )
    return bundle.explanations


def build_correction_note(edits: list[DiffEdit]) -> str | None:
    """Deterministic note from the first ≤2 non-style edits (ADR-036)."""
    parts: list[str] = []
    for edit in edits:
        if edit.style:
            continue
        if len(parts) >= 2:
            break
        if edit.op == "R" and edit.original and edit.replacement:
            parts.append(f'"{edit.original}" → "{edit.replacement}"')
        elif edit.op == "M" and edit.replacement:
            parts.append(f'add "{edit.replacement}"')
        elif edit.op == "U" and edit.original:
            parts.append(f'remove "{edit.original}"')
    return "; ".join(parts) if parts else None


def first_non_style_edit(edits: list[DiffEdit]) -> DiffEdit | None:
    for edit in edits:
        if not edit.style:
            return edit
    return None


def pick_corrector_sentence(text: str) -> str | None:
    """First sentence in ``text`` with word count in [3, 60], else None."""
    for sent in iter_corrector_sentences(text, max_sentences=1):
        return sent
    return None


def iter_corrector_sentences(text: str, *, max_sentences: int = 1) -> list[str]:
    """Up to ``max_sentences`` sentences with word count in [3, 60]."""
    stripped = text.strip()
    if not stripped or max_sentences < 1:
        return []
    out: list[str] = []
    for sent, _char_off in split_sentences(stripped):
        wc = word_count(sent)
        if _MIN_WORDS <= wc <= _MAX_WORDS:
            out.append(sent)
            if len(out) >= max_sentences:
                break
    return out


async def run_live_corrector(
    llm: Any,
    sentence: str,
    *,
    capabilities: ProviderCapabilities,
    llm_extra: dict[str, object],
    timeout_s: float = _LIVE_GEC_TIMEOUT_S,
) -> str | None:
    """Temperature-0 corrector JSON call; None on timeout, provider error, or invalid JSON."""
    prompts = load_gec_prompts()
    prompt = build_corrector_prompt(sentence, prompts)
    schema = corrector_json_schema()
    schema_for_provider = schema if capabilities.structured_output else None
    opts = LLMOptions(
        temperature=0.0,
        max_tokens=_CORRECTOR_MAX_TOKENS,
        extra=dict(llm_extra),
    )

    async def _call() -> str:
        out = await llm.chat(
            [Msg(role="user", content=prompt)],
            schema=schema_for_provider,
            stream=False,
            options=opts,
        )
        return str(out)

    try:
        raw = await asyncio.wait_for(_call(), timeout=timeout_s)
    except (TimeoutError, ProviderTimeout, ProviderUnavailable):
        return None
    except Exception as exc:
        _LOG.info("live_gec corrector failed type=%s", type(exc).__name__)
        return None
    return parse_corrector_response(raw)


async def run_live_type_classifier(
    llm: Any,
    original: str,
    corrected: str,
    edit: DiffEdit,
    *,
    capabilities: ProviderCapabilities,
    llm_extra: dict[str, object],
    timeout_s: float = _LIVE_GEC_TIMEOUT_S,
) -> str | None:
    """Temperature-0 type classifier; explanation string or None (fail-closed)."""
    prompts = load_gec_prompts()
    prompt = build_classifier_v2_prompt(original, corrected, edit, prompts)
    schema = type_classifier_json_schema()
    schema_for_provider = schema if capabilities.structured_output else None
    opts = LLMOptions(
        temperature=0.0,
        max_tokens=_CLASSIFIER_MAX_TOKENS,
        extra=dict(llm_extra),
    )

    async def _call() -> str:
        out = await llm.chat(
            [Msg(role="user", content=prompt)],
            schema=schema_for_provider,
            stream=False,
            options=opts,
        )
        return str(out)

    try:
        raw = await asyncio.wait_for(_call(), timeout=timeout_s)
    except (TimeoutError, ProviderTimeout, ProviderUnavailable):
        return None
    except Exception as exc:
        _LOG.info("live_gec classifier failed type=%s", type(exc).__name__)
        return None
    parsed = parse_type_classifier_response(raw)
    if parsed is None:
        return None
    try:
        explanations = load_guided_explanations()
    except ConfigError:
        return None
    return explanations.get(parsed.type)


async def assess_live_turn(
    llm: Any,
    learner_text: str,
    *,
    capabilities: ProviderCapabilities,
    llm_extra: dict[str, object],
    timeout_s: float = _LIVE_GEC_TIMEOUT_S,
    max_scan_sentences: int = 1,
) -> LiveTurnAssessment:
    sentences = iter_corrector_sentences(learner_text, max_sentences=max_scan_sentences)
    if not sentences:
        return LiveTurnAssessment(sentence=None, correction=None, status="no_sentence")

    last_sentence: str | None = None
    for sentence in sentences:
        last_sentence = sentence
        corrected = await run_live_corrector(
            llm,
            sentence,
            capabilities=capabilities,
            llm_extra=llm_extra,
            timeout_s=timeout_s,
        )
        if corrected is None:
            return LiveTurnAssessment(sentence=sentence, correction=None, status="error")
        edits = derive_edits_for_correction(sentence, corrected)
        if corrected == sentence or not edits:
            continue
        note = build_correction_note(edits)
        explanation: str | None = None
        top_edit = first_non_style_edit(edits)
        if top_edit is not None:
            explanation = await run_live_type_classifier(
                llm,
                sentence,
                corrected,
                top_edit,
                capabilities=capabilities,
                llm_extra=llm_extra,
                timeout_s=timeout_s,
            )
        correction = LiveCorrection(
            original=sentence,
            corrected=corrected,
            note=note,
            explanation=explanation,
        )
        return LiveTurnAssessment(
            sentence=sentence, correction=correction, status="correction"
        )

    return LiveTurnAssessment(
        sentence=last_sentence, correction=None, status="clean"
    )


async def try_live_correction(
    llm: Any,
    learner_text: str,
    *,
    capabilities: ProviderCapabilities,
    llm_extra: dict[str, object],
    timeout_s: float = _LIVE_GEC_TIMEOUT_S,
) -> LiveCorrection | None:
    assessment = await assess_live_turn(
        llm,
        learner_text,
        capabilities=capabilities,
        llm_extra=llm_extra,
        timeout_s=timeout_s,
    )
    return assessment.correction