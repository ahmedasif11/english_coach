"""Stage 10 detector correct_use (eight P2 grammar cards)."""

from __future__ import annotations

import re
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import yaml

from backend.analysis.divergence import normalize
from backend.analysis.gmap_refine import (
    _BE_FORMS,
    _IRREG_PARTICIPLES,
    _PAST_TIME_WORDS,
    _WH_WORDS,
    past_time_marker_in_sentence,
    tokenize_lower,
)
from backend.analysis.pipeline import strip_fillers_from_normalized
from backend.learner.schemas import DetectorUseInput

_REPO_ROOT = Path(__file__).resolve().parents[2]
_CARDS_DIR = _REPO_ROOT / "content" / "concepts" / "cards"

P2_CARD_IDS: frozenset[str] = frozenset(
    {
        "gram.verb.past_simple",
        "gram.verb.present_perfect",
        "gram.verb.sv_agreement",
        "gram.verb.progressive",
        "gram.prep.dependent",
        "gram.order.questions",
        "gram.noun.articles",
        "gram.noun.plural_countable",
    },
)

DETECTOR_CORRECT_USE = "card.correct_use"


@dataclass(frozen=True)
class OpportunitySpan:
    span_start: int
    span_end: int
    opportunity_rule: str


def _card_path(concept_id: str) -> Path:
    return _CARDS_DIR / f"{concept_id}.yaml"


def load_p2_card(concept_id: str) -> dict[str, Any] | None:
    path = _card_path(concept_id)
    if not path.is_file():
        return None
    with path.open(encoding="utf-8") as fh:
        raw = yaml.safe_load(fh) or {}
    return raw if isinstance(raw, dict) else None


def _char_span_for_token_range(sentence: str, start_tok: int, end_tok: int) -> tuple[int, int]:
    spans = [(m.start(), m.end()) for m in re.finditer(r"[A-Za-z']+", sentence)]
    if start_tok < 0 or end_tok > len(spans) or start_tok >= end_tok:
        return 0, len(sentence)
    return spans[start_tok][0], spans[end_tok - 1][1]


def _looks_participle(word: str) -> bool:
    w = word.lower()
    if w in _IRREG_PARTICIPLES:
        return True
    return len(w) > 3 and (w.endswith("ed") or w.endswith("en"))


def _stative_lemmas_for_card(card: dict[str, Any]) -> frozenset[str]:
    raw = card.get("stative_lemmas") or []
    from_gmap = []
    for r in card.get("refine") or []:
        if isinstance(r, dict) and r.get("stative_lemmas"):
            from_gmap.extend(r["stative_lemmas"])
    lemmas = {str(x).lower() for x in raw if isinstance(x, str)}
    lemmas |= {str(x).lower() for x in from_gmap if isinstance(x, str)}
    return frozenset(lemmas)


def _dependent_heads(card: dict[str, Any]) -> frozenset[str]:
    raw = card.get("dependent_heads") or []
    return frozenset(str(x).lower() for x in raw if isinstance(x, str))


