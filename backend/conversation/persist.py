from __future__ import annotations

import asyncio
import json
from dataclasses import dataclass
from typing import Any

from sqlalchemy import func, select
from sqlalchemy.orm import Session, sessionmaker

from backend.conversation.brief import FactSnapshot, ProfileSnapshot
from backend.conversation.history import TurnRowView
from backend.storage.models import Profile, ProfileFact, Turn
from backend.storage.models import Session as SessionRow


@dataclass(frozen=True)
class SessionContext:
    scenario: str | None
    scenario_id: str | None
    topic_id: str | None
    brief_json: dict[str, Any] | None
    plan_json: dict[str, Any] | None
    model_info_json: dict[str, Any] | None
    profile: ProfileSnapshot
    facts: list[FactSnapshot]
    turns: list[TurnRowView]


def _json_obj(raw: str | None) -> dict[str, Any] | None:
    if not raw:
        return None
    data = json.loads(raw)
    return data if isinstance(data, dict) else None


def _load_context_sync(session_factory: sessionmaker[Session], session_id: int) -> SessionContext:
    with session_factory() as db:
        row = db.get(SessionRow, session_id)
        if row is None:
            msg = f"session not found: {session_id}"
            raise RuntimeError(msg)
        profile_row = db.scalars(
            select(Profile).where(Profile.user_id == row.user_id)
        ).first()
        interests: list[str] = []
        goals: list[str] = []
        display_name = None
        level_estimate = None
        self_level = None
        if profile_row is not None:
            display_name = profile_row.display_name
            level_estimate = profile_row.level_estimate
            self_level = profile_row.self_level
            if profile_row.interests_json:
                data = json.loads(profile_row.interests_json)
                if isinstance(data, list):
                    interests = [str(x) for x in data if isinstance(x, str)]
            if profile_row.goals_json:
                data = json.loads(profile_row.goals_json)
                if isinstance(data, list):
                    goals = [str(x) for x in data if isinstance(x, str)]
        facts = db.scalars(
            select(ProfileFact)
            .where(ProfileFact.user_id == row.user_id, ProfileFact.deleted == 0)
            .order_by(ProfileFact.pinned.desc(), ProfileFact.id.asc())
        ).all()
        fact_views = [
            FactSnapshot(
                id=int(f.id),
                key=str(f.key or ""),
                value=str(f.value or ""),
                pinned=bool(f.pinned),
            )
            for f in facts
            if f.key and f.value
        ]
        turns = db.scalars(
            select(Turn).where(Turn.session_id == session_id).order_by(Turn.idx.asc())
        ).all()
        turn_views = [
            TurnRowView(
                idx=int(t.idx),
                speaker=str(t.speaker or ""),
                text_display=t.text_display,
                text_live=t.text_live,
            )
            for t in turns
        ]
        return SessionContext(
            scenario=row.scenario,
            scenario_id=row.scenario_id,
            topic_id=row.topic_id,
            brief_json=_json_obj(row.brief_json),
            plan_json=_json_obj(row.plan_json),
            model_info_json=_json_obj(row.model_info_json),
            profile=ProfileSnapshot(
                display_name=display_name,
                interests=interests,
                goals=goals,
                level_estimate=level_estimate,
                self_level=self_level,
            ),
            facts=fact_views,
            turns=turn_views,
        )


async def load_session_context(
    session_factory: sessionmaker[Session],
    session_id: int,
) -> SessionContext:
    return await asyncio.to_thread(_load_context_sync, session_factory, session_id)


def _next_idx_sync(session_factory: sessionmaker[Session], session_id: int) -> int:
    with session_factory() as db:
        current = db.scalar(select(func.max(Turn.idx)).where(Turn.session_id == session_id))
        return 0 if current is None else int(current) + 1


async def next_turn_idx(session_factory: sessionmaker[Session], session_id: int) -> int:
    return await asyncio.to_thread(_next_idx_sync, session_factory, session_id)


def _insert_coach_sync(
    session_factory: sessionmaker[Session],
    session_id: int,
    *,
    idx: int,
    text_display: str | None,
) -> int:
    with session_factory() as db:
        turn = Turn(
            session_id=session_id,
            idx=idx,
            speaker="coach",
            text_display=text_display,
        )
        db.add(turn)
        db.commit()
        db.refresh(turn)
        return int(turn.id)


async def insert_coach_turn(
    session_factory: sessionmaker[Session],
    session_id: int,
    *,
    idx: int,
    text_display: str | None = None,
) -> int:
    return await asyncio.to_thread(
        _insert_coach_sync,
        session_factory,
        session_id,
        idx=idx,
        text_display=text_display,
    )


def _update_coach_sync(
    session_factory: sessionmaker[Session],
    turn_id: int,
    *,
    text_display: str | None,
    latency: dict[str, Any],
) -> None:
    with session_factory() as db:
        turn = db.get(Turn, turn_id)
        if turn is None:
            return
        turn.text_display = text_display
        turn.latency_json = json.dumps(latency, separators=(",", ":"))
        db.commit()


async def update_coach_turn(
    session_factory: sessionmaker[Session],
    turn_id: int,
    *,
    text_display: str | None,
    latency: dict[str, Any],
) -> None:
    await asyncio.to_thread(
        _update_coach_sync,
        session_factory,
        turn_id,
        text_display=text_display,
        latency=latency,
    )


def _save_session_meta_sync(
    session_factory: sessionmaker[Session],
    session_id: int,
    *,
    brief_json: dict[str, Any] | None = None,
    plan_json: dict[str, Any] | None = None,
    model_info_json: dict[str, Any] | None = None,
) -> None:
    with session_factory() as db:
        row = db.get(SessionRow, session_id)
        if row is None:
            return
        if brief_json is not None:
            row.brief_json = json.dumps(brief_json, separators=(",", ":"))
        if plan_json is not None:
            row.plan_json = json.dumps(plan_json, separators=(",", ":"))
        if model_info_json is not None:
            row.model_info_json = json.dumps(model_info_json, separators=(",", ":"))
        db.commit()


async def save_session_meta(
    session_factory: sessionmaker[Session],
    session_id: int,
    *,
    brief_json: dict[str, Any] | None = None,
    plan_json: dict[str, Any] | None = None,
    model_info_json: dict[str, Any] | None = None,
) -> None:
    await asyncio.to_thread(
        _save_session_meta_sync,
        session_factory,
        session_id,
        brief_json=brief_json,
        plan_json=plan_json,
        model_info_json=model_info_json,
    )
