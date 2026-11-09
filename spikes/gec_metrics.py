"""Pure metric functions for GEC detector+classifier eval (T-007b)."""

from __future__ import annotations

import re
from collections import Counter, defaultdict
from dataclasses import dataclass
from typing import Any, Literal

from spikes.gec_diff import (
    CanonicalGoldEdit,
    apply_diff_edits,
    canonical_gold_edits,
    category_family,
    derive_edits,
    edit_spans_overlap,
    map_category_to_canonical,
    normalize_sentence_for_compare,
)
from spikes.gold_gec import GecEdit, GecRow, apply_edits

GecTier = Literal["confirmed", "suspected"]

_WHITESPACE_RE = re.compile(r"\s+")


def normalize_replacement(text: str) -> str:
    """Lowercase, strip, collapse whitespace for replacement comparison."""
    return _WHITESPACE_RE.sub(" ", text.strip().lower())


def spans_overlap(a_start: int, a_end: int, b_start: int, b_end: int) -> bool:
    return a_start < b_end and b_start < a_end


@dataclass(frozen=True)
class PredictedEdit:
    start: int
    end: int
    original: str
    replacement: str
    category: str
    confidence: float
    tier: GecTier = "suspected"


@dataclass
class SentenceMetrics:
    tp: int = 0
    fp: int = 0
    fn: int = 0
    tn: int = 0
    fp_correct: int = 0
    fp_acceptable: int = 0
    n_correct: int = 0
    n_acceptable: int = 0
    n_incorrect: int = 0


def _rates(tp: int, fp: int, fn: int) -> dict[str, float | None]:
    precision = tp / (tp + fp) if (tp + fp) > 0 else None
    recall = tp / (tp + fn) if (tp + fn) > 0 else None
    if precision is not None and recall is not None and (precision + recall) > 0:
        f1 = 2 * precision * recall / (precision + recall)
    else:
        f1 = None
    return {"precision": precision, "recall": recall, "f1": f1}


def sentence_level_metrics(
    rows: list[GecRow],
    flagged_by_id: dict[str, bool],
) -> dict[str, Any]:
    """Flagged = any predicted edit on the sentence."""
    m = SentenceMetrics()
    for row in rows:
        gold_should_flag = row.label == "incorrect"
        pred_flagged = flagged_by_id.get(row.id, False)

        if row.label == "correct":
            m.n_correct += 1
        elif row.label == "acceptable":
            m.n_acceptable += 1
        else:
            m.n_incorrect += 1

        if gold_should_flag and pred_flagged:
            m.tp += 1
        elif gold_should_flag and not pred_flagged:
            m.fn += 1
        elif not gold_should_flag and pred_flagged:
            m.fp += 1
            if row.label == "correct":
                m.fp_correct += 1
            elif row.label == "acceptable":
                m.fp_acceptable += 1
        else:
            m.tn += 1

    rates = _rates(m.tp, m.fp, m.fn)
    fpr_correct = m.fp_correct / m.n_correct if m.n_correct else None
    fpr_acceptable = m.fp_acceptable / m.n_acceptable if m.n_acceptable else None

    return {
        "tp": m.tp,
        "fp": m.fp,
        "fn": m.fn,
        "tn": m.tn,
        "fp_on_correct": m.fp_correct,
        "fp_on_acceptable": m.fp_acceptable,
        "n_correct": m.n_correct,
        "n_acceptable": m.n_acceptable,
        "n_incorrect": m.n_incorrect,
        "false_positive_rate_correct": fpr_correct,
        "false_positive_rate_acceptable": fpr_acceptable,
        **rates,
    }


def canonical_pair_key(original: str, replacement: str) -> tuple[str, str]:
    return (
        normalize_replacement(original),
        normalize_replacement(replacement),
    )


def _match_gold_pred(
    gold: GecEdit | CanonicalGoldEdit,
    pred: PredictedEdit,
    *,
    text: str,
    strict: bool,
) -> bool:
    if (
        strict
        and canonical_pair_key(gold.original, gold.replacement)
        != canonical_pair_key(pred.original, pred.replacement)
    ):
        return False
    if not edit_spans_overlap(
        text,
        gold.start,
        gold.end,
        gold.original,
        pred.start,
        pred.end,
        pred.original,
    ):
        return False
    if strict:
        return True
    return category_family(gold.category) == category_family(pred.category)


def gold_edits_for_row(
    row: GecRow,
    *,
    canonical: bool = True,
) -> list[GecEdit] | list[CanonicalGoldEdit]:
    if canonical and row.label == "incorrect":
        return canonical_gold_edits(row)
    return row.edits