def detect_opportunity(concept_id: str, sentence: str) -> OpportunitySpan | None:
    card = load_p2_card(concept_id)
    if card is None:
        return None
    det = card.get("detector")
    if not isinstance(det, dict) or not det.get("opportunity"):
        return None
    tokens = tokenize_lower(sentence)
    if not tokens:
        return None
    rule_key = str(det.get("opportunity", ""))[:80]

    if concept_id == "gram.verb.past_simple":
        if not past_time_marker_in_sentence(sentence):
            return None
        for i, tok in enumerate(tokens):
            if tok in _PAST_TIME_WORDS or tok == "in":
                continue
            if tok.endswith("ed") or tok in {"went", "saw", "did", "was", "were", "had"}:
                cs, ce = _char_span_for_token_range(sentence, i, i + 1)
                return OpportunitySpan(cs, ce, rule_key)
        if len(tokens) >= 2:
            cs, ce = _char_span_for_token_range(sentence, len(tokens) - 1, len(tokens))
            return OpportunitySpan(cs, ce, rule_key)

    if concept_id == "gram.verb.present_perfect":
        for i, tok in enumerate(tokens):
            if tok in {"have", "has"} and i + 1 < len(tokens) and _looks_participle(tokens[i + 1]):
                cs, ce = _char_span_for_token_range(sentence, i, i + 2)
                return OpportunitySpan(cs, ce, rule_key)

    if concept_id == "gram.verb.progressive":
        stative = _stative_lemmas_for_card(card)
        for i, tok in enumerate(tokens):
            if tok not in _BE_FORMS:
                continue
            if i + 1 < len(tokens) and tokens[i + 1].endswith("ing"):
                stem = tokens[i + 1][:-3]
                if stem in stative:
                    cs, ce = _char_span_for_token_range(sentence, i, i + 2)
                    return OpportunitySpan(cs, ce, rule_key)

    if concept_id == "gram.prep.dependent":
        heads = _dependent_heads(card)
        for i, tok in enumerate(tokens):
            matched = any(
                tok == h or (len(tok) > len(h) and tok.startswith(h)) for h in heads
            )
            if matched:
                cs, ce = _char_span_for_token_range(sentence, i, i + 1)
                return OpportunitySpan(cs, ce, rule_key)

    if concept_id == "gram.order.questions":
        for i, tok in enumerate(tokens):
            start = -1
            if tok in {"know", "wonder"}:
                start = i + 1
            elif tok == "tell" and i + 1 < len(tokens) and tokens[i + 1] == "me":
                start = i + 2
            if start < 0:
                continue
            for j in range(start, len(tokens)):
                if tokens[j] in _WH_WORDS:
                    cs, ce = _char_span_for_token_range(sentence, j, j + 1)
                    return OpportunitySpan(cs, ce, rule_key)

    if concept_id == "gram.noun.articles":
        for i, tok in enumerate(tokens):
            if tok in {"a", "an", "the"}:
                cs, ce = _char_span_for_token_range(sentence, i, i + 1)
                return OpportunitySpan(cs, ce, rule_key)

    if concept_id == "gram.noun.plural_countable":
        for i, tok in enumerate(tokens):
            if len(tok) > 2 and tok.endswith("s") and not tok.endswith("ss"):
                cs, ce = _char_span_for_token_range(sentence, i, i + 1)
                return OpportunitySpan(cs, ce, rule_key)

    if concept_id == "gram.verb.sv_agreement":
        subs = {"he", "she", "it"}
        for i, tok in enumerate(tokens):
            if tok in subs and i + 1 < len(tokens):
                cs, ce = _char_span_for_token_range(sentence, i + 1, i + 2)
                return OpportunitySpan(cs, ce, rule_key)

    return None


def tokens_for_turn_verbatim(text_verbatim: str | None) -> list[str]:
    if not text_verbatim:
        return []
    raw_norm = normalize(text_verbatim)
    _joined, tokens, _fc = strip_fillers_from_normalized(raw_norm)
    return tokens


def span_tokens_agree(
    sentence: str,
    span_start: int,
    span_end: int,
    *,
    turn_display_tokens: list[str],
    turn_verbatim_tokens: list[str],
    sent_token_offset: int,
) -> bool:
    if not turn_verbatim_tokens:
        return False
    char_spans = [(m.start(), m.end()) for m in re.finditer(r"[A-Za-z']+", sentence)]
    idxs = [i for i, (a, b) in enumerate(char_spans) if a < span_end and b > span_start]
    if not idxs:
        return False
    turn_lo = sent_token_offset + idxs[0]
    turn_hi = sent_token_offset + idxs[-1] + 1
    if turn_hi > len(turn_display_tokens) or turn_hi > len(turn_verbatim_tokens):
        return False
    a_slice = [t.lower() for t in turn_display_tokens[turn_lo:turn_hi]]
    b_slice = [t.lower() for t in turn_verbatim_tokens[turn_lo:turn_hi]]
    return a_slice == b_slice and len(a_slice) > 0


