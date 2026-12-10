"""Item content guards G1–G5 (doc 10 §11.2). Deterministic; no DB or model calls."""

from __future__ import annotations

import json
import re
from dataclasses import dataclass
from typing import Any, Literal

GuardId = Literal["G1", "G2", "G3", "G4", "G5"]

_CONTRACTIONS: dict[str, str] = {
    "i'm": "i am",
    "you're": "you are",
    "he's": "he is",
    "she's": "she is",
    "it's": "it is",
    "we're": "we are",
    "they're": "they are",
    "i've": "i have",
    "you've": "you have",
    "we've": "we have",
    "they've": "they have",
    "i'd": "i would",
    "you'd": "you would",
    "he'd": "he would",
    "she'd": "she would",
    "we'd": "we would",
    "they'd": "they would",
    "i'll": "i will",
    "you'll": "you will",
    "he'll": "he will",
    "she'll": "she will",
    "we'll": "we will",
    "they'll": "they will",
    "don't": "do not",
    "doesn't": "does not",
    "didn't": "did not",
    "can't": "cannot",
    "won't": "will not",
    "isn't": "is not",
    "aren't": "are not",
    "wasn't": "was not",
    "weren't": "were not",
    "haven't": "have not",
    "hasn't": "has not",
    "hadn't": "had not",
    "wouldn't": "would not",
    "shouldn't": "should not",
    "couldn't": "could not",
    "let's": "let us",
}

_TYPE_SCAFFOLD: dict[str, str] = {
    "choose": "S3",
    "error_spot": "S3",
    "fill": "S2",
    "transform": "S2",
    "speak_guided": "S2",
    "speak_free": "S1",
}


@dataclass(frozen=True, slots=True)
class ItemValidationIssue:
    item_id: str
    guard: GuardId
    message: str


def normalize_item_text(text: str) -> str:
    """Lowercase, strip punctuation, expand contractions (doc 10 §11.3)."""
    lowered = text.lower()
    cleaned = re.sub(r"[^\w\s']", " ", lowered)
    tokens = cleaned.split()
    out: list[str] = []
    for tok in tokens:
        if tok in _CONTRACTIONS:
            out.extend(_CONTRACTIONS[tok].split())
            continue
        out.append(tok)
    return " ".join(out)


def _card_version_str(card: dict[str, Any]) -> str:
    return str(card.get("card_version", ""))


def _parse_guard_json(raw: Any) -> dict[str, Any] | None:
    if raw is None:
        return None
    if isinstance(raw, dict):
        return raw
    if isinstance(raw, str) and raw.strip():
        try:
            parsed = json.loads(raw)
        except json.JSONDecodeError:
            return None
        return parsed if isinstance(parsed, dict) else None
    return None


def _error_categories(card: dict[str, Any]) -> set[str]:
    detector = card.get("detector") or {}
    cats = detector.get("error_categories") or []
    return {str(c) for c in cats}


def _difficulty_range(card: dict[str, Any]) -> tuple[int, int] | None:
    dr = card.get("difficulty_range")
    if not isinstance(dr, (list, tuple)) or len(dr) != 2:
        return None
    try:
        return int(dr[0]), int(dr[1])
    except (TypeError, ValueError):
        return None


def _keyed_choose_answers(item: dict[str, Any]) -> list[str]:
    options = item.get("options") or []
    return [str(o["text"]) for o in options if isinstance(o, dict) and o.get("keyed")]


def _answer_strings_for_leakage(item: dict[str, Any]) -> list[str]:
    item_type = str(item.get("type", ""))
    if item_type == "choose":
        return _keyed_choose_answers(item)
    if item_type in ("fill", "transform"):
        accepted = item.get("accepted_answers") or []
        return [str(a) for a in accepted]
    if item_type == "error_spot":
        cs = item.get("correct_sentence")
        return [str(cs)] if cs is not None else []
    if item_type in ("speak_guided", "speak_free"):
        cs = item.get("correct_sentence")
        return [str(cs)] if cs is not None else []
    return []


def _check_g1(item: dict[str, Any]) -> ItemValidationIssue | None:
    item_id = str(item.get("id", "?"))
    item_type = str(item.get("type", ""))
    if item_type == "choose":
        options = item.get("options") or []
        keyed = [o for o in options if isinstance(o, dict) and o.get("keyed")]
        if len(keyed) != 1:
            return ItemValidationIssue(
                item_id,
                "G1",
                f"choose item must have exactly one keyed option, found {len(keyed)}",
            )
        return None
    if item_type in ("fill", "transform"):
        accepted = [str(a) for a in (item.get("accepted_answers") or [])]
        distractors = [str(d) for d in (item.get("distractors") or [])]
        norm_d = {normalize_item_text(d) for d in distractors}
        for ans in accepted:
            if normalize_item_text(ans) in norm_d:
                return ItemValidationIssue(
                    item_id,
                    "G1",
                    "accepted answer matches a distractor after normalisation",
                )
        return None
    return None


