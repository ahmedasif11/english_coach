"""Dialect guard overlap demotion (T-007e)."""

from spikes.gec_diff import edit_overlaps_allowlist, find_phrase_spans
from spikes.gec_metrics import PredictedEdit
from spikes.run_gec_eval import dialect_guard_demote


def test_find_phrase_spans_different_to() -> None:
    text = "This is different to what I expected."
    spans = find_phrase_spans(text, "different to")
    assert len(spans) == 1
    start, end = spans[0]
    assert text[start:end].lower() == "different to"


def test_demote_edit_overlapping_different_to() -> None:
    sentence = "This is different to what I expected."
    edit = PredictedEdit(
        start=10,
        end=22,
        original="different to",
        replacement="different from",
        category="R:PREP",
        confidence=0.9,
        tier="confirmed",
    )
    assert dialect_guard_demote(sentence, edit) is True


def test_no_demote_unrelated_prep_near_at_the_weekend() -> None:
    sentence = "We stayed in London and went shopping at the weekend."
    edit = PredictedEdit(
        start=10,
        end=12,
        original="in",
        replacement="on",
        category="R:PREP",
        confidence=0.9,
        tier="confirmed",
    )
    assert dialect_guard_demote(sentence, edit) is False


def test_no_demote_in_without_allowlist_phrase() -> None:
    sentence = "She lives in Paris."
    edit = PredictedEdit(
        start=10,
        end=12,
        original="in",
        replacement="on",
        category="R:PREP",
        confidence=0.9,
        tier="confirmed",
    )
    assert dialect_guard_demote(sentence, edit) is False


def test_overlap_only_not_substring_of_phrase_word() -> None:
    """'to' alone must not demote via substring match on 'different to'."""
    sentence = "I want to leave now."
    edit = PredictedEdit(
        start=7,
        end=9,
        original="to",
        replacement="for",
        category="R:PREP",
        confidence=0.9,
        tier="confirmed",
    )
    assert dialect_guard_demote(sentence, edit) is False
    assert edit_overlaps_allowlist(sentence, edit.start, edit.end) is False
