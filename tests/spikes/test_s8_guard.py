"""Unit tests for S8 deterministic rewrite guard."""

from __future__ import annotations

import pytest

from spikes.s8_guard import (
    GuardVerdict,
    content_lemmas_kept,
    has_corrector_edits,
    no_added_facts,
    token_edit_distance,
    validate_rewrite_guard,
)


def test_content_lemmas_kept_subset() -> None:
    orig = "I will inform to you about the schedule tomorrow."
    good = "I will inform you about the schedule tomorrow."
    assert content_lemmas_kept(orig, good)
    bad = "I will tell you about the schedule tomorrow."
    assert not content_lemmas_kept(orig, bad)


def test_token_edit_distance_cap_rejects_large_paraphrase() -> None:
    orig = "I will do a call to you tomorrow evening regarding the update."
    far = "Tomorrow evening I plan to phone you about the progress report."
    verdict = validate_rewrite_guard(orig, far, max_token_edit_distance=3)
    assert not verdict.ok
    assert "token_edit_distance" in verdict.reasons


def test_no_added_numbers_or_names() -> None:
    orig = "I met Ahmed at the office yesterday."
    with_name = "I met Ahmed and Sara at the office yesterday."
    assert not no_added_facts(orig, with_name)
    with_num = "I met Ahmed at the office 2 days ago."
    assert not no_added_facts(orig, with_num)
    safe = "I met Ahmed at the office yesterday afternoon."
    assert no_added_facts(orig, safe)


def test_corrector_like_article_only_rejected() -> None:
    orig = "She is working in head office since Monday."
    grammar_fix = "She is working in the head office since Monday."
    assert has_corrector_edits(orig, grammar_fix)
    verdict = validate_rewrite_guard(orig, grammar_fix)
    assert not verdict.ok
    assert "corrector_like" in verdict.reasons


def test_naturalness_collocation_not_corrector_like() -> None:
    orig = "I will do a call to you after the meeting."
    rewrite = "I will call you after the meeting."
    assert not has_corrector_edits(orig, rewrite)
    verdict = validate_rewrite_guard(orig, rewrite, max_token_edit_distance=8)
    assert verdict.ok, verdict.reasons


def test_unchanged_rewrite_rejected() -> None:
    s = "Kindly adjust the same in your records."
    verdict = validate_rewrite_guard(s, s)
    assert not verdict.ok
    assert "unchanged" in verdict.reasons


@pytest.mark.parametrize(
    ("original", "rewrite", "expect_ok"),
    [
        (
            "I will do a call to you after the meeting.",
            "I will call you after the meeting.",
            True,
        ),
        (
            "Kindly do one needful thing before noon.",
            "Kindly do one necessary thing before noon.",
            False,
        ),
    ],
)
def test_validate_guard_cases(original: str, rewrite: str, expect_ok: bool) -> None:
    verdict = validate_rewrite_guard(original, rewrite, max_token_edit_distance=8)
    assert verdict.ok is expect_ok


def test_guard_verdict_is_frozen_dataclass() -> None:
    v = GuardVerdict(ok=True, reasons=(), token_edit_distance=0)
    assert v.ok
    assert token_edit_distance("a b", "a c") == 1