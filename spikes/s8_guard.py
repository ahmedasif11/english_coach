"""Deterministic guard for S8 better-way rewrites (FR-027 spike)."""

from __future__ import annotations

import re
from dataclasses import dataclass

from spikes.gec_diff import derive_edits, normalize_sentence_for_compare, token_spans
from spikes.s2_metrics import is_function_word

# Owner sets the production cap in T-085; spike labels this estimate only.
MAX_TOKEN_EDIT_DISTANCE_E: int = 8

_WS_RE = re.compile(r"\s+")
_TOKEN_CLEAN_RE = re.compile(r"[^a-z0-9']+", re.IGNORECASE)
_NUMBER_RE = re.compile(r"\b\d+(?:\.\d+)?\b")
_LEMMA_SUFFIXES: tuple[str, ...] = ("ies", "ied", "ing", "ed", "es", "s", "er", "est", "ly")

_REJECT_REASONS = (
    "unchanged",
    "content_lemma_dropped",
    "token_edit_distance",
    "corrector_like",
    "added_fact",
)


@dataclass(frozen=True)
class GuardVerdict:
    ok: bool
    reasons: tuple[str, ...]
    token_edit_distance: int


def crude_lemma(token: str) -> str:
    """Stdlib-only rough lemma (no spaCy/simplemma in the spike)."""
    t = _TOKEN_CLEAN_RE.sub("", token.lower())
    if not t:
        return ""
    for suf in _LEMMA_SUFFIXES:
        if len(t) > len(suf) + 2 and t.endswith(suf):
            stem = t[: -len(suf)]
            if len(stem) >= 2:
                return stem
    return t


def content_word_lemmas(text: str) -> frozenset[str]:
    lemmas: set[str] = set()
    for tok, _, _ in token_spans(text):
        bare = tok.strip().lower()
        if not bare or is_function_word(bare):
            continue
        lemma = crude_lemma(bare)
        if lemma:
            lemmas.add(lemma)
    return frozenset(lemmas)


def content_lemmas_kept(original: str, rewrite: str) -> bool:
    orig = content_word_lemmas(original)
    if not orig:
        return True
    new = content_word_lemmas(rewrite)
    return orig.issubset(new)


def token_words(text: str) -> list[str]:
    return [m.group().lower() for m in re.finditer(r"\S+", text)]


def token_edit_distance(original: str, rewrite: str) -> int:
    a = token_words(original)
    b = token_words(rewrite)
    if not a:
        return len(b)
    if not b:
        return len(a)
    rows = len(a) + 1
    cols = len(b) + 1
    dist = [[0] * cols for _ in range(rows)]
    for i in range(rows):
        dist[i][0] = i
    for j in range(cols):
        dist[0][j] = j
    for i in range(1, rows):
        for j in range(1, cols):
            cost = 0 if a[i - 1] == b[j - 1] else 1
            dist[i][j] = min(dist[i - 1][j] + 1, dist[i][j - 1] + 1, dist[i - 1][j - 1] + cost)
    return dist[rows - 1][cols - 1]


def _edit_involves_content_word(edit: object) -> bool:
    original = getattr(edit, "original", "")
    replacement = getattr(edit, "replacement", "")
    for part in (original, replacement):
        for word in part.split():
            bare = word.strip().lower()
            if bare and not is_function_word(bare):
                return True
    return False


def has_corrector_edits(original: str, rewrite: str) -> bool:
    """
    Reject grammar-only tweaks: edits touch only function words / inflection glue
  (e.g. article insertion) — the corrector's job, not a better-way suggestion.
    """
    if normalize_sentence_for_compare(original) == normalize_sentence_for_compare(rewrite):
        return False
    edits = [e for e in derive_edits(original, rewrite) if not e.style]
    if not edits:
        return False
    if content_word_lemmas(original) != content_word_lemmas(rewrite):
        return False
    return all(not _edit_involves_content_word(e) for e in edits)


def extract_numbers(text: str) -> frozenset[str]:
    return frozenset(_NUMBER_RE.findall(text.lower()))


def proper_name_tokens(text: str) -> frozenset[str]:
    names: set[str] = set()
    spans = token_spans(text)
    for i, (tok, start, _end) in enumerate(spans):
        if not re.fullmatch(r"[A-Z][a-z]+(?:'[a-z]+)?", tok):
            continue
        if i == 0:
            continue
        prefix = text[:start].rstrip()
        if prefix.endswith((".", "!", "?")):
            continue
        names.add(tok.lower())
    return frozenset(names)


def no_added_facts(original: str, rewrite: str) -> bool:
    if not extract_numbers(rewrite).issubset(extract_numbers(original)):
        return False
    return proper_name_tokens(rewrite).issubset(proper_name_tokens(original))


def validate_rewrite_guard(
    original: str,
    rewrite: str,
    *,
    max_token_edit_distance: int = MAX_TOKEN_EDIT_DISTANCE_E,
) -> GuardVerdict:
    reasons: list[str] = []
    norm_o = _WS_RE.sub(" ", original.strip())
    norm_r = _WS_RE.sub(" ", rewrite.strip())
    if norm_o.lower() == norm_r.lower():
        reasons.append("unchanged")
    if not content_lemmas_kept(original, rewrite):
        reasons.append("content_lemma_dropped")
    dist = token_edit_distance(original, rewrite)
    if dist > max_token_edit_distance:
        reasons.append("token_edit_distance")
    if has_corrector_edits(original, rewrite):
        reasons.append("corrector_like")
    if not no_added_facts(original, rewrite):
        reasons.append("added_fact")
    return GuardVerdict(
        ok=len(reasons) == 0,
        reasons=tuple(reasons),
        token_edit_distance=dist,
    )


__all__ = [
    "GuardVerdict",
    "MAX_TOKEN_EDIT_DISTANCE_E",
    "content_lemmas_kept",
    "content_word_lemmas",
    "crude_lemma",
    "has_corrector_edits",
    "no_added_facts",
    "token_edit_distance",
    "validate_rewrite_guard",
]