def edit_level_metrics(
    rows: list[GecRow],
    predictions_by_id: dict[str, list[PredictedEdit]],
    *,
    strict: bool,
    canonical_gold: bool = True,
) -> dict[str, Any]:
    tp = fp = fn = 0
    for row in rows:
        if row.label != "incorrect":
            continue
        gold_edits = gold_edits_for_row(row, canonical=canonical_gold)
        preds = predictions_by_id.get(row.id, [])
        matched_gold: set[int] = set()
        matched_pred: set[int] = set()

        for gi, g in enumerate(gold_edits):
            for pi, p in enumerate(preds):
                if pi in matched_pred:
                    continue
                if _match_gold_pred(g, p, text=row.text, strict=strict):
                    matched_gold.add(gi)
                    matched_pred.add(pi)
                    break

        tp += len(matched_gold)
        fn += len(gold_edits) - len(matched_gold)
        fp += len(preds) - len(matched_pred)

    rates = _rates(tp, fp, fn)
    return {"tp": tp, "fp": fp, "fn": fn, **rates}


def category_accuracy(
    rows: list[GecRow],
    predictions_by_id: dict[str, list[PredictedEdit]],
    *,
    canonical_gold: bool = True,
) -> dict[str, Any]:
    """Category accuracy on strict-matched edit pairs."""
    correct = 0
    total = 0
    per_cat: dict[str, dict[str, int]] = defaultdict(lambda: {"correct": 0, "total": 0})

    for row in rows:
        if row.label != "incorrect":
            continue
        preds = predictions_by_id.get(row.id, [])
        used_pred: set[int] = set()

        for gold in gold_edits_for_row(row, canonical=canonical_gold):
            for pi, pred in enumerate(preds):
                if pi in used_pred:
                    continue
                if _match_gold_pred(gold, pred, text=row.text, strict=True):
                    used_pred.add(pi)
                    total += 1
                    per_cat[gold.category]["total"] += 1
                    if pred.category == gold.category:
                        correct += 1
                        per_cat[gold.category]["correct"] += 1
                    break

    macro = correct / total if total else None
    by_category: dict[str, Any] = {}
    for cat, counts in sorted(per_cat.items()):
        t = counts["total"]
        by_category[cat] = {
            "correct": counts["correct"],
            "total": t,
            "accuracy": counts["correct"] / t if t else None,
        }

    return {"accuracy": macro, "matched_edits": total, "by_category": by_category}


def tier_from_samples(
    sample_edits: list[list[PredictedEdit]],
    *,
    min_votes: int = 2,
    vote_by: Literal["span_category", "pair"] = "span_category",
) -> list[PredictedEdit]:
    """
    Merge multi-sample edits. ``pair`` groups by normalised (original, replacement).
    """
    if vote_by == "span_category":
        votes: dict[tuple[int, int, str], list[PredictedEdit]] = defaultdict(list)
        for sample in sample_edits:
            seen: set[tuple[int, int, str]] = set()
            for edit in sample:
                key = (edit.start, edit.end, edit.category)
                if key in seen:
                    continue
                seen.add(key)
                votes[key].append(edit)

        merged: list[PredictedEdit] = []
        for key, group in votes.items():
            tier: GecTier = "confirmed" if len(group) >= min_votes else "suspected"
            best = max(group, key=lambda e: e.confidence)
            merged.append(
                PredictedEdit(
                    start=key[0],
                    end=key[1],
                    original=best.original,
                    replacement=best.replacement,
                    category=key[2],
                    confidence=best.confidence,
                    tier=tier,
                )
            )
        return merged

    votes_pair: dict[tuple[str, str], list[PredictedEdit]] = defaultdict(list)
    for sample in sample_edits:
        seen: set[tuple[str, str]] = set()
        for edit in sample:
            key = canonical_pair_key(edit.original, edit.replacement)
            if key in seen:
                continue
            seen.add(key)
            votes_pair[key].append(edit)

    merged_pair: list[PredictedEdit] = []
    for _key, group in votes_pair.items():
        tier = "confirmed" if len(group) >= min_votes else "suspected"
        best = max(group, key=lambda e: e.confidence)
        merged_pair.append(
            PredictedEdit(
                start=best.start,
                end=best.end,
                original=best.original,
                replacement=best.replacement,
                category=best.category,
                confidence=best.confidence,
                tier=tier,
            )
        )
    return merged_pair


