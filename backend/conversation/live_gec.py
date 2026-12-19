"""Live guided-talk grammar correction (ADR-035). One corrector call per learner turn."""

from __future__ import annotations

import asyncio
import logging
from dataclasses import dataclass
from typing import Any, Literal

from backend.analysis.gec_diff import DiffEdit
from backend.analysis.grammar import (
    build_corrector_prompt,
    corrector_json_schema,
    derive_edits_for_correction,
    load_gec_prompts,
    parse_corrector_response,
    split_sentences,
    word_count,
)
from backend.core.errors import ProviderTimeout, ProviderUnavailable
from backend.providers.base import LLMOptions, Msg, ProviderCapabilities

_LOG = logging.getLogger(__name__)

_LIVE_GEC_TIMEOUT_S = 4.0
_MIN_WORDS = 3
_MAX_WORDS = 60
_CORRECTOR_MAX_TOKENS = 512

LiveTurnStatus = Literal["no_sentence", "error", "clean", "correction"]


@dataclass(frozen=True)
class LiveCorrection:
    original: str
    corrected: str
    note: str | None = None


@dataclass(frozen=True)
class LiveTurnAssessment:
    sentence: str | None
    correction: LiveCorrection | None
    status: LiveTurnStatus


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


def pick_corrector_sentence(text: str) -> str | None:
    """First sentence in ``text`` with word count in [3, 60], else None."""
    stripped = text.strip()
    if not stripped:
        return None
    for sent, _char_off in split_sentences(stripped):
        wc = word_count(sent)
        if _MIN_WORDS <= wc <= _MAX_WORDS:
            return sent
    return None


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


async def assess_live_turn(
    llm: Any,
    learner_text: str,
    *,
    capabilities: ProviderCapabilities,
    llm_extra: dict[str, object],
    timeout_s: float = _LIVE_GEC_TIMEOUT_S,
) -> LiveTurnAssessment:
    sentence = pick_corrector_sentence(learner_text)
    if sentence is None:
        return LiveTurnAssessment(sentence=None, correction=None, status="no_sentence")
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
        return LiveTurnAssessment(sentence=sentence, correction=None, status="clean")
    note = build_correction_note(edits)
    correction = LiveCorrection(original=sentence, corrected=corrected, note=note)
    return LiveTurnAssessment(sentence=sentence, correction=correction, status="correction")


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