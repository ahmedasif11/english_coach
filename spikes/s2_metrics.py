"""S2 read-aloud fidelity metrics (pure, unit-testable)."""

from __future__ import annotations

import functools
import re
from dataclasses import dataclass
from pathlib import Path
from typing import Literal

from spikes.wer import _edit_distance_words

_DIGIT_WORDS: dict[str, str] = {str(i): w for i, w in enumerate(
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
)}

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


def _tokenize_s2(text: str, *, expand_contractions: bool = True) -> list[str]:
    return normalize_s2_text(text, expand_contractions=expand_contractions).split()


def normalize_s2_text(text: str, *, expand_contractions: bool = True) -> str:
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


def s2_word_error_rate(reference: str, hypothesis: str) -> float:
    ref = normalize_s2_text(reference).split()
    hyp = normalize_s2_text(hypothesis).split()
    if not ref and not hyp:
        return 0.0
    if not ref:
        return 1.0
    errors = _edit_distance_words(ref, hyp)
    return errors / len(ref)


def word_error_rate_vs_read_text(read_text: str, hypothesis: str) -> float:
    """WER of ASR output vs what the speaker read (incl. deliberate errors)."""
    return s2_word_error_rate(read_text, hypothesis)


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
    ref_words = _tokenize_s2(ref_text, expand_contractions=expand_contractions)
    hyp_words = _tokenize_s2(hyp_text, expand_contractions=expand_contractions)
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


def divergence_candidates(transcript_a: str, transcript_b: str) -> list[DivergenceCandidate]:
    """Word spans where aligned A and B disagree (indices are into normalised A words)."""
    ops = align_words(transcript_a, transcript_b)
    candidates: list[DivergenceCandidate] = []
    i = 0
    while i < len(ops):
        if ops[i].kind == "match":
            i += 1
            continue
        start = ops[i].ref_index if ops[i].ref_index is not None else 0
        a_chunk: list[str] = []
        b_chunk: list[str] = []
        ref_end = start
        while i < len(ops) and ops[i].kind != "match":
            op = ops[i]
            if op.ref_word:
                a_chunk.append(op.ref_word)
                ref_end = max(ref_end, (op.ref_index or 0) + 1)
            if op.hyp_word:
                b_chunk.append(op.hyp_word)
            i += 1
        candidates.append(
            DivergenceCandidate(
                ref_start=start,
                ref_end=max(ref_end, start + 1),
                a_words=tuple(a_chunk),
                b_words=tuple(b_chunk),
            )
        )
    return candidates


def read_word_indices_for_planted(
    read_text: str,
    error_start: int,
    error_end: int,
) -> tuple[int, int]:
    return _char_span_to_word_range(read_text, error_start, error_end)


def planted_a_word_span(
    read_text: str,
    asr_a: str,
    *,
    error_start: int,
    error_end: int,
) -> tuple[int, int]:
    """Map planted read-token span to normalised A word index span via read↔A alignment."""
    read_w0, read_w1 = read_word_indices_for_planted(read_text, error_start, error_end)
    ops = align_words(read_text, asr_a, expand_contractions=False)
    a_indices: list[int] = []
    for op in ops:
        if (
            op.ref_index is not None
            and read_w0 <= op.ref_index < read_w1
            and op.hyp_index is not None
        ):
            a_indices.append(op.hyp_index)
    if not a_indices:
        return read_w0, read_w1
    return min(a_indices), max(a_indices) + 1


def _char_span_to_word_range(text: str, start: int, end: int) -> tuple[int, int]:
    words = text.split()
    cursor = 0
    w_start: int | None = None
    w_end: int | None = None
    for idx, word in enumerate(words):
        word_start = text.find(word, cursor)
        word_end = word_start + len(word)
        cursor = word_end
        if w_start is None and word_end > start:
            w_start = idx
        if word_start < end:
            w_end = idx + 1
    if w_start is None:
        w_start = 0
    if w_end is None:
        w_end = len(words)
    return w_start, w_end


