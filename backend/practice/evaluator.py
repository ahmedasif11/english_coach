"""Deterministic text scoring for practice items (doc 10 §11.3). No ASR."""

from __future__ import annotations

from typing import Any, Literal

from backend.practice.items import normalize_item_text

ScorableType = Literal["choose", "error_spot", "fill", "transform"]

SCORABLE_TYPES: frozenset[str] = frozenset({"choose", "error_spot", "fill", "transform"})


def item_is_scorable(item_type: str) -> bool:
    return item_type in SCORABLE_TYPES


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