def filter_by_tier(
    edits: list[PredictedEdit],
    *,
    tiers: set[GecTier] | None = None,
) -> list[PredictedEdit]:
    if tiers is None:
        return edits
    return [e for e in edits if e.tier in tiers]


def filter_by_confidence(edits: list[PredictedEdit], min_confidence: float) -> list[PredictedEdit]:
    return [e for e in edits if e.confidence >= min_confidence]


def aggregate_metrics(
    rows: list[GecRow],
    predictions_by_id: dict[str, list[PredictedEdit]],
    *,
    canonical_gold: bool = True,
) -> dict[str, Any]:
    flagged = {r.id: len(predictions_by_id.get(r.id, [])) > 0 for r in rows}
    sentence = sentence_level_metrics(rows, flagged)
    edit_strict = edit_level_metrics(
        rows, predictions_by_id, strict=True, canonical_gold=canonical_gold
    )
    edit_lenient = edit_level_metrics(
        rows, predictions_by_id, strict=False, canonical_gold=canonical_gold
    )
    categories = category_accuracy(rows, predictions_by_id, canonical_gold=canonical_gold)

    confirmed_only: dict[str, list[PredictedEdit]] = {}
    for rid, edits in predictions_by_id.items():
        confirmed_only[rid] = filter_by_tier(edits, tiers={"confirmed"})

    confirmed_flagged = {r.id: len(confirmed_only.get(r.id, [])) > 0 for r in rows}
    sentence_confirmed = sentence_level_metrics(rows, confirmed_flagged)
    edit_strict_confirmed = edit_level_metrics(
        rows, confirmed_only, strict=True, canonical_gold=canonical_gold
    )
    edit_lenient_confirmed = edit_level_metrics(
        rows, confirmed_only, strict=False, canonical_gold=canonical_gold
    )
    categories_confirmed = category_accuracy(
        rows, confirmed_only, canonical_gold=canonical_gold
    )

    confirmed_only_preds = confirmed_only
    return {
        "sentence_all_tiers": sentence,
        "sentence_confirmed_tier": sentence_confirmed,
        "edit_strict_all_tiers": edit_strict,
        "edit_lenient_all_tiers": edit_lenient,
        "edit_strict_confirmed_tier": edit_strict_confirmed,
        "edit_lenient_confirmed_tier": edit_lenient_confirmed,
        "category_all_tiers": categories,
        "category_confirmed_tier": categories_confirmed,
        "corrected_sentence_exact": corrected_sentence_exact_metrics(
            rows, confirmed_only_preds
        ),
    }


def false_positive_analysis(
    rows: list[GecRow],
    predictions_by_id: dict[str, list[PredictedEdit]],
) -> list[dict[str, Any]]:
    out: list[dict[str, Any]] = []
    for row in rows:
        if row.label not in ("correct", "acceptable"):
            continue
        preds = predictions_by_id.get(row.id, [])
        if not preds:
            continue
        out.append(
            {
                "id": row.id,
                "label": row.label,
                "text": row.text,
                "edits": [
                    {
                        "original": p.original,
                        "replacement": p.replacement,
                        "category": p.category,
                        "confidence": p.confidence,
                        "tier": p.tier,
                    }
                    for p in preds
                ],
            }
        )
    return out


def missed_edits_by_category(
    rows: list[GecRow],
    predictions_by_id: dict[str, list[PredictedEdit]],
    *,
    limit: int = 10,
) -> list[dict[str, Any]]:
    """Top missed gold edits by category (strict match)."""
    missed: Counter[str] = Counter()
    examples: dict[str, list[dict[str, Any]]] = defaultdict(list)

    for row in rows:
        if row.label != "incorrect":
            continue
        preds = predictions_by_id.get(row.id, [])
        used_pred: set[int] = set()
        for gold in gold_edits_for_row(row, canonical=True):
            matched = False
            for pi, pred in enumerate(preds):
                if pi in used_pred:
                    continue
                if _match_gold_pred(gold, pred, text=row.text, strict=True):
                    used_pred.add(pi)
                    matched = True
                    break
            if not matched:
                missed[gold.category] += 1
                if len(examples[gold.category]) < 3:
                    examples[gold.category].append(
                        {
                            "id": row.id,
                            "text": row.text,
                            "original": gold.original,
                            "replacement": gold.replacement,
                            "category": gold.category,
                        }
                    )

    top = missed.most_common(limit)
    return [
        {
            "category": cat,
            "missed_count": count,
            "examples": examples.get(cat, []),
        }
        for cat, count in top
    ]