def _check_g2(item: dict[str, Any], card: dict[str, Any]) -> ItemValidationIssue | None:
    item_id = str(item.get("id", "?"))
    guard = _parse_guard_json(item.get("guard_json"))
    expected_cv = _card_version_str(card)
    if guard is None:
        return ItemValidationIssue(item_id, "G2", "missing or invalid guard_json")
    if str(guard.get("card_version", "")) != expected_cv:
        return ItemValidationIssue(item_id, "G2", "guard_json card_version does not match card")
    if guard.get("edit_count") != 0:
        return ItemValidationIssue(item_id, "G2", "guard_json edit_count must be 0")
    if not guard.get("model"):
        return ItemValidationIssue(item_id, "G2", "guard_json must name model")
    if not guard.get("prompt_version"):
        return ItemValidationIssue(item_id, "G2", "guard_json must name prompt_version")
    return None


def _check_g3(item: dict[str, Any], card: dict[str, Any]) -> ItemValidationIssue | None:
    item_id = str(item.get("id", "?"))
    incorrect = item.get("incorrect_sentence")
    if incorrect is None or (isinstance(incorrect, str) and not incorrect.strip()):
        return None
    category = item.get("error_category")
    if not category:
        return ItemValidationIssue(
            item_id,
            "G3",
            "incorrect_sentence present but error_category missing",
        )
    allowed = _error_categories(card)
    if str(category) not in allowed:
        return ItemValidationIssue(
            item_id,
            "G3",
            f"error_category {category!r} not in card detector.error_categories",
        )
    return None


def _check_g4(item: dict[str, Any]) -> ItemValidationIssue | None:
    item_id = str(item.get("id", "?"))
    prompt = normalize_item_text(str(item.get("prompt") or ""))
    instructions = normalize_item_text(str(item.get("instructions") or ""))
    hint = normalize_item_text(str(item.get("hint") or ""))
    for answer in _answer_strings_for_leakage(item):
        norm_ans = normalize_item_text(answer)
        if not norm_ans:
            continue
        for field_name, field_text in (
            ("prompt", prompt),
            ("instructions", instructions),
            ("hint", hint),
        ):
            if norm_ans in field_text:
                return ItemValidationIssue(
                    item_id,
                    "G4",
                    f"answer leaks into {field_name} after normalisation",
                )
    return None


def _check_g5(item: dict[str, Any], card: dict[str, Any]) -> ItemValidationIssue | None:
    item_id = str(item.get("id", "?"))
    item_type = str(item.get("type", ""))
    scaffold = str(item.get("scaffold", ""))
    expected_scaffold = _TYPE_SCAFFOLD.get(item_type)
    if expected_scaffold is None:
        return ItemValidationIssue(item_id, "G5", f"unknown item type {item_type!r}")
    if scaffold != expected_scaffold:
        return ItemValidationIssue(
            item_id,
            "G5",
            f"type {item_type} requires scaffold {expected_scaffold}, got {scaffold}",
        )
    dr = _difficulty_range(card)
    if dr is None:
        return ItemValidationIssue(item_id, "G5", "card difficulty_range missing or invalid")
    lo, hi = dr
    try:
        diff = int(item.get("difficulty"))
    except (TypeError, ValueError):
        return ItemValidationIssue(item_id, "G5", "item difficulty must be an int")
    if diff < lo or diff > hi:
        return ItemValidationIssue(
            item_id,
            "G5",
            f"difficulty {diff} outside card range [{lo}, {hi}]",
        )
    return None


def validate_item_guards(item: dict[str, Any], card: dict[str, Any]) -> list[ItemValidationIssue]:
    """Return all guard failures for one seed item (empty ⇒ servable)."""
    issues: list[ItemValidationIssue] = []
    for check in (_check_g1,):
        issue = check(item)
        if issue:
            issues.append(issue)
    issue = _check_g2(item, card)
    if issue:
        issues.append(issue)
    issue = _check_g3(item, card)
    if issue:
        issues.append(issue)
    issue = _check_g4(item)
    if issue:
        issues.append(issue)
    issue = _check_g5(item, card)
    if issue:
        issues.append(issue)
    return issues


def is_item_servable(item: dict[str, Any], card: dict[str, Any]) -> bool:
    return len(validate_item_guards(item, card)) == 0


def validate_card_seed_items(card: dict[str, Any]) -> list[ItemValidationIssue]:
    exercises = card.get("exercises") or {}
    items = exercises.get("seed_items") or []
    all_issues: list[ItemValidationIssue] = []
    for item in items:
        if not isinstance(item, dict):
            continue
        all_issues.extend(validate_item_guards(item, card))
    return all_issues