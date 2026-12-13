"""Deterministic scoring for practice items (doc 10 §11.3)."""

from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Any, Literal

from backend.analysis.correct_use import (
    detect_opportunity,
    span_tokens_agree,
    tokens_for_turn_verbatim,
)
from backend.analysis.divergence import normalize
from backend.analysis.gmap_refine import _PAST_TIME_WORDS, tokenize_lower
from backend.analysis.pipeline import strip_fillers_from_normalized
from backend.practice.items import normalize_item_text

ScorableType = Literal["choose", "error_spot", "fill", "transform"]

SCORABLE_TYPES: frozenset[str] = frozenset({"choose", "error_spot", "fill", "transform"})


def item_is_scorable(item_type: str) -> bool:
    return item_type in SCORABLE_TYPES


def _answer_tokens(text: str) -> list[str]:
    return re.findall(r"\b[\w'-]+\b", text.casefold())


def sentence_contains_lemma(lemma: str, answer: str) -> bool:
    """Whole-token casefold match for a stored lexicon lemma (doc 10 §12.2)."""
    lemma_cf = lemma.casefold().strip()
    if not lemma_cf or not answer.strip():
        return False
    tokens = _answer_tokens(answer)
    if " " in lemma_cf:
        words = lemma_cf.split()
        n = len(words)
        return any(tokens[i : i + n] == words for i in range(len(tokens) - n + 1))
    return lemma_cf in tokens


def score_lexicon_answer(item: dict[str, Any], answer: str) -> bool:
    lemma = item.get("lemma")
    if not isinstance(lemma, str):
        return False
    return sentence_contains_lemma(lemma, answer)


def _keyed_choose_answer(item: dict[str, Any]) -> str | None:
    for opt in item.get("options") or []:
        if isinstance(opt, dict) and opt.get("keyed"):
            text = opt.get("text")
            return str(text) if text is not None else None
    return None


def _accepted_answers(item: dict[str, Any]) -> list[str]:
    return [str(a) for a in (item.get("accepted_answers") or [])]


def correct_answer_text(item: dict[str, Any]) -> str | None:
    """Return canonical answer string for feedback at rung 3."""
    item_type = str(item.get("type", ""))
    if item_type == "choose":
        return _keyed_choose_answer(item)
    if item_type in ("fill", "transform"):
        answers = _accepted_answers(item)
        return answers[0] if answers else None
    if item_type == "error_spot":
        cs = item.get("correct_sentence")
        return str(cs) if cs is not None else None
    return None


def score_text_answer(item: dict[str, Any], answer: str) -> bool:
    """Normalised match against the item key (doc 10 §11.3)."""
    item_type = str(item.get("type", ""))
    if item_type not in SCORABLE_TYPES:
        msg = f"item type {item_type!r} is not text-scorable"
        raise ValueError(msg)
    norm_answer = normalize_item_text(answer)
    if not norm_answer:
        return False
    if item_type == "choose":
        keyed = _keyed_choose_answer(item)
        if keyed is None:
            return False
        return norm_answer == normalize_item_text(keyed)
    if item_type in ("fill", "transform"):
        return any(
            norm_answer == normalize_item_text(cand) for cand in _accepted_answers(item)
        )
    if item_type == "error_spot":
        cs = item.get("correct_sentence")
        if cs is None:
            return False
        return norm_answer == normalize_item_text(str(cs))
    return False


SpokenOutcome = Literal["correct", "incorrect", "not_attempted"]


@dataclass(frozen=True)
class SpokenEvalResult:
    outcome: SpokenOutcome
    observation_status: Literal["confirmed", "suspected"]
    span_agree: bool
    you_said: str


def _span_token_text(sentence: str, span_start: int, span_end: int) -> str:
    chunk = sentence[span_start:span_end]
    tokens = tokenize_lower(chunk)
    return " ".join(tokens)


def _target_token_after_past_marker(sentence: str) -> str | None:
    tokens = tokenize_lower(sentence)
    skip = {
        "i",
        "we",
        "he",
        "she",
        "they",
        "it",
        "my",
        "your",
        "his",
        "her",
        "our",
        "their",
        "the",
        "a",
        "an",
    }
    for i, tok in enumerate(tokens):
        if tok not in _PAST_TIME_WORDS:
            continue
        for j in range(i + 1, len(tokens)):
            if tokens[j] not in skip:
                return tokens[j]
    return None


def _form_rule_passes(concept_id: str, item: dict[str, Any], verbatim_text: str) -> bool:
    """Target form matches the card reference (doc 08 §5 step 1)."""
    ref_sentence = item.get("correct_sentence")
    if not ref_sentence:
        return False
    ref = str(ref_sentence)
    if concept_id == "gram.verb.past_simple":
        heard = _target_token_after_past_marker(verbatim_text)
        expected = _target_token_after_past_marker(ref)
        if heard is None or expected is None:
            return False
        return normalize_item_text(heard) == normalize_item_text(expected)
    learner_opp = detect_opportunity(concept_id, verbatim_text)
    ref_opp = detect_opportunity(concept_id, ref)
    if learner_opp is None or ref_opp is None:
        return False
    heard = _span_token_text(verbatim_text, learner_opp.span_start, learner_opp.span_end)
    expected = _span_token_text(ref, ref_opp.span_start, ref_opp.span_end)
    return normalize_item_text(heard) == normalize_item_text(expected)


def _display_tokens(text_display: str) -> list[str]:
    raw_norm = normalize(text_display)
    _joined, tokens, _fc = strip_fillers_from_normalized(raw_norm)
    return tokens


def score_spoken_transcripts(
    *,
    concept_id: str,
    item: dict[str, Any],
    text_display: str,
    text_verbatim: str,
) -> SpokenEvalResult:
    """Score spoken production on ASR transcripts (doc 08 §5 P2 scope)."""
    opp = detect_opportunity(concept_id, text_verbatim)
    display_tokens = _display_tokens(text_display)
    verbatim_tokens = tokens_for_turn_verbatim(text_verbatim)
    you_said = text_display.strip() or text_verbatim.strip()

    if opp is None:
        return SpokenEvalResult(
            outcome="not_attempted",
            observation_status="suspected",
            span_agree=False,
            you_said=you_said,
        )

    if concept_id == "gram.verb.past_simple":
        heard_tok = _target_token_after_past_marker(text_verbatim)
        display_tok = _target_token_after_past_marker(text_display)
        span_agree = (
            heard_tok is not None
            and display_tok is not None
            and normalize_item_text(heard_tok) == normalize_item_text(display_tok)
        )
    else:
        span_agree = span_tokens_agree(
            text_verbatim,
            opp.span_start,
            opp.span_end,
            turn_display_tokens=display_tokens,
            turn_verbatim_tokens=verbatim_tokens,
            sent_token_offset=0,
        )
    observation_status: Literal["confirmed", "suspected"] = (
        "confirmed" if span_agree else "suspected"
    )
    if _form_rule_passes(concept_id, item, text_verbatim):
        return SpokenEvalResult(
            outcome="correct",
            observation_status=observation_status,
            span_agree=span_agree,
            you_said=you_said,
        )
    return SpokenEvalResult(
        outcome="incorrect",
        observation_status=observation_status,
        span_agree=span_agree,
        you_said=you_said,
    )