def confirmed_tier_false_positives(
    rows: list[GecRow],
    predictions_by_id: dict[str, list[PredictedEdit]],
) -> list[dict[str, Any]]:
    """Confirmed-tier FPs on correct/acceptable rows (id, text, edit, category)."""
    out: list[dict[str, Any]] = []
    for row in rows:
        if row.label not in ("correct", "acceptable"):
            continue
        for pred in predictions_by_id.get(row.id, []):
            if pred.tier != "confirmed":
                continue
            out.append(
                {
                    "id": row.id,
                    "text": row.text,
                    "label": row.label,
                    "original": pred.original,
                    "replacement": pred.replacement,
                    "category": pred.category,
                    "confidence": pred.confidence,
                }
            )
    return out


def top_confirmed_false_positive_edits(
    rows: list[GecRow],
    predictions_by_id: dict[str, list[PredictedEdit]],
    *,
    limit: int = 10,
) -> list[dict[str, Any]]:
    """Highest-confidence confirmed FPs on correct/acceptable rows."""
    fps = confirmed_tier_false_positives(rows, predictions_by_id)
    fps.sort(key=lambda x: float(x.get("confidence", 0.0)), reverse=True)
    trimmed = fps[:limit]
    return [
        {
            "id": fp["id"],
            "text": fp["text"],
            "predicted_edit": f"{fp['original']!r} -> {fp['replacement']!r}",
            "gold": fp["text"],
            "category": fp["category"],
            "confidence": fp["confidence"],
        }
        for fp in trimmed
    ]


def category_confusion_pairs(
    rows: list[GecRow],
    predictions_by_id: dict[str, list[PredictedEdit]],
    *,
    canonical_gold: bool = True,
    limit: int = 15,
) -> list[dict[str, Any]]:
    """Gold -> predicted category counts on strict-matched edit pairs."""
    pairs: Counter[tuple[str, str]] = Counter()
    for row in rows:
        if row.label != "incorrect":
            continue
        preds = predictions_by_id.get(row.id, [])
        used_pred: set[int] = set()
        for gold in gold_edits_for_row(row, canonical=canonical_gold):
            for pi, pred in enumerate(preds):
                if pi in used_pred:
                    continue
                if _match_gold_pred(gold, pred, text=row.text, strict=True):
                    used_pred.add(pi)
                    if pred.category != gold.category:
                        pairs[(gold.category, pred.category)] += 1
                    break
    return [
        {"gold": g, "predicted": p, "count": c}
        for (g, p), c in pairs.most_common(limit)
    ]


def apply_predicted_edits(text: str, edits: list[PredictedEdit]) -> str:
    """Apply predicted span edits from highest start offset downward."""
    ordered = sorted(edits, key=lambda e: e.start, reverse=True)
    result = text
    for edit in ordered:
        if edit.end <= edit.start:
            result = result[: edit.start] + edit.replacement + result[edit.start :]
        else:
            result = result[: edit.start] + edit.replacement + result[edit.end :]
    return result


def corrected_sentence_exact_metrics(
    rows: list[GecRow],
    predictions_by_id: dict[str, list[PredictedEdit]],
) -> dict[str, Any]:
    """
    Sentence-exact match after applying confirmed edits and normalising.
    Recall-like: incorrect rows where applied == gold corrected.
    Precision-like on guards: among correct/acceptable with >=1 confirmed edit,
    fraction where applied == gold corrected.
    """
    incorrect_match = 0
    incorrect_total = 0
    guard_with_confirmed = 0
    guard_applied_matches_gold = 0

    for row in rows:
        preds = predictions_by_id.get(row.id, [])
        confirmed = [e for e in preds if e.tier == "confirmed"]
        applied = apply_predicted_edits(row.text, confirmed)
        applied_norm = normalize_sentence_for_compare(applied)
        gold_norm = normalize_sentence_for_compare(row.corrected)

        if row.label == "incorrect":
            incorrect_total += 1
            if applied_norm == gold_norm:
                incorrect_match += 1
        elif row.label in ("correct", "acceptable") and confirmed:
            guard_with_confirmed += 1
            if applied_norm == gold_norm:
                guard_applied_matches_gold += 1

    recall_like = incorrect_match / incorrect_total if incorrect_total else None
    precision_like = (
        guard_applied_matches_gold / guard_with_confirmed if guard_with_confirmed else None
    )
    return {
        "incorrect_exact_match": incorrect_match,
        "incorrect_total": incorrect_total,
        "exact_match_rate_incorrect": recall_like,
        "guard_sentences_with_confirmed_edit": guard_with_confirmed,
        "guard_applied_equals_gold": guard_applied_matches_gold,
        "applied_equals_gold_rate_on_guards": precision_like,
    }


