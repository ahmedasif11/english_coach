"""Weekly summary route (doc 10 §12.5) — /api/v1 only."""

from __future__ import annotations

import asyncio
from datetime import UTC, date
from typing import Any

from fastapi import APIRouter, HTTPException, Query, Request

from backend.api import schemas
from backend.auth.context import request_user_id
from backend.core.errors import NotFound
from backend.learner.service import LearnerService
from backend.weekly import build_weekly_facts, choose_prose, utc_monday

router = APIRouter(tags=["summary"])


def _llm_prose_sync(_facts: dict[str, Any]) -> str | None:
    """Injectable in tests; production returns None (template-only)."""
    return None


def _learner(request: Request) -> LearnerService:
    return request.app.state.learner


def _session_factory(request: Request):
    return request.app.state.db


def _clock(request: Request):
    return request.app.state.clock


@router.get("/summary/week", response_model=schemas.WeeklySummaryResponse)
async def get_week_summary(
    request: Request,
    start: str | None = Query(default=None),
) -> schemas.WeeklySummaryResponse:
    if not request.url.path.startswith("/api/v1/"):
        raise NotFound("not found")
    user_id = request_user_id(request)
    if start is not None:
        try:
            date.fromisoformat(start)
        except ValueError as exc:
            raise HTTPException(status_code=422, detail="invalid start date") from exc
        week_start = utc_monday(start)
    else:
        now = _clock(request).now()
        if now.tzinfo is None:
            now = now.replace(tzinfo=UTC)
        week_start = utc_monday(now.date().isoformat())

    factory = _session_factory(request)
    clock = _clock(request)
    with factory() as db:
        facts = build_weekly_facts(db, user_id=user_id, week_start=week_start, clock=clock)

    prose, prose_source = choose_prose(facts, llm_prose=_llm_prose_sync)
    learner = _learner(request)
    row = await asyncio.to_thread(
        learner.upsert_weekly_summary,
        user_id,
        week_start,
        facts,
        prose,
        prose_source,
    )
    return schemas.WeeklySummaryResponse(
        week_start=week_start,
        facts=schemas.WeeklySummaryFacts.model_validate(facts),
        prose=row.prose or prose,
        prose_source=row.prose_source or prose_source,
    )