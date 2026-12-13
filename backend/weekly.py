"""Deterministic weekly summary facts and prose (T-096, doc 05 §9.5)."""

from __future__ import annotations

import json
import re
from collections import Counter
from collections.abc import Callable
from datetime import UTC, date, datetime, timedelta
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from backend.core.clock import Clock
from backend.planner.planner import _session_words_minutes, utc_plan_date
from backend.storage.models import (
    Concept,
    LexiconEvent,
    LexiconItem,
    MasteryHistory,
    Observation,
    Recommendation,
)
from backend.storage.models import Session as SessionRow

_NUMBER_RE = re.compile(r"-?\d+(?:\.\d+)?")


def utc_monday(start: str) -> str:
    d = date.fromisoformat(start)
    monday = d - timedelta(days=d.weekday())
    return monday.isoformat()


def week_bounds(week_start: str) -> tuple[str, str]:
    start_dt = datetime.fromisoformat(f"{week_start}T00:00:00+00:00")
    end_dt = start_dt + timedelta(days=7)
    return (
        start_dt.astimezone(UTC).isoformat().replace("+00:00", "Z"),
        end_dt.astimezone(UTC).isoformat().replace("+00:00", "Z"),
    )


def _numbers_in_text(text: str) -> list[str]:
    return _NUMBER_RE.findall(text)


def prose_numbers_allowed(text: str, facts: dict[str, Any]) -> bool:
    facts_json = json.dumps(facts, separators=(",", ":"))
    return all(seq in facts_json for seq in _numbers_in_text(text))


def template_prose(facts: dict[str, Any]) -> str:
    sessions = int(facts.get("sessions") or 0)
    words = int(facts.get("words") or 0)
    minutes = facts.get("minutes", 0)
    parts = [
        f"This week you had {sessions} session{'s' if sessions != 1 else ''}, "
        f"{minutes} minutes, and {words} words.",
    ]
    kept = facts.get("lexicon_kept") or {}
    established = facts.get("lexicon_established") or {}
    if int(kept.get("count") or 0) > 0:
        parts.append(f"You kept {kept['count']} word{'s' if kept['count'] != 1 else ''}.")
    if int(established.get("count") or 0) > 0:
        parts.append(
            f"{established['count']} word{'s' if established['count'] != 1 else ''} "
            "became established.",
        )
    top = facts.get("top_grammar_category")
    if isinstance(top, dict) and int(top.get("count") or 0) > 0:
        parts.append(
            f"Top grammar pattern count was {top['count']} ({top.get('category_id', '')}).",
        )
    focus = facts.get("next_focus")
    if isinstance(focus, dict) and focus.get("title"):
        reason = str(focus.get("reason") or "").strip()
        if reason:
            parts.append(f"Next focus: {focus['title']} — {reason}")
        else:
            parts.append(f"Next focus: {focus['title']}.")
    return " ".join(parts)


def choose_prose(
    facts: dict[str, Any],
    *,
    llm_prose: Callable[[dict[str, Any]], str | None] | None = None,
) -> tuple[str, str]:
    template = template_prose(facts)
    candidate = llm_prose(facts) if llm_prose else None
    if candidate and prose_numbers_allowed(candidate, facts):
        return candidate.strip(), "llm"
    return template, "template"


