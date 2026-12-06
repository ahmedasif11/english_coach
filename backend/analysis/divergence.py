"""ASR-A vs ASR-B divergence filter (doc 08 §3); ported from spikes/s2_metrics.py."""

from __future__ import annotations

import functools
import math
import re
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Literal

_DIGIT_WORDS: dict[str, str] = {
    str(i): w
    for i, w in enumerate(
        [
            "zero",
            "one",
            "two",
            "three",
            "four",
            "five",
            "six",
            "seven",
            "eight",
            "nine",
            "ten",
            "eleven",
            "twelve",
            "thirteen",
            "fourteen",
            "fifteen",
            "sixteen",
            "seventeen",
            "eighteen",
            "nineteen",
            "twenty",
        ]
    )
}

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

_DICT_PATH = Path("/usr/share/dict/american-english")

_EXTRA_VOCAB: frozenset[str] = frozenset(
    {
        "doesn't",
        "don't",
        "didn't",
        "isn't",
        "aren't",
        "wasn't",
        "weren't",
        "haven't",
        "hasn't",
        "hadn't",
        "won't",
        "can't",
        "couldn't",
        "wouldn't",
        "shouldn't",
        "let's",
        "i'm",
        "you're",
        "they're",
        "we're",
        "he's",
        "she's",
        "it's",
        "i've",
        "you've",
        "karachi",
        "informations",
        "advices",
    }
)

_FUNCTION_WORDS: frozenset[str] = frozenset(
    {
        "a",
        "an",
        "the",
        "to",
        "of",
        "in",
        "on",
        "at",
        "by",
        "for",
        "from",
        "with",
        "about",
        "as",
        "into",
        "through",
        "after",
        "before",
        "between",
        "under",
        "over",
        "up",
        "down",
        "off",
        "out",
        "than",
        "that",
        "this",
        "these",
        "those",
        "i",
        "me",
        "my",
        "mine",
        "you",
        "your",
        "yours",
        "he",
        "him",
        "his",
        "she",
        "her",
        "hers",
        "it",
        "its",
        "we",
        "us",
        "our",
        "ours",
        "they",
        "them",
        "their",
        "theirs",
        "who",
        "whom",
        "whose",
        "which",
        "what",
        "where",
        "when",
        "why",
        "how",
        "and",
        "or",
        "but",
        "if",
        "so",
        "because",
        "while",
        "although",
        "though",
        "be",
        "am",
        "is",
        "are",
        "was",
        "were",
        "been",
        "being",
        "have",
        "has",
        "had",
        "having",
        "do",
        "does",
        "did",
        "doing",
        "will",
        "would",
        "shall",
        "should",
        "may",
        "might",
        "must",
        "can",
        "could",
        "not",
    }
)

_IRREGULAR_GROUPS: tuple[frozenset[str], ...] = (
    frozenset({"go", "goes", "going", "went", "gone"}),
    frozenset({"do", "does", "doing", "did", "done"}),
    frozenset({"have", "has", "having", "had"}),
    frozenset({"be", "am", "is", "are", "was", "were", "been", "being"}),
    frozenset({"know", "knows", "knowing", "knew", "known"}),
    frozenset({"meet", "meets", "meeting", "met"}),
    frozenset({"tell", "tells", "telling", "told"}),
    frozenset({"get", "gets", "getting", "got", "gotten"}),
    frozenset({"see", "sees", "seeing", "saw", "seen"}),
)

_INFLECTION_SUFFIXES: frozenset[str] = frozenset({"s", "es", "ed", "d", "ing", "er", "est"})

_LEARNER_EXTRA_NONSTANDARD: frozenset[str] = frozenset(
    {
        "advices",
        "informations",
        "furnitures",
        "peoples",
        "childs",
        "goed",
        "buyed",
    }
)

_REGULAR_SUFFIXES_FOR_STEM: tuple[str, ...] = ("es", "s", "ed", "d", "ing", "er", "est")


