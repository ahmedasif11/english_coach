"""Pure scenario goal quote validation (no LLM)."""

from __future__ import annotations

from typing import Any


def _turn_word_count(text: str) -> int:
    return len(text.split())


def quote_matches_learner_turn(quote: str | None, learner_turns: list[str]) -> bool:
    if quote is None or not quote.strip():
        return False
    needle = quote.strip()
    return any(needle in turn and _turn_word_count(turn) >= 4 for turn in learner_turns)


def resolve_scenario_goals(
    catalog_goal_ids: list[str],
    proposals: list[dict[str, Any]],
    learner_turns: list[str],
) -> list[dict[str, Any]]:
    """Map LLM proposals to review/storage goal rows (catalog order)."""
    catalog_set = set(catalog_goal_ids)
    quote_by_id: dict[str, str | None] = {}
    for item in proposals:
        if not isinstance(item, dict):
            continue
        gid = item.get("id")
        if not isinstance(gid, str) or gid not in catalog_set:
            continue
        raw_quote = item.get("quote")
        quote_by_id[gid] = raw_quote if isinstance(raw_quote, str) else None

    rows: list[dict[str, Any]] = []
    for gid in catalog_goal_ids:
        proposed = quote_by_id.get(gid)
        if quote_matches_learner_turn(proposed, learner_turns):
            rows.append({"id": gid, "met": True, "quote": proposed.strip() if proposed else None})
        else:
            rows.append({"id": gid, "met": False, "quote": None})
    return rows


def unmet_scenario_goals(catalog_goal_ids: list[str]) -> list[dict[str, Any]]:
    return [{"id": gid, "met": False, "quote": None} for gid in catalog_goal_ids]