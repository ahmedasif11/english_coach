"""S5 minimal-pair pronunciation scoring (pure)."""

from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Literal

S5Take = Literal["careful", "planted"]

# Equivalence for recogniser variants only (never merge contrast targets ɪ vs iː, æ vs ɛ, etc.)
_PHONE_EQUIV: dict[str, str] = {
    "r": "ɹ",
    "ɹ": "ɹ",
    "g": "ɡ",
    "ɡ": "ɡ",
    "e": "ɛ",
    "ɛ": "ɛ",
    "a": "æ",
    "æ": "æ",
    "i": "ɪ",
    "ɪ": "ɪ",
    "o": "oʊ",
    "oʊ": "oʊ",
    "u": "u",
    "ʊ": "ʊ",
    "ŋ": "ŋ",
    "n": "n",
    "t": "t",
    "d": "d",
    "s": "s",
    "z": "z",
    "θ": "θ",
    "ð": "ð",
    "ʃ": "ʃ",
    "ʒ": "ʒ",
    "dʒ": "dʒ",
    "j": "dʒ",
    "w": "w",
    "v": "v",
    "l": "l",
    "k": "k",
    "p": "p",
    "b": "b",
    "m": "m",
    "h": "h",
    "f": "f",
}

CARRIER_PHONES_IPA = ("aɪ", "s", "eɪ", "ə", "ɡ", "ɛ", "n")

_LEN_STRIP = str.maketrans("", "", "ːˈˌ")


def normalize_phone_symbol(phone: str, *, strip_length: bool = False) -> str:
    p = phone.strip().lower().translate(_LEN_STRIP if strip_length else _LEN_STRIP)
    return _PHONE_EQUIV.get(p, p)


def normalize_phone_sequence(
    phones: list[str],
    *,
    strip_non_target_length: bool = True,
) -> list[str]:
    out: list[str] = []
    for ph in phones:
        base = ph.translate(_LEN_STRIP) if strip_non_target_length else ph
        out.append(normalize_phone_symbol(base))
    return out


def parse_substitute(substitute: str) -> tuple[str, str | None]:
    if substitute.startswith("insert:"):
        return "insert", substitute.split(":", 1)[1]
    if substitute.startswith("delete:"):
        return "delete", substitute.split(":", 1)[1]
    return "replace", substitute


def tokenize_espeak_phones(raw: str) -> list[str]:
    cleaned = raw.replace("|", " ")
    cleaned = re.sub(r"\s+", " ", cleaned.strip())
    if not cleaned:
        return []
    parts = re.findall(
        r"dʒ|tʃ|aɪ|eɪ|oʊ|ɑɹ|ɝ|[a-zɹɡæɛɪʊθðʒŋ]",
        cleaned,
        flags=re.IGNORECASE,
    )
    return [p.lower() for p in parts]


_MULTI_IPA = ("dʒ", "tʃ", "aɪ", "eɪ", "oʊ", "ɑɹ", "ɝ")


def _split_ipa_symbols(ipa: str) -> list[str]:
    text = ipa.translate(_LEN_STRIP).lower()
    out: list[str] = []
    i = 0
    while i < len(text):
        hit = False
        for chunk in _MULTI_IPA:
            if text.startswith(chunk, i):
                out.append(chunk)
                i += len(chunk)
                hit = True
                break
        if not hit:
            out.append(text[i])
            i += 1
    return out


def align_phone_lists(expected: list[str], heard: list[str]) -> list[tuple[str | None, str | None]]:
    rows = len(expected) + 1
    cols = len(heard) + 1
    dist = [[0] * cols for _ in range(rows)]
    back = [[""] * cols for _ in range(rows)]
    for i in range(rows):
        dist[i][0] = i
        back[i][0] = "up"
    for j in range(cols):
        dist[0][j] = j
        back[0][j] = "left"
    for i in range(1, rows):
        for j in range(1, cols):
            cost = 0 if expected[i - 1] == heard[j - 1] else 1
            dist[i][j] = min(dist[i - 1][j] + 1, dist[i][j - 1] + 1, dist[i - 1][j - 1] + cost)
            if dist[i][j] == dist[i - 1][j - 1] + cost:
                back[i][j] = "diag"
            elif dist[i][j] == dist[i][j - 1] + 1:
                back[i][j] = "left"
            else:
                back[i][j] = "up"
    aligned: list[tuple[str | None, str | None]] = []
    i, j = rows - 1, cols - 1
    while i > 0 or j > 0:
        move = back[i][j]
        if move == "diag":
            aligned.append((expected[i - 1], heard[j - 1]))
            i -= 1
            j -= 1
        elif move == "left":
            aligned.append((None, heard[j - 1]))
            j -= 1
        else:
            aligned.append((expected[i - 1], None))
            i -= 1
    aligned.reverse()
    return aligned