def normalize(text: str, *, expand_contractions: bool = True) -> str:
    """Lowercase, strip punctuation, optional contraction expand, digits 0-20 -> words."""
    lowered = text.lower()
    cleaned = re.sub(r"[^\w\s']", " ", lowered)
    tokens = cleaned.split()
    out: list[str] = []
    for tok in tokens:
        if expand_contractions and tok in _CONTRACTIONS:
            out.extend(_CONTRACTIONS[tok].split())
            continue
        if tok.isdigit() and tok in _DIGIT_WORDS:
            out.append(_DIGIT_WORDS[tok])
            continue
        out.append(tok)
    return " ".join(out)


def _tokenize(text: str, *, expand_contractions: bool = True) -> list[str]:
    return normalize(text, expand_contractions=expand_contractions).split()


@functools.lru_cache(maxsize=1)
def english_vocab() -> frozenset[str]:
    words: set[str] = set(_EXTRA_VOCAB)
    if _DICT_PATH.is_file():
        for line in _DICT_PATH.read_text(encoding="utf-8", errors="replace").splitlines():
            w = line.strip().lower()
            if w:
                words.add(w)
                if "'" in w:
                    words.add(w.replace("'", ""))
    return frozenset(words)


def is_real_word(token: str, *, vocab: frozenset[str] | None = None) -> bool:
    v = vocab or english_vocab()
    t = token.lower().strip()
    if not t:
        return False
    if t in v:
        return True
    if t.endswith("'s") and t[:-2] in v:
        return True
    return t.replace("'", "") in v


def is_plausible_b_word(token: str, *, vocab: frozenset[str] | None = None) -> bool:
    v = vocab or english_vocab()
    t = token.lower().strip()
    if not t:
        return False
    if is_real_word(t, vocab=v):
        return True
    if t in _LEARNER_EXTRA_NONSTANDARD:
        return True
    for suf in _REGULAR_SUFFIXES_FOR_STEM:
        if len(t) > len(suf) + 2 and t.endswith(suf):
            stem = t[: -len(suf)]
            if stem in v:
                return True
    return False


def _char_edit_distance(a: str, b: str) -> int:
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


def _space_free_span(words: tuple[str, ...]) -> str:
    joined = "".join(words).lower()
    return joined.replace("'", "").replace(" ", "")


def _drop_compound_or_spacing(a_words: tuple[str, ...], b_words: tuple[str, ...]) -> str | None:
    af = _space_free_span(a_words)
    bf = _space_free_span(b_words)
    if af == bf:
        return "compound_or_spacing"
    if _char_edit_distance(af, bf) <= 1:
        return "near_spelling_compound"
    return None


def is_function_word(token: str) -> bool:
    return token.lower() in _FUNCTION_WORDS


def is_inflection_pair(a: str, b: str) -> bool:
    la, lb = a.lower(), b.lower()
    if la == lb:
        return False
    for group in _IRREGULAR_GROUPS:
        if la in group and lb in group:
            return True
    for suf in ("es", "s", "ed", "d", "ing", "er", "est"):
        if la + suf == lb or lb + suf == la:
            return True
    common = 0
    for ca, cb in zip(la, lb, strict=False):
        if ca == cb:
            common += 1
        else:
            break
    if common < 3:
        return False
    sa, sb = la[common:], lb[common:]
    return sa in _INFLECTION_SUFFIXES or sb in _INFLECTION_SUFFIXES


