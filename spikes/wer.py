"""Word error rate helpers for ASR spike reports."""

from __future__ import annotations

import re


def normalize_for_wer(text: str) -> str:
    """Lowercase, collapse whitespace, strip punctuation (keep apostrophes in words)."""
    lowered = text.lower()
    cleaned = re.sub(r"[^\w\s']", " ", lowered)
    return " ".join(cleaned.split())


def _edit_distance_words(ref: list[str], hyp: list[str]) -> int:
    if not ref:
        return len(hyp)
    if not hyp:
        return len(ref)
    rows = len(ref) + 1
    cols = len(hyp) + 1
    dist = [[0] * cols for _ in range(rows)]
    for i in range(rows):
        dist[i][0] = i
    for j in range(cols):
        dist[0][j] = j
    for i in range(1, rows):
        for j in range(1, cols):
            cost = 0 if ref[i - 1] == hyp[j - 1] else 1
            dist[i][j] = min(
                dist[i - 1][j] + 1,
                dist[i][j - 1] + 1,
                dist[i - 1][j - 1] + cost,
            )
    return dist[rows - 1][cols - 1]


def word_error_rate(reference: str, hypothesis: str) -> float:
    """
    Word-level WER in [0, inf); 0.0 = perfect match after normalisation.

    Empty reference with non-empty hypothesis counts as 1.0; both empty -> 0.0.
    """
    ref_words = normalize_for_wer(reference).split()
    hyp_words = normalize_for_wer(hypothesis).split()
    if not ref_words and not hyp_words:
        return 0.0
    if not ref_words:
        return 1.0
    errors = _edit_distance_words(ref_words, hyp_words)
    return errors / len(ref_words)