def expected_word_phones(word_ipa: str) -> list[str]:
    phones = tokenize_espeak_phones(word_ipa)
    if len(phones) == 1 and len(phones[0]) > 1:
        phones = _split_ipa_symbols(phones[0])
    return normalize_phone_sequence(phones, strip_non_target_length=False)


def strip_carrier_phones(full_phones: list[str], *, word_phones: list[str]) -> list[str]:
    """
    Extract target word phones from 'I say WORD again.' utterance.
    Template: aɪ s eɪ + WORD + ə ɡ ɛ n (hand-authored carrier + tail).
    """
    heard_norm = normalize_phone_sequence(full_phones)
    word_norm = normalize_phone_sequence(word_phones, strip_non_target_length=False)
    carrier_head = 3  # aɪ s eɪ
    carrier_tail = 4  # ə ɡ ɛ n
    need = carrier_head + len(word_norm) + carrier_tail
    if len(heard_norm) >= need:
        return heard_norm[carrier_head : carrier_head + len(word_norm)]
    carrier = list(CARRIER_PHONES_IPA)
    expected = carrier[:carrier_head] + word_norm + list(carrier[-carrier_tail:])
    aligned = align_phone_lists(
        normalize_phone_sequence(expected),
        heard_norm,
    )
    out: list[str] = []
    exp_idx = 0
    for exp_ph, heard_ph in aligned:
        if exp_ph is None:
            continue
        if carrier_head <= exp_idx < carrier_head + len(word_norm) and heard_ph is not None:
            out.append(heard_ph)
        exp_idx += 1
    return out if out else heard_norm


@dataclass(frozen=True)
class S5FlagResult:
    flagged: bool
    heard_at_target: str | None
    expected_phone: str
    substitute_kind: str


def score_minimal_pair(
    *,
    take: S5Take,
    word_ipa: str,
    expected_phone: str,
    substitute: str,
    heard_word_phones: list[str],
) -> S5FlagResult:
    kind, sub_phone = parse_substitute(substitute)
    exp_target = normalize_phone_symbol(expected_phone)
    heard = normalize_phone_sequence(heard_word_phones, strip_non_target_length=False)
    exp_word = expected_word_phones(word_ipa)

    target_index = 0
    for idx, ph in enumerate(exp_word):
        if ph == exp_target or normalize_phone_symbol(ph) == exp_target:
            target_index = idx
            break

    heard_at: str | None = heard[target_index] if target_index < len(heard) else None

    flagged = False
    if take == "planted":
        if kind == "replace" and sub_phone:
            sub = normalize_phone_symbol(sub_phone)
            flagged = heard_at is not None and normalize_phone_symbol(heard_at) == sub
        elif kind == "insert" and sub_phone:
            sub = normalize_phone_symbol(sub_phone)
            flagged = sub in heard or any(normalize_phone_symbol(h) == sub for h in heard)
        elif kind == "delete" and sub_phone:
            del_ph = normalize_phone_symbol(sub_phone)
            flagged = del_ph not in heard and all(
                normalize_phone_symbol(h) != del_ph for h in heard
            )
    else:
        if heard_at is not None and normalize_phone_symbol(heard_at) != exp_target:
            flagged = True

    return S5FlagResult(
        flagged=flagged,
        heard_at_target=heard_at,
        expected_phone=exp_target,
        substitute_kind=kind,
    )


def aggregate_s5(
    *,
    planted_flagged: int,
    planted_total: int,
    careful_flagged: int,
    careful_total: int,
    all_flags: int,
) -> dict[str, float | None]:
    recall = planted_flagged / planted_total if planted_total else None
    false_alarm = careful_flagged / careful_total if careful_total else None
    precision = planted_flagged / all_flags if all_flags else None
    return {
        "planted_recall": recall,
        "careful_false_alarm_rate": false_alarm,
        "precision": precision,
    }