def _keep_function_or_inflection(
    a_words: tuple[str, ...],
    b_words: tuple[str, ...],
) -> str | None:
    a_tokens = tuple(w.lower() for w in a_words)
    b_tokens = tuple(w.lower() for w in b_words)

    if a_tokens and b_tokens and sorted(a_tokens) == sorted(b_tokens) and a_tokens != b_tokens:
        return "function_reorder"

    if len(a_tokens) == 1 and len(b_tokens) == 1:
        if is_inflection_pair(a_tokens[0], b_tokens[0]):
            return "inflection"
        if is_function_word(a_tokens[0]) and is_function_word(b_tokens[0]) and a_tokens != b_tokens:
            return "function_subst"
        if is_function_word(a_tokens[0]) or is_function_word(b_tokens[0]):
            return "function_subst"

    if not a_tokens and b_tokens and all(is_function_word(w) for w in b_tokens):
        return "function_insert"
    if not b_tokens and a_tokens and all(is_function_word(w) for w in a_tokens):
        return "function_delete"

    if (
        a_tokens
        and b_tokens
        and len(a_tokens) == len(b_tokens)
        and any(x != y for x, y in zip(a_tokens, b_tokens, strict=True))
    ) and all(
        is_function_word(x) and is_function_word(y)
        for x, y in zip(a_tokens, b_tokens, strict=True)
    ):
        return "function_subst"

    if len(a_tokens) == len(b_tokens) and len(a_tokens) > 1:
        for at, bt in zip(a_tokens, b_tokens, strict=True):
            if at != bt and (
                is_function_word(at) or is_function_word(bt) or is_inflection_pair(at, bt)
            ):
                return "mixed_function_inflection"

    return None


@dataclass(frozen=True)
class WordAlignOp:
    kind: Literal["match", "subst", "insert", "delete"]
    ref_word: str | None
    hyp_word: str | None
    ref_index: int | None
    hyp_index: int | None


def align_words(
    ref_text: str,
    hyp_text: str,
    *,
    expand_contractions: bool = True,
) -> list[WordAlignOp]:
    ref_words = _tokenize(ref_text, expand_contractions=expand_contractions)
    hyp_words = _tokenize(hyp_text, expand_contractions=expand_contractions)
    rows = len(ref_words) + 1
    cols = len(hyp_words) + 1
    dist = [[0] * cols for _ in range(rows)]
    back: list[list[str]] = [[""] * cols for _ in range(rows)]
    for i in range(rows):
        dist[i][0] = i
        back[i][0] = "up"
    for j in range(cols):
        dist[0][j] = j
        back[0][j] = "left"
    back[0][0] = "done"
    for i in range(1, rows):
        for j in range(1, cols):
            cost = 0 if ref_words[i - 1] == hyp_words[j - 1] else 1
            opts = (
                (dist[i - 1][j] + 1, "up"),
                (dist[i][j - 1] + 1, "left"),
                (dist[i - 1][j - 1] + cost, "diag"),
            )
            dist[i][j], back[i][j] = min(opts, key=lambda x: x[0])
    ops: list[WordAlignOp] = []
    i, j = rows - 1, cols - 1
    while i > 0 or j > 0:
        move = back[i][j]
        if move == "diag":
            rw, hw = ref_words[i - 1], hyp_words[j - 1]
            kind: Literal["match", "subst"] = "match" if rw == hw else "subst"
            ops.append(
                WordAlignOp(kind=kind, ref_word=rw, hyp_word=hw, ref_index=i - 1, hyp_index=j - 1)
            )
            i -= 1
            j -= 1
        elif move == "up":
            ops.append(
                WordAlignOp(
                    kind="delete",
                    ref_word=ref_words[i - 1],
                    hyp_word=None,
                    ref_index=i - 1,
                    hyp_index=None,
                )
            )
            i -= 1
        else:
            ops.append(
                WordAlignOp(
                    kind="insert",
                    ref_word=None,
                    hyp_word=hyp_words[j - 1],
                    ref_index=None,
                    hyp_index=j - 1,
                )
            )
            j -= 1
    ops.reverse()
    return ops


@dataclass(frozen=True)
class DivergenceCandidate:
    ref_start: int
    ref_end: int
    a_words: tuple[str, ...]
    b_words: tuple[str, ...]
    hyp_start: int = 0
    hyp_end: int = 0


