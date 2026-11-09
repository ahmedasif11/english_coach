"""Token-level diff between learner text and corrected form (T-007c)."""

from __future__ import annotations

import difflib
import re
from dataclasses import dataclass
from typing import Literal

from spikes.gold_gec import GecEdit, GecRow

_WS_RE = re.compile(r"\s+")
_PUNCT_STRIP_RE = re.compile(r"[^\w\s]", re.UNICODE)

# Dialect / acceptable forms: demote edits only when they overlap these spans (T-007e).
DIALECT_ACCEPTABLE_PHRASES: tuple[str, ...] = (
    "different to",
    "in hospital",
    "on the underground",
    "at the weekend",
    "stood in the queue",
    "maths",
    "learnt",
    "amongst",
    "kinda",
    "gonna",
    "No worries",
)


def _normalize_replacement(text: str) -> str:
    return _WS_RE.sub(" ", text.strip().lower())


def normalize_sentence_for_compare(text: str) -> str:
    """Lowercase, collapse whitespace, strip punctuation for sentence-level match."""
    low = text.strip().lower()
    low = _PUNCT_STRIP_RE.sub("", low)
    return _WS_RE.sub(" ", low).strip()


def phrase_pattern(phrase: str) -> re.Pattern[str]:
    words = phrase.strip().split()
    inner = r"\s+".join(re.escape(w) for w in words)
    return re.compile(rf"(?<!\w){inner}(?!\w)", re.IGNORECASE)


def find_phrase_spans(sentence: str, phrase: str) -> list[tuple[int, int]]:
    return [(m.start(), m.end()) for m in phrase_pattern(phrase).finditer(sentence)]


def dialect_allowlist_spans(sentence: str) -> list[tuple[int, int]]:
    spans: list[tuple[int, int]] = []
    for phrase in DIALECT_ACCEPTABLE_PHRASES:
        spans.extend(find_phrase_spans(sentence, phrase))
    return spans


def edit_overlaps_allowlist(
    sentence: str,
    start: int,
    end: int,
) -> bool:
    for p_start, p_end in dialect_allowlist_spans(sentence):
        if start < p_end and p_start < end:
            return True
    return False


def _insert_replacement_at(text: str, pos: int, replacement: str) -> str:
    if not replacement:
        return text[:pos] + replacement + text[pos:]
    left = text[pos - 1] if pos > 0 else " "
    right = text[pos] if pos < len(text) else " "
    repl = replacement
    if left not in " \t\n" and not repl.startswith((" ", "\t")):
        repl = " " + repl
    if right not in " \t\n" and not repl.endswith((" ", "\t")):
        repl = repl + " "
    return text[:pos] + repl + text[pos:]


def apply_diff_edits(text: str, edits: list[DiffEdit]) -> str:
    """Apply diff-derived edits from highest start offset downward."""
    ordered = sorted(edits, key=lambda e: e.start, reverse=True)
    result = text
    for edit in ordered:
        if edit.end <= edit.start:
            result = _insert_replacement_at(result, edit.start, edit.replacement)
        elif edit.op == "M":
            result = result[: edit.start] + edit.replacement + result[edit.start :]
        else:
            result = result[: edit.start] + edit.replacement + result[edit.end :]
    return result

DiffOp = Literal["M", "R", "U"]

_TOKEN_RE = re.compile(r"\S+")
_PUNCT_ONLY_RE = re.compile(r"^[\W_]+$", re.UNICODE)


@dataclass(frozen=True)
class DiffEdit:
    start: int
    end: int
    original: str
    replacement: str
    op: DiffOp
    style: bool = False


def token_spans(text: str) -> list[tuple[str, int, int]]:
    return [(m.group(), m.start(), m.end()) for m in _TOKEN_RE.finditer(text)]


def _letters_lower(s: str) -> str:
    return "".join(ch.lower() for ch in s if ch.isalpha())


def is_style_change(original: str, replacement: str) -> bool:
    if original == replacement:
        return True
    if _letters_lower(original) == _letters_lower(replacement):
        if original.lower() != replacement.lower():
            return True
        if original.replace(original.strip(), "") != replacement.replace(replacement.strip(), ""):
            pass
    orig_letters = _letters_lower(original)
    repl_letters = _letters_lower(replacement)
    if orig_letters and orig_letters == repl_letters:
        return True
    if (_PUNCT_ONLY_RE.match(original) or _PUNCT_ONLY_RE.match(replacement)) and (
        orig_letters == repl_letters
    ):
        return True
    o_core = re.sub(r"[^\w]", "", original, flags=re.UNICODE).lower()
    r_core = re.sub(r"[^\w]", "", replacement, flags=re.UNICODE).lower()
    return bool(o_core) and o_core == r_core and original != replacement