def _edit_span_signature(
    start: int,
    end: int,
    original: str,
    replacement: str,
) -> tuple[int, int, str, str]:
    o, r = canonical_pair_key(original, replacement)
    return (start, end, o, r)


def _genuine_mismatch_reason(row: GecRow, canonical: list) -> str:
    hand_applied_norm = normalize_sentence_for_compare(apply_edits(row.text, row.edits))
    gold_norm = normalize_sentence_for_compare(row.corrected)
    if hand_applied_norm != gold_norm:
        return "hand edits do not reproduce gold corrected"
    for d in canonical:
        mapped = map_category_to_canonical(d, row.edits, row.text)
        hands = [
            h
            for h in row.edits
            if edit_spans_overlap(
                row.text,
                d.start,
                d.end,
                d.original,
                h.start,
                h.end,
                h.original,
            )
        ]
        if not hands:
            return "canonical edit has no overlapping hand label"
        if not any(h.category == mapped for h in hands):
            return f"mapped {mapped} disagrees with hand {hands[0].category}"
    canon_applied_norm = normalize_sentence_for_compare(apply_diff_edits(row.text, canonical))
    if canon_applied_norm != gold_norm:
        return "canonical diff does not reproduce gold corrected"
    return "span/signature mismatch"


def gold_hand_span_mismatch_analysis(
    rows: list[GecRow],
) -> dict[str, Any]:
    """Split hand vs diff-derived span mismatches into encoding-only vs genuine label issues."""
    encoding_only: list[str] = []
    genuine: list[str] = []
    genuine_reasons: dict[str, str] = {}
    mismatched_ids: list[str] = []

    for row in rows:
        if row.label != "incorrect":
            continue
        canonical = derive_edits(row.text, row.corrected)
        hand_sigs = {
            _edit_span_signature(e.start, e.end, e.original, e.replacement) for e in row.edits
        }
        canon_sigs = {
            _edit_span_signature(d.start, d.end, d.original, d.replacement) for d in canonical
        }
        if hand_sigs == canon_sigs:
            continue
        mismatched_ids.append(row.id)

        hand_applied_norm = normalize_sentence_for_compare(apply_edits(row.text, row.edits))
        canon_applied_norm = normalize_sentence_for_compare(apply_diff_edits(row.text, canonical))
        gold_norm = normalize_sentence_for_compare(row.corrected)

        categories_ok = True
        if canon_applied_norm == gold_norm and hand_applied_norm == gold_norm:
            for d in canonical:
                mapped = map_category_to_canonical(d, row.edits, row.text)
                hands = [
                    h
                    for h in row.edits
                    if edit_spans_overlap(
                        row.text,
                        d.start,
                        d.end,
                        d.original,
                        h.start,
                        h.end,
                        h.original,
                    )
                ]
                if not hands or not any(h.category == mapped for h in hands):
                    categories_ok = False
                    break

        encoding = (
            canon_applied_norm == gold_norm
            and hand_applied_norm == gold_norm
            and categories_ok
        )
        if encoding:
            encoding_only.append(row.id)
        else:
            genuine.append(row.id)
            genuine_reasons[row.id] = _genuine_mismatch_reason(row, canonical)

    return {
        "span_mismatch_count": len(mismatched_ids),
        "encoding_only_ids": encoding_only,
        "encoding_only_count": len(encoding_only),
        "genuine_label_problem_ids": genuine,
        "genuine_count": len(genuine),
        "genuine_reasons": genuine_reasons,
    }


def suspect_gold_label_mismatches(
    rows: list[GecRow],
    *,
    limit: int = 10,
) -> list[dict[str, Any]]:
    """Rows where diff-derived canonical gold disagrees with hand labels."""
    out: list[dict[str, Any]] = []
    for row in rows:
        if row.label != "incorrect":
            continue
        canonical = canonical_gold_edits(row)
        hand_keys = {canonical_pair_key(e.original, e.replacement) for e in row.edits}
        canon_keys = {canonical_pair_key(e.original, e.replacement) for e in canonical}
        if hand_keys != canon_keys:
            out.append(
                {
                    "id": row.id,
                    "text": row.text,
                    "hand_pairs": sorted(hand_keys),
                    "canonical_pairs": sorted(canon_keys),
                }
            )
        if len(out) >= limit:
            break
    return out
