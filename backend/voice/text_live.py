"""Deterministic clean of ASR-A text for conversation captions and history (ADR-025)."""

from __future__ import annotations

from backend.analysis.pipeline import FILLER_TOKENS

# Doc 08 §2.2 — short real-word list (case-insensitive match).
_REAL_WORDS: frozenset[str] = frozenset(
    {
        "a",
        "i",
        "an",
        "in",
        "on",
        "at",
        "to",
        "so",
        "no",
        "go",
        "he",
        "we",
        "me",
        "my",
        "be",
        "do",
        "is",
        "it",
        "us",
        "or",
        "as",
        "of",
        "up",
        "by",
        "if",
        "am",
    }
)


def clean_text_live(raw: str) -> str:
    """Apply doc 08 §2.2 rules (1)–(3); empty result returns raw."""
    if not raw or not raw.strip():
        return raw

    tokens = raw.split()
    tokens = [t for t in tokens if t.lower() not in FILLER_TOKENS]

    i = 0
    while i < len(tokens):
        collapsed = False
        for run_len in (3, 2, 1):
            end = i + run_len * 2
            if end > len(tokens):
                continue
            left = [t.lower() for t in tokens[i : i + run_len]]
            right = [t.lower() for t in tokens[i + run_len : end]]
            if left == right:
                del tokens[i + run_len : end]
                collapsed = True
                break
        if not collapsed:
            i += 1

    kept: list[str] = []
    j = 0
    while j < len(tokens):
        tok = tokens[j]
        if tok.endswith("-"):
            j += 1
            continue
        if j + 1 < len(tokens):
            nxt = tokens[j + 1]
            low = tok.lower()
            nlow = nxt.lower()
            if (
                1 <= len(tok) <= 3
                and low not in _REAL_WORDS
                and nlow.startswith(low)
                and len(low) < len(nlow)
            ):
                j += 1
                continue
        kept.append(tok)
        j += 1

    out = " ".join(kept)
    return raw if not out.strip() else out