def _anchor_insert(tokens_a: list[tuple[str, int, int]], i1: int) -> int:
    if i1 < len(tokens_a):
        return tokens_a[i1][1]
    if tokens_a:
        return tokens_a[-1][2]
    return 0


def _merge_ops(
    ops: list[tuple[str, int, int, int, int]],
    tokens_a: list[tuple[str, int, int]],
    tokens_b: list[tuple[str, int, int]],
) -> list[DiffEdit]:
    if not ops:
        return []

    grouped: list[list[tuple[str, int, int, int, int]]] = []
    current: list[tuple[str, int, int, int, int]] = []

    for tag, i1, i2, j1, j2 in ops:
        if tag == "equal":
            if current:
                grouped.append(current)
                current = []
            continue
        if not current:
            current = [(tag, i1, i2, j1, j2)]
        else:
            current.append((tag, i1, i2, j1, j2))
    if current:
        grouped.append(current)

    edits: list[DiffEdit] = []
    for group in grouped:
        i1 = group[0][1]
        i2 = group[-1][2]
        j1 = group[0][3]
        j2 = group[-1][4]

        orig_toks = tokens_a[i1:i2]
        repl_toks = tokens_b[j1:j2]
        original = " ".join(t[0] for t in orig_toks)
        replacement = " ".join(t[0] for t in repl_toks)

        tags = {g[0] for g in group}
        if "insert" in tags and "delete" not in tags and "replace" not in tags:
            pos = _anchor_insert(tokens_a, i1)
            op: DiffOp = "M"
            edits.append(
                DiffEdit(
                    start=pos,
                    end=pos,
                    original="",
                    replacement=replacement,
                    op=op,
                    style=False,
                )
            )
            continue

        if orig_toks:
            start = orig_toks[0][1]
            end = orig_toks[-1][2]
        else:
            pos = _anchor_insert(tokens_a, i1)
            start = end = pos

        if replacement and original:
            op = "R"
        elif original and not replacement:
            op = "U"
        else:
            op = "M"

        style = is_style_change(original, replacement) if original and replacement else False
        edits.append(
            DiffEdit(
                start=start,
                end=end,
                original=original,
                replacement=replacement,
                op=op,
                style=style,
            )
        )
    return edits


def derive_edits(text: str, corrected: str) -> list[DiffEdit]:
    if text == corrected:
        return []
    tokens_a = token_spans(text)
    tokens_b = token_spans(corrected)
    words_a = [t[0] for t in tokens_a]
    words_b = [t[0] for t in tokens_b]
    matcher = difflib.SequenceMatcher(None, words_a, words_b, autojunk=False)
    ops = matcher.get_opcodes()
    change_ops = [(tag, i1, i2, j1, j2) for tag, i1, i2, j1, j2 in ops if tag != "equal"]
    return _merge_ops(change_ops, tokens_a, tokens_b)


def canonical_edit_key(original: str, replacement: str) -> tuple[str, str]:
    return (_normalize_replacement(original), _normalize_replacement(replacement))


@dataclass(frozen=True)
class CanonicalGoldEdit:
    start: int
    end: int
    original: str
    replacement: str
    category: str
    op: DiffOp
    style: bool = False


def _span_overlap_len(a_start: int, a_end: int, b_start: int, b_end: int) -> int:
    lo = max(a_start, b_start)
    hi = min(a_end, b_end)
    return max(0, hi - lo)


def _is_zero_width_insertion(start: int, end: int, original: str) -> bool:
    return start == end and not original


def hand_span_token_padded(text: str, start: int, end: int) -> tuple[int, int]:
    """Expand a hand-labelled span by one token on each side (T-007f)."""
    spans = token_spans(text)
    if not spans:
        return start, end
    first_idx: int | None = None
    last_idx: int | None = None
    for i, (_tok, s, e) in enumerate(spans):
        if s < end and e > start:
            if first_idx is None:
                first_idx = i
            last_idx = i
    if first_idx is None:
        for i, (_tok, s, e) in enumerate(spans):
            if e <= start:
                first_idx = last_idx = i
            if s >= end:
                if first_idx is None:
                    first_idx = last_idx = i
                break
    if first_idx is None:
        return start, end
    lo = spans[max(0, first_idx - 1)][1]
    hi = spans[min(len(spans) - 1, last_idx + 1)][2]
    return lo, hi