def _token_edits_overlap(edits: list[dict[str, Any]], opp: OpportunitySpan, sentence: str) -> bool:
    char_spans = [(m.start(), m.end()) for m in re.finditer(r"[A-Za-z']+", sentence)]
    if not char_spans:
        return False
    tok_idxs = [
        i
        for i, (a, b) in enumerate(char_spans)
        if a < opp.span_end and b > opp.span_start
    ]
    if not tok_idxs:
        return False
    lo, hi = tok_idxs[0], tok_idxs[-1] + 1
    for ed in edits:
        ts, te = int(ed["start"]), int(ed["end"])
        if ts < hi and te > lo:
            return True
    return False


def _concept_error_on_sentence(
    findings: list[dict[str, Any]],
    *,
    turn_id: int,
    sent_idx: int,
    concept_id: str,
) -> bool:
    for f in findings:
        if int(f.get("turn_id", -1)) != turn_id:
            continue
        if int(f.get("sent_idx", -1)) != sent_idx:
            continue
        if str(f.get("concept_id")) != concept_id:
            continue
        return True
    return False


def _votes_unchanged_on_span(
    opp: OpportunitySpan,
    sentence: str,
    *,
    n_required: int,
    n_valid_samples: int,
    sample_edits: list[list[dict[str, Any]]] | None,
) -> bool:
    if n_valid_samples < n_required:
        return False
    if not sample_edits or len(sample_edits) != n_valid_samples:
        return False
    for per_sample in sample_edits:
        for span in per_sample:
            ed = {"start": int(span["start"]), "end": int(span["end"])}
            if _token_edits_overlap([ed], opp, sentence):
                return False
    return True


def build_detector_uses_for_sentence(
    *,
    concept_id: str,
    sentence: str,
    turn_id: int,
    sent_idx: int,
    sample_edits: list[list[dict[str, Any]]] | None,
    n_valid_samples: int,
    n_required: int,
    findings: list[dict[str, Any]],
    turn_display_tokens: list[str],
    turn_verbatim_tokens: list[str],
    sent_token_offset: int,
    scaffold: str,
    context: str,
    card_version: int | str,
) -> DetectorUseInput | None:
    opp = detect_opportunity(concept_id, sentence)
    if opp is None:
        return None
    span_agree = span_tokens_agree(
        sentence,
        opp.span_start,
        opp.span_end,
        turn_display_tokens=turn_display_tokens,
        turn_verbatim_tokens=turn_verbatim_tokens,
        sent_token_offset=sent_token_offset,
    )
    votes_ok = _votes_unchanged_on_span(
        opp,
        sentence,
        n_required=n_required,
        n_valid_samples=n_valid_samples,
        sample_edits=sample_edits,
    )
    no_concept_edit = not _concept_error_on_sentence(
        findings,
        turn_id=turn_id,
        sent_idx=sent_idx,
        concept_id=concept_id,
    )
    confirmed = votes_ok and span_agree and no_concept_edit
    status = "confirmed" if confirmed else "suspected"
    return DetectorUseInput(
        concept_id=concept_id,
        turn_id=turn_id,
        span_start=opp.span_start,
        span_end=opp.span_end,
        original_text=sentence,
        status=status,
        opportunity_rule=opp.opportunity_rule,
        card_version=card_version,
        span_agree=span_agree,
        votes_unchanged=votes_ok,
        scaffold=scaffold,  # type: ignore[arg-type]
        context=context,  # type: ignore[arg-type]
        confidence=1.0 if confirmed else 0.5,
    )


def nudge_scaffold_for_turn(
    *,
    turn_idx: int,
    concept_id: str,
    nudges: list[dict[str, Any]],
    session_mode: str | None,
) -> tuple[str, str] | None:
    """Return (scaffold, context) when this learner turn follows a nudge coach turn."""
    for entry in nudges:
        if not isinstance(entry, dict):
            continue
        if str(entry.get("concept_id")) != concept_id:
            continue
        coach_idx = entry.get("coach_idx")
        if not isinstance(coach_idx, int):
            continue
        if turn_idx != coach_idx + 1:
            continue
        due = bool(entry.get("due", False))
        if due:
            return "S0", "delayed_probe"
        if session_mode == "baseline":
            return "S1", "baseline"
        return "S1", "conversation"
    return None


def default_card_version(concept_id: str) -> int:
    card = load_p2_card(concept_id)
    if card is None:
        return 1
    return int(card.get("card_version") or 1)