def divergence_candidates(transcript_a: str, transcript_b: str) -> list[DivergenceCandidate]:
    ops = align_words(transcript_a, transcript_b)
    candidates: list[DivergenceCandidate] = []
    i = 0
    while i < len(ops):
        if ops[i].kind == "match":
            i += 1
            continue
        a_chunk: list[str] = []
        b_chunk: list[str] = []
        ref_indices: list[int] = []
        hyp_indices: list[int] = []
        while i < len(ops) and ops[i].kind != "match":
            op = ops[i]
            if op.ref_word:
                a_chunk.append(op.ref_word)
            if op.hyp_word:
                b_chunk.append(op.hyp_word)
            if op.ref_index is not None:
                ref_indices.append(op.ref_index)
            if op.hyp_index is not None:
                hyp_indices.append(op.hyp_index)
            i += 1
        if ref_indices:
            ref_start = min(ref_indices)
            ref_end = max(ref_indices) + 1
        elif hyp_indices:
            ref_start = min(hyp_indices)
            ref_end = ref_start
        else:
            ref_start = 0
            ref_end = 0
        if hyp_indices:
            hyp_start = min(hyp_indices)
            hyp_end = max(hyp_indices) + 1
        else:
            hyp_start = 0
            hyp_end = 0
        candidates.append(
            DivergenceCandidate(
                ref_start=ref_start,
                ref_end=ref_end,
                a_words=tuple(a_chunk),
                b_words=tuple(b_chunk),
                hyp_start=hyp_start,
                hyp_end=hyp_end,
            )
        )
    return candidates


@dataclass(frozen=True)
class FilteredCandidate:
    candidate: DivergenceCandidate
    kept: bool
    reason: str


def classify_divergence_candidate(
    candidate: DivergenceCandidate,
    *,
    vocab: frozenset[str] | None = None,
) -> FilteredCandidate:
    keep = _keep_function_or_inflection(candidate.a_words, candidate.b_words)
    if keep:
        return FilteredCandidate(candidate=candidate, kept=True, reason=f"keep:{keep}")

    drop = _drop_compound_or_spacing(candidate.a_words, candidate.b_words)
    if drop:
        return FilteredCandidate(candidate=candidate, kept=False, reason=f"drop:{drop}")

    for word in candidate.b_words:
        if not is_plausible_b_word(word, vocab=vocab):
            return FilteredCandidate(candidate=candidate, kept=False, reason="drop:b_nonword")

    return FilteredCandidate(
        candidate=candidate,
        kept=False,
        reason="drop:not_function_or_inflection",
    )


def filter_divergence_candidates(
    candidates: list[DivergenceCandidate],
    *,
    vocab: frozenset[str] | None = None,
) -> list[FilteredCandidate]:
    return [classify_divergence_candidate(c, vocab=vocab) for c in candidates]


def mean_numeric_conf(words: list[dict[str, Any]], start: int, end: int) -> float | None:
    """Mean confidence over word indices [start, end); None if no numeric conf in span."""
    if start < 0 or end <= start:
        return None
    total = 0.0
    count = 0
    for i in range(start, min(end, len(words))):
        raw = words[i].get("conf")
        if raw is None:
            continue
        try:
            val = float(raw)
        except (TypeError, ValueError):
            continue
        if math.isnan(val):
            continue
        total += val
        count += 1
    if count == 0:
        return None
    return total / count


def apply_confidence_gate(
    filtered: list[FilteredCandidate],
    *,
    a_words_json: list[dict[str, Any]],
    b_words: list[dict[str, Any]],
    floor: float,
    unaligned: bool,
) -> tuple[list[FilteredCandidate], str]:
    """Return survivors after conf gate and turn-level conf_gate label."""
    if unaligned:
        return filtered, "unaligned"

    had_no_conf = False
    survivors: list[FilteredCandidate] = []
    for fc in filtered:
        if not fc.kept:
            survivors.append(fc)
            continue
        cand = fc.candidate
        a_mean = mean_numeric_conf(a_words_json, cand.ref_start, cand.ref_end)
        b_mean = mean_numeric_conf(b_words, cand.hyp_start, cand.hyp_end)
        if a_mean is None or b_mean is None:
            had_no_conf = True
            survivors.append(fc)
            continue
        if a_mean < floor and b_mean < floor:
            survivors.append(
                FilteredCandidate(
                    candidate=cand,
                    kept=False,
                    reason="drop:low_conf",
                )
            )
        else:
            survivors.append(fc)

    if not any(fc.kept for fc in survivors):
        return survivors, "ok"
    conf_gate = "no_conf" if had_no_conf else "ok"
    return survivors, conf_gate