def preserved_by_asr_a(
    read_text: str,
    asr_a: str,
    *,
    error_original: str,
    error_start: int,
    error_end: int,
) -> bool:
    """Planted erroneous token(s) appear at the aligned position in A vs read text."""
    w_start, w_end = _char_span_to_word_range(read_text, error_start, error_end)
    planted_tokens = _tokenize_s2(error_original, expand_contractions=False)
    if not planted_tokens:
        return False
    hyp_words = _tokenize_s2(asr_a, expand_contractions=False)
    ops = align_words(read_text, asr_a, expand_contractions=False)
    hyp_aligned: list[str] = []
    for op in ops:
        if (
            op.ref_index is not None
            and w_start <= op.ref_index < w_end
            and op.hyp_word is not None
        ):
            hyp_aligned.append(op.hyp_word)
    if hyp_aligned:
        return hyp_aligned == planted_tokens
    if w_end <= len(hyp_words):
        return hyp_words[w_start:w_end] == planted_tokens
    return False


def candidate_overlaps_planted(
    candidate: DivergenceCandidate,
    *,
    a_span: tuple[int, int],
) -> bool:
    a0, a1 = a_span
    return not (candidate.ref_end <= a0 or candidate.ref_start >= a1)


def b_shows_erroneous_form(
    candidate: DivergenceCandidate,
    *,
    error_original: str,
) -> bool:
    planted = normalize_s2_text(error_original).split()
    if not planted:
        return False
    b_norm = [normalize_s2_text(w) for w in candidate.b_words]
    planted_norm = [normalize_s2_text(w) for w in planted]
    for i in range(len(b_norm) - len(planted_norm) + 1):
        if b_norm[i : i + len(planted_norm)] == planted_norm:
            return True
    joined = normalize_s2_text(" ".join(candidate.b_words))
    return normalize_s2_text(error_original) in joined.split()


def surfaced_error(
    read_text: str,
    asr_a: str,
    asr_b: str,
    *,
    error_original: str,
    error_start: int,
    error_end: int,
) -> bool:
    if preserved_by_asr_a(
        read_text,
        asr_a,
        error_original=error_original,
        error_start=error_start,
        error_end=error_end,
    ):
        return True
    a_span = planted_a_word_span(
        read_text, asr_a, error_start=error_start, error_end=error_end
    )
    for cand in kept_divergence_candidates(asr_a, asr_b):
        if not candidate_overlaps_planted(cand, a_span=a_span):
            continue
        if b_shows_erroneous_form(cand, error_original=error_original):
            return True
    return False


def aggregate_rates(
    *,
    planted_surfaced: int,
    planted_total: int,
    preserved: int,
    candidates_total: int,
    false_candidates: int,
    control_candidates: int,
) -> dict[str, float | None]:
    surfacing = planted_surfaced / planted_total if planted_total else None
    preservation = preserved / planted_total if planted_total else None
    false_rate = (
        false_candidates / candidates_total if candidates_total else None
    )
    return {
        "a_preservation_rate": preservation,
        "a_b_surfacing_rate": surfacing,
        "false_candidate_rate": false_rate,
        "control_candidate_count": float(control_candidates),
    }


# Re-export base WER for tests comparing normalisation choice
s2_wer = word_error_rate_vs_read_text

# --- ASR-A vs ASR-B divergence filter (doc 08 §3) ---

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
    """Dictionary word or learner-plausible stem+regular-suffix form."""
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
class FilteredCandidate:
    candidate: DivergenceCandidate
    kept: bool
    reason: str

    @property
    def a_span(self) -> str:
        return " ".join(self.candidate.a_words) if self.candidate.a_words else "∅"

    @property
    def b_span(self) -> str:
        return " ".join(self.candidate.b_words) if self.candidate.b_words else "∅"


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


def kept_divergence_candidates(
    transcript_a: str,
    transcript_b: str,
    *,
    vocab: frozenset[str] | None = None,
) -> list[DivergenceCandidate]:
    raw = divergence_candidates(transcript_a, transcript_b)
    return [fc.candidate for fc in filter_divergence_candidates(raw, vocab=vocab) if fc.kept]