def edit_spans_overlap(
    text: str,
    a_start: int,
    a_end: int,
    a_original: str,
    b_start: int,
    b_end: int,
    b_original: str,
) -> bool:
    """
    Overlap for aligning minimal diff edits with hand-labelled spans.
    Zero-width insertions match when the point lies in the padded hand span.
  """
    if _is_zero_width_insertion(a_start, a_end, a_original):
        lo, hi = hand_span_token_padded(text, b_start, b_end)
        return lo <= a_start <= hi
    if _is_zero_width_insertion(b_start, b_end, b_original):
        lo, hi = hand_span_token_padded(text, a_start, a_end)
        return lo <= b_start <= hi
    return a_start < b_end and b_start < a_end


def map_category_to_canonical(
    canonical: DiffEdit,
    hand_edits: list[GecEdit],
    text: str,
) -> str:
    best_cat = "R:OTHER"
    best_overlap = 0
    for hand in hand_edits:
        if not edit_spans_overlap(
            text,
            canonical.start,
            canonical.end,
            canonical.original,
            hand.start,
            hand.end,
            hand.original,
        ):
            continue
        ov = _span_overlap_len(canonical.start, canonical.end, hand.start, hand.end)
        if _is_zero_width_insertion(canonical.start, canonical.end, canonical.original):
            ov = max(ov, 1)
        if ov > best_overlap:
            best_overlap = ov
            best_cat = hand.category
        elif ov == best_overlap and hand.category:
            best_cat = hand.category
    if best_overlap <= 0 and hand_edits:
        c_key = canonical_edit_key(canonical.original, canonical.replacement)
        for hand in hand_edits:
            if canonical_edit_key(hand.original, hand.replacement) == c_key:
                return hand.category
    return best_cat


def canonical_gold_edits(row: GecRow) -> list[CanonicalGoldEdit]:
    derived = derive_edits(row.text, row.corrected)
    return [
        CanonicalGoldEdit(
            start=d.start,
            end=d.end,
            original=d.original,
            replacement=d.replacement,
            category=map_category_to_canonical(d, row.edits, row.text),
            op=d.op,
            style=d.style,
        )
        for d in derived
    ]


def category_family(category_id: str) -> str:
    parts = category_id.split(":")
    if len(parts) >= 3:
        return ":".join(parts[:2])
    return category_id


# T-007d: LLM picks TYPE only; OP (M/R/U) comes from the diff.
ERROR_TYPE_IDS: tuple[str, ...] = (
    "VERB:TENSE",
    "VERB:SVA",
    "VERB:FORM",
    "VERB",
    "DET",
    "PREP",
    "NOUN:NUM",
    "WO",
    "ADJ/ADV",
    "OTHER",
)


def strip_op_from_category(category_id: str) -> tuple[DiffOp, str]:
    """Map taxonomy id ``{op}:{type}`` to (op, type token for the classifier)."""
    parts = category_id.split(":", 1)
    if len(parts) != 2:
        return "R", "OTHER"
    op_raw, rest = parts[0], parts[1]
    op: DiffOp = op_raw if op_raw in ("M", "R", "U") else "R"
    if rest == "VERB" and op == "M":
        return op, "VERB"
    return op, rest


def category_id_from_op_type(
    op: DiffOp,
    type_id: str,
    taxonomy_ids: set[str],
) -> str:
    """Combine diff op + LLM type into a taxonomy category, else ``R:OTHER``."""
    if type_id not in ERROR_TYPE_IDS:
        return "R:OTHER"
    candidates: list[str] = []
    if op == "M" and type_id == "VERB":
        candidates.append("M:VERB")
    elif op == "M" and type_id == "DET":
        candidates.append("M:DET")
    elif op == "M" and type_id == "PREP":
        candidates.append("M:PREP")
    elif op == "U" and type_id == "DET":
        candidates.append("U:DET")
    elif op == "U" and type_id == "PREP":
        candidates.append("U:PREP")
    candidates.append(f"{op}:{type_id}")
    if op == "R" and type_id == "VERB":
        candidates.extend(["R:VERB:FORM", "R:VERB:TENSE", "R:VERB:SVA"])
    for cid in candidates:
        if cid in taxonomy_ids:
            return cid
    return "R:OTHER"


def lookup_diff_edit_by_pair(
    text: str,
    corrected: str,
    original: str,
    replacement: str,
    *,
    start: int,
    end: int,
) -> DiffEdit:
    key = canonical_edit_key(original, replacement)
    for d in derive_edits(text, corrected):
        if canonical_edit_key(d.original, d.replacement) == key:
            return d
    return DiffEdit(
        start=start,
        end=end,
        original=original,
        replacement=replacement,
        op="R",
    )
