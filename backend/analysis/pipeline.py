"""Analysis pipeline stages 1 and 3 (deterministic, no models)."""

from __future__ import annotations

import json
from typing import Any

from backend.analysis.divergence import (
    DivergenceCandidate,
    FilteredCandidate,
    apply_confidence_gate,
    divergence_candidates,
    filter_divergence_candidates,
    normalize,
)

FILLER_TOKENS: frozenset[str] = frozenset({"um", "uh", "er", "ah", "hmm", "mm", "mhm"})


def strip_fillers_from_normalized(normalized: str) -> tuple[str, list[str], int]:
    """Return joined text without fillers, token list, filler count."""
    tokens = normalized.split()
    filler_count = sum(1 for t in tokens if t in FILLER_TOKENS)
    kept = [t for t in tokens if t not in FILLER_TOKENS]
    return " ".join(kept), kept, filler_count


def stage1_turn_row(
    *,
    turn_id: int,
    idx: int,
    text_display: str | None,
    words_json: str | None,
) -> dict[str, Any]:
    raw_norm = normalize(text_display or "")
    text_a, tokens, filler_count = strip_fillers_from_normalized(raw_norm)
    return {
        "turn_id": turn_id,
        "idx": idx,
        "text_a": text_a,
        "tokens": tokens,
        "filler_count": filler_count,
        "words_json": words_json,
    }


def a_words_json_for_gate(words_json: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Drop filler tokens from ASR-A word list (order preserved) for conf alignment."""
    out: list[dict[str, Any]] = []
    for item in words_json:
        raw_w = str(item.get("w", ""))
        norm = normalize(raw_w)
        token = norm.split()[0] if norm else ""
        if token in FILLER_TOKENS:
            continue
        out.append(item)
    return out


def parse_words_json(raw: str | None) -> list[dict[str, Any]]:
    if not raw:
        return []
    try:
        data = json.loads(raw)
    except json.JSONDecodeError:
        return []
    if not isinstance(data, list):
        return []
    out: list[dict[str, Any]] = []
    for item in data:
        if isinstance(item, dict) and "w" in item:
            out.append(item)
    return out


def b_text_from_words(b_words: list[dict[str, Any]]) -> str:
    return " ".join(str(w.get("w", "")) for w in b_words)


def stage3_aggregate_result(
    *,
    turns: list[dict[str, Any]],
    raw_total: int,
    kept_total: int,
    stage2: dict[str, Any],
) -> dict[str, Any]:
    result: dict[str, Any] = {
        "turns": turns,
        "raw_total": raw_total,
        "kept_total": kept_total,
    }
    fallbacks = stage2.get("provider_fallbacks")
    if isinstance(fallbacks, list) and fallbacks:
        result["provider_fallbacks"] = list(fallbacks)
    return result


def stage3_process_turn(
    *,
    stage1_turn: dict[str, Any],
    stage2_turn: dict[str, Any],
    asr_conf_floor: float,
    vocab: frozenset[str] | None,
) -> dict[str, Any]:
    turn_id = stage1_turn["turn_id"]
    idx = stage1_turn["idx"]
    filler_count = stage1_turn["filler_count"]
    text_a = stage1_turn["text_a"]
    reduced = bool(stage2_turn.get("reduced_confidence"))
    skip_reason = stage2_turn.get("skip_reason")

    base: dict[str, Any] = {
        "turn_id": turn_id,
        "idx": idx,
        "filler_count": filler_count,
        "reduced_confidence": reduced,
        "skip_reason": skip_reason,
    }

    if stage2_turn.get("asr_b") == "skipped":
        base.update(
            {
                "raw_candidates": 0,
                "kept_after_filter": 0,
                "kept_after_conf": 0,
                "conf_gate": "ok",
                "kept_candidates": [],
            }
        )
        return base

    b_words: list[dict[str, Any]] = list(stage2_turn.get("b_words") or [])
    text_b = b_text_from_words(b_words)
    raw_list = divergence_candidates(text_a, text_b)
    filtered = filter_divergence_candidates(raw_list, vocab=vocab)
    raw_count = len(raw_list)
    kept_after_filter = sum(1 for fc in filtered if fc.kept)

    a_words_raw = parse_words_json(stage1_turn.get("words_json"))
    a_words_json = a_words_json_for_gate(a_words_raw)
    token_count = len(stage1_turn.get("tokens") or [])
    unaligned = token_count > 0 and len(a_words_json) != token_count

    after_conf, conf_gate = apply_confidence_gate(
        filtered,
        a_words_json=a_words_json,
        b_words=b_words,
        floor=asr_conf_floor,
        unaligned=unaligned,
    )
    kept_after_conf = sum(1 for fc in after_conf if fc.kept)
    kept_records = _kept_candidate_records(after_conf)

    base.update(
        {
            "raw_candidates": raw_count,
            "kept_after_filter": kept_after_filter,
            "kept_after_conf": kept_after_conf,
            "conf_gate": conf_gate,
            "kept_candidates": kept_records,
        }
    )
    return base


def _kept_candidate_records(filtered: list[FilteredCandidate]) -> list[dict[str, Any]]:
    out: list[dict[str, Any]] = []
    for fc in filtered:
        if not fc.kept:
            continue
        cand: DivergenceCandidate = fc.candidate
        out.append(
            {
                "ref_start": cand.ref_start,
                "ref_end": cand.ref_end,
                "a_words": list(cand.a_words),
                "b_words": list(cand.b_words),
                "reason": fc.reason,
            }
        )
    return out
