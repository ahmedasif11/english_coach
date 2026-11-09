from spikes.gec_diff import canonical_gold_edits
from spikes.gec_metrics import (
    PredictedEdit,
    _match_gold_pred,
    aggregate_metrics,
    category_accuracy,
    corrected_sentence_exact_metrics,
    edit_level_metrics,
    gold_hand_span_mismatch_analysis,
    normalize_replacement,
    sentence_level_metrics,
    tier_from_samples,
)
from spikes.gold_gec import DEFAULT_JSONL, GecEdit, GecRow, load_rows

_T007F_IDS = ("gec_023", "gec_030", "gec_040", "gec_060", "gec_081", "gec_090")


def _row(
    rid: str,
    text: str,
    label: str,
    edits: list[GecEdit] | None = None,
) -> GecRow:
    return GecRow(
        id=rid,
        text=text,
        source="test",
        label=label,  # type: ignore[arg-type]
        edits=edits or [],
        corrected=text,
    )


def test_normalize_replacement() -> None:
    assert normalize_replacement("  Went  ") == "went"
    assert normalize_replacement("have  lived") == "have lived"


def test_sentence_level_precision_recall() -> None:
    rows = [
        _row("a", "bad", "incorrect"),
        _row("b", "ok", "correct"),
        _row("c", "ok2", "acceptable"),
    ]
    flagged = {"a": True, "b": True, "c": False}
    m = sentence_level_metrics(rows, flagged)
    assert m["tp"] == 1
    assert m["fp"] == 1
    assert m["fn"] == 0
    assert m["false_positive_rate_correct"] == 1 / 1


def test_edit_strict_vs_lenient() -> None:
    row = _row(
        "x",
        "She go home.",
        "incorrect",
        [GecEdit(start=4, end=6, original="go", replacement="goes", category="R:VERB:SVA")],
    )
    preds = {
        "x": [
            PredictedEdit(
                start=4,
                end=6,
                original="go",
                replacement="went",
                category="R:VERB:TENSE",
                confidence=0.9,
            )
        ],
    }
    strict = edit_level_metrics([row], preds, strict=True, canonical_gold=False)
    lenient = edit_level_metrics([row], preds, strict=False, canonical_gold=False)
    assert strict["tp"] == 0
    assert lenient["tp"] == 1


def test_tier_from_three_samples() -> None:
    e1 = PredictedEdit(4, 6, "go", "went", "R:VERB:TENSE", 0.9)
    e2 = PredictedEdit(4, 6, "go", "went", "R:VERB:TENSE", 0.8)
    e3 = PredictedEdit(10, 14, "home", "there", "R:PREP", 0.7)
    merged = tier_from_samples([[e1], [e2], [e3]], min_votes=2)
    by_span = {(m.start, m.end, m.category): m.tier for m in merged}
    assert by_span[(4, 6, "R:VERB:TENSE")] == "confirmed"
    assert by_span[(10, 14, "R:PREP")] == "suspected"


def test_category_accuracy_on_match() -> None:
    row = _row(
        "y",
        "She go home.",
        "incorrect",
        [GecEdit(start=4, end=6, original="go", replacement="goes", category="R:VERB:SVA")],
    )
    preds = {
        "y": [
            PredictedEdit(4, 6, "go", "goes", "R:VERB:SVA", 0.95),
        ],
    }
    cat = category_accuracy([row], preds, canonical_gold=False)
    assert cat["accuracy"] == 1.0


def test_aggregate_confirmed_tier() -> None:
    rows = [
        _row(
            "z",
            "He go.",
            "incorrect",
            [GecEdit(start=3, end=5, original="go", replacement="goes", category="R:VERB:SVA")],
        ),
    ]
    preds = {
        "z": [
            PredictedEdit(
                3, 5, "go", "goes", "R:VERB:SVA", 0.9, tier="confirmed"
            ),
        ],
    }
    agg = aggregate_metrics(rows, preds)
    assert agg["sentence_confirmed_tier"]["tp"] == 1


def test_corrected_sentence_exact_incorrect_match() -> None:
    row = _row(
        "ex",
        "She go home.",
        "incorrect",
        [GecEdit(start=4, end=6, original="go", replacement="goes", category="R:VERB:SVA")],
    )
    row = GecRow(
        id="ex",
        text="She go home.",
        source="test",
        label="incorrect",
        edits=row.edits,
        corrected="She goes home.",
    )
    preds = {
        "ex": [
            PredictedEdit(4, 6, "go", "goes", "R:VERB:SVA", 0.9, tier="confirmed"),
        ],
    }
    m = corrected_sentence_exact_metrics([row], preds)
    assert m["exact_match_rate_incorrect"] == 1.0


def test_corrected_sentence_exact_guard_fpr() -> None:
    row = GecRow(
        id="ok",
        text="All good here.",
        source="test",
        label="correct",
        edits=[],
        corrected="All good here.",
    )
    preds = {
        "ok": [
            PredictedEdit(4, 8, "good", "well", "R:ADJ/ADV", 0.8, tier="confirmed"),
        ],
    }
    m = corrected_sentence_exact_metrics([row], preds)
    assert m["guard_sentences_with_confirmed_edit"] == 1
    assert m["applied_equals_gold_rate_on_guards"] == 0.0


def test_gold_hand_span_mismatch_analysis_counts() -> None:
    rows = load_rows(DEFAULT_JSONL)
    analysis = gold_hand_span_mismatch_analysis(rows)
    assert analysis["span_mismatch_count"] >= 1
    assert (
        analysis["encoding_only_count"] + analysis["genuine_count"]
        == analysis["span_mismatch_count"]
    )


def test_t007f_encoding_ids_classified() -> None:
    rows = load_rows(DEFAULT_JSONL)
    analysis = gold_hand_span_mismatch_analysis(rows)
    for rid in _T007F_IDS:
        assert rid in analysis["encoding_only_ids"], rid
        assert rid not in analysis["genuine_label_problem_ids"]


def test_t007f_lenient_matches_zero_width_insertions() -> None:
    rows = load_rows(DEFAULT_JSONL)
    by_id = {r.id: r for r in rows}
    for rid in ("gec_023", "gec_030", "gec_060", "gec_090"):
        row = by_id[rid]
        gold = canonical_gold_edits(row)[0]
        pred = PredictedEdit(
            start=gold.start,
            end=gold.end,
            original=gold.original,
            replacement=gold.replacement,
            category=gold.category,
            confidence=0.95,
            tier="confirmed",
        )
        assert _match_gold_pred(gold, pred, text=row.text, strict=True)
        assert _match_gold_pred(gold, pred, text=row.text, strict=False)

