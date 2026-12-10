"""Plan and learner progress routes (doc 10 §11.5) — /api/v1 only."""

from __future__ import annotations

import asyncio
from typing import Literal

from fastapi import APIRouter, Query, Request

from backend.api import schemas
from backend.auth.context import request_user_id
from backend.core.errors import NotFound
from backend.planner.planner import PlannerService

router = APIRouter(tags=["plan"])


def _require_v1(request: Request) -> None:
    if not request.url.path.startswith("/api/v1/"):
        raise NotFound("not found")


def _planner(request: Request) -> PlannerService:
    return request.app.state.planner


@router.get("/plan/today", response_model=schemas.TodayPlanResponse)
async def get_plan_today(request: Request) -> schemas.TodayPlanResponse:
    _require_v1(request)
    user_id = request_user_id(request)
    body = await asyncio.to_thread(_planner(request).get_today_plan, user_id)
    return schemas.TodayPlanResponse.model_validate(body)


@router.post("/plan/items/{item_id}/accept", response_model=schemas.PlanItemView)
async def accept_plan_item(request: Request, item_id: int) -> schemas.PlanItemView:
    _require_v1(request)
    user_id = request_user_id(request)
    body = await asyncio.to_thread(_planner(request).accept_item, user_id, item_id)
    return schemas.PlanItemView.model_validate(body)


@router.post("/plan/items/{item_id}/skip", response_model=schemas.PlanItemView)
async def skip_plan_item(request: Request, item_id: int) -> schemas.PlanItemView:
    _require_v1(request)
    user_id = request_user_id(request)
    body = await asyncio.to_thread(_planner(request).skip_item, user_id, item_id)
    return schemas.PlanItemView.model_validate(body)


@router.get("/learner/mastery", response_model=list[schemas.LearnerMasteryRow])
async def get_learner_mastery(request: Request) -> list[schemas.LearnerMasteryRow]:
    _require_v1(request)
    user_id = request_user_id(request)
    rows = await asyncio.to_thread(_planner(request).list_mastery, user_id)
    return [schemas.LearnerMasteryRow.model_validate(r) for r in rows]


@router.get("/learner/concepts/{concept_id}", response_model=schemas.LearnerConceptDetail)
async def get_learner_concept(request: Request, concept_id: str) -> schemas.LearnerConceptDetail:
    _require_v1(request)
    user_id = request_user_id(request)
    body = await asyncio.to_thread(_planner(request).get_concept_detail, user_id, concept_id)
    return schemas.LearnerConceptDetail.model_validate(body)


@router.get("/learner/metrics", response_model=schemas.LearnerMetricsResponse)
async def get_learner_metrics(
    request: Request,
    range: Literal["30d"] = Query(default="30d"),
) -> schemas.LearnerMetricsResponse:
    _require_v1(request)
    user_id = request_user_id(request)
    body = await asyncio.to_thread(_planner(request).get_metrics, user_id, range_key=range)
    return schemas.LearnerMetricsResponse.model_validate(body)