def build_weekly_facts(
    db: Session,
    *,
    user_id: int,
    week_start: str,
    clock: Clock,
) -> dict[str, Any]:
    start_iso, end_iso = week_bounds(week_start)

    sessions = db.scalars(
        select(SessionRow).where(
            SessionRow.user_id == user_id,
            SessionRow.status == "analyzed",
            SessionRow.ended_at.is_not(None),
            SessionRow.ended_at >= start_iso,
            SessionRow.ended_at < end_iso,
        ),
    ).all()
    total_words = 0
    total_minutes = 0.0
    for sess in sessions:
        metrics = _session_words_minutes(sess)
        total_words += int(metrics.get("words") or 0)
        total_minutes += float(metrics.get("minutes") or 0.0)

    history_rows = db.scalars(
        select(MasteryHistory).where(
            MasteryHistory.user_id == user_id,
            MasteryHistory.concept_id.is_not(None),
            MasteryHistory.ts >= start_iso,
            MasteryHistory.ts < end_iso,
        ),
    ).all()
    grammar_state_changes: list[dict[str, Any]] = []
    for row in history_rows:
        cid = str(row.concept_id or "")
        if not cid.startswith("gram."):
            continue
        if row.from_state == row.to_state:
            continue
        concept = db.get(Concept, cid)
        rule = concept.title if concept and concept.title else cid
        grammar_state_changes.append(
            {
                "concept_id": cid,
                "rule": rule,
                "from_state": row.from_state,
                "to_state": row.to_state,
            },
        )
    grammar_state_changes.sort(key=lambda r: (r["concept_id"], r.get("from_state") or ""))

    kept_events = db.scalars(
        select(LexiconEvent)
        .where(
            LexiconEvent.user_id == user_id,
            LexiconEvent.kind == "kept",
            LexiconEvent.ts >= start_iso,
            LexiconEvent.ts < end_iso,
        )
        .order_by(LexiconEvent.ts.asc()),
    ).all()
    kept_lemmas: list[str] = []
    for ev in kept_events:
        item = db.get(LexiconItem, int(ev.lexicon_item_id))
        if item is not None and item.lemma not in kept_lemmas:
            kept_lemmas.append(str(item.lemma))

    established_rows = db.scalars(
        select(LexiconItem).where(
            LexiconItem.user_id == user_id,
            LexiconItem.status == "established",
            LexiconItem.established_at.is_not(None),
            LexiconItem.established_at >= start_iso,
            LexiconItem.established_at < end_iso,
        )
        .order_by(LexiconItem.established_at.asc()),
    ).all()
    established_lemmas = [str(r.lemma) for r in established_rows]

    obs_rows = db.scalars(
        select(Observation).where(
            Observation.user_id == user_id,
            Observation.kind == "error",
            Observation.status == "confirmed",
            Observation.ts >= start_iso,
            Observation.ts < end_iso,
        ),
    ).all()
    cat_counts: Counter[str] = Counter()
    for obs in obs_rows:
        if not obs.detail_json:
            continue
        try:
            detail = json.loads(obs.detail_json)
        except json.JSONDecodeError:
            continue
        if not isinstance(detail, dict):
            continue
        cat = detail.get("category_id")
        if cat:
            cat_counts[str(cat)] += 1
    top_grammar_category: dict[str, Any] | None = None
    if cat_counts:
        cat_id, count = cat_counts.most_common(1)[0]
        top_grammar_category = {"category_id": cat_id, "count": count}

    plan_date = utc_plan_date(clock.now())
    rec_rows = db.scalars(
        select(Recommendation)
        .where(
            Recommendation.user_id == user_id,
            Recommendation.plan_date == plan_date,
            Recommendation.status.in_(("open", "accepted")),
        )
        .order_by(Recommendation.rank.asc().nulls_last(), Recommendation.id.asc()),
    ).all()
    next_focus: dict[str, Any] | None = None
    if rec_rows:
        top = rec_rows[0]
        reason_text = ""
        if top.reason_json:
            try:
                loaded = json.loads(top.reason_json)
                if isinstance(loaded, dict):
                    reason_text = str(loaded.get("text") or "")
            except json.JSONDecodeError:
                pass
        title = str(top.concept_id or "Practice")
        if top.activity == "conversation":
            title = "Conversation practice"
        elif top.activity == "lexicon" and top.lexicon_item_id is not None:
            lex = db.get(LexiconItem, int(top.lexicon_item_id))
            title = str(lex.lemma) if lex is not None else "Vocabulary"
        elif top.concept_id:
            concept = db.get(Concept, str(top.concept_id))
            if concept and concept.title:
                title = concept.title
        next_focus = {
            "activity": top.activity,
            "title": title,
            "reason": reason_text,
        }

    return {
        "minutes": round(total_minutes, 1),
        "sessions": len(sessions),
        "words": total_words,
        "grammar_state_changes": grammar_state_changes,
        "lexicon_kept": {"count": len(kept_lemmas), "lemmas": kept_lemmas},
        "lexicon_established": {
            "count": len(established_lemmas),
            "lemmas": established_lemmas,
        },
        "top_grammar_category": top_grammar_category,
        "next_focus": next_focus,
    }