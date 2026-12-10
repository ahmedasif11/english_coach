"""Deterministic gmap.v2 concept refinement (stage 6)."""

from __future__ import annotations

import re
from pathlib import Path
from typing import Any

import yaml

from backend.core.errors import ConfigError

_REPO_ROOT = Path(__file__).resolve().parents[2]
_DEFAULT_GRAMMAR_MAP = _REPO_ROOT / "content" / "concepts" / "grammar_map.yaml"

_TOKEN_RE = re.compile(r"[A-Za-z']+")
_WH_WORDS = frozenset(
    {"who", "what", "where", "when", "why", "how", "which", "whose", "whom"},
)
_BE_FORMS = frozenset({"am", "is", "are", "was", "were", "be", "been", "being"})
_PAST_TIME_WORDS = frozenset({"yesterday", "last", "ago"})
_IRREG_PARTICIPLES = frozenset(
    {
        "been",
        "gone",
        "seen",
        "done",
        "said",
        "taken",
        "given",
        "written",
        "known",
        "bought",
        "brought",
        "thought",
    },
)


def tokenize_lower(text: str) -> list[str]:
    return [t.lower() for t in _TOKEN_RE.findall(text)]


def load_gmap_v2_rules(path: Path | None = None) -> list[dict[str, Any]]:
    resolved = path or _DEFAULT_GRAMMAR_MAP
    if not resolved.is_file():
        raise ConfigError(f"grammar map not found: {resolved}")
    with resolved.open(encoding="utf-8") as fh:
        raw = yaml.safe_load(fh) or {}
    block = raw.get("gmap_v2")
    if not isinstance(block, dict):
        return []
    rules = block.get("rules")
    if not isinstance(rules, list):
        return []
    out: list[dict[str, Any]] = []
    for item in rules:
        if isinstance(item, dict) and item.get("concept_id") and item.get("category"):
            out.append(item)
    return out


def past_time_marker_in_sentence(sentence: str) -> bool:
    tokens = tokenize_lower(sentence)
    for i, tok in enumerate(tokens):
        if tok in _PAST_TIME_WORDS:
            return True
        if tok == "in" and i + 1 < len(tokens) and re.fullmatch(r"\d{4}", tokens[i + 1]):
            return True
    return False


def replacement_has_have_participle(replacement: str) -> bool:
    tokens = tokenize_lower(replacement)
    for i, tok in enumerate(tokens):
        if tok in {"have", "has"} and i + 1 < len(tokens) and _looks_participle(tokens[i + 1]):
            return True
    return False


def _looks_participle(word: str) -> bool:
    w = word.lower()
    if w in _IRREG_PARTICIPLES:
        return True
    return len(w) > 3 and (w.endswith("ed") or w.endswith("en"))


def original_be_ving_stative(sentence: str, stative_lemmas: frozenset[str]) -> bool:
    tokens = tokenize_lower(sentence)
    for i, tok in enumerate(tokens):
        if tok not in _BE_FORMS:
            continue
        if i + 1 >= len(tokens):
            continue
        nxt = tokens[i + 1]
        if not nxt.endswith("ing") or len(nxt) <= 3:
            continue
        stem = nxt[:-3]
        if stem.endswith("ie"):
            stem = stem[:-2] + "y"
        elif stem.endswith("e") and len(stem) > 1:
            stem = stem[:-1]
        if stem in stative_lemmas or nxt in {f"{s}ing" for s in stative_lemmas}:
            return True
    return False


def prep_head_in_list(sentence: str, heads: frozenset[str]) -> bool:
    tokens = tokenize_lower(sentence)
    for tok in tokens:
        for head in heads:
            if tok == head or (len(tok) > len(head) and tok.startswith(head)):
                return True
    return False


def embedded_question_after_trigger(sentence: str) -> bool:
    tokens = tokenize_lower(sentence)
    for i, tok in enumerate(tokens):
        start = i
        if tok in {"know", "wonder"}:
            start = i + 1
        elif tok == "tell" and i + 1 < len(tokens) and tokens[i + 1] == "me":
            start = i + 2
        else:
            continue
        rest = tokens[start:]
        if any(w in _WH_WORDS for w in rest):
            return True
    return False


def _rule_matches(
    rule: dict[str, Any],
    *,
    category_id: str,
    sentence: str,
    replacement: str,
) -> bool:
    if str(rule.get("category")) != category_id:
        return False
    if "past_time_marker_in_sentence" in rule:
        return bool(rule.get("past_time_marker_in_sentence")) and past_time_marker_in_sentence(
            sentence
        )
    if "replacement_contains_have_has_participle" in rule:
        return bool(rule.get("replacement_contains_have_has_participle")) and (
            replacement_has_have_participle(replacement)
        )
    if rule.get("original_be_ving_with_stative_lemma"):
        raw = rule.get("stative_lemmas") or []
        lemmas = frozenset(str(x).lower() for x in raw if isinstance(x, str))
        return original_be_ving_stative(sentence, lemmas)
    if "head_in_dependent_list" in rule:
        heads = rule.get("head_in_dependent_list")
        if not isinstance(heads, list):
            return False
        return prep_head_in_list(sentence, frozenset(str(h).lower() for h in heads))
    if "embedded_after_know_wonder_tell_me" in rule:
        return bool(rule.get("embedded_after_know_wonder_tell_me")) and (
            embedded_question_after_trigger(sentence)
        )
    return True


def refine_concept_id(
    concept_id: str,
    *,
    category_id: str,
    sentence: str,
    replacement: str,
    rules: list[dict[str, Any]],
) -> str:
    """Return refined concept_id when a gmap.v2 rule matches; else unchanged."""
    matched: list[str] = []
    for rule in rules:
        if _rule_matches(rule, category_id=category_id, sentence=sentence, replacement=replacement):
            matched.append(str(rule["concept_id"]))
    if not matched:
        return concept_id
    if "gram.verb.past_simple" in matched and "gram.verb.present_perfect" in matched:
        return "gram.verb.past_simple"
    return matched[0]