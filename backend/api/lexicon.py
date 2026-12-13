"""Lexicon HTTP routes (doc 10 §12.6)."""

from __future__ import annotations

import asyncio

from fastapi import APIRouter, HTTPException, Query, Request

from backend.api import schemas
from backend.auth.context import learner_for_request, request_user_id
from backend.core.errors import NotFound
from backend.storage.models import LexiconItem

router = APIRouter(tags=["lexicon"])

_STATUSES = frozenset(
    {"proposed", "learning", "used_unprompted", "established", "skipped"},
)


def _item_response(row: LexiconItem) -> schemas.LexiconItemResponse:
    return schemas.LexiconItemResponse(
        id=int(row.id),
        lemma=str(row.lemma),
        status=row.status or "proposed",  # type: ignore[arg-type]
        source=row.source,  # type: ignore[arg-type]
        cefr_band=row.cefr_band,
        zipf=row.zipf,
        fsrs_due=row.fsrs_due,
    )


@router.get("/lexicon", response_model=list[schemas.LexiconItemResponse])
async def list_lexicon(
    request: Request,
    status: str | None = Query(default=None),
) -> list[schemas.LexiconItemResponse]:
    if not request.url.path.startswith("/api/v1/"):
        raise NotFound("not found")
    if status is not None and status not in _STATUSES:
        raise HTTPException(status_code=422, detail="invalid status")
    user_id = request_user_id(request)
    learner = learner_for_request(request)
    rows = await asyncio.to_thread(learner.list_lexicon, user_id, status=status)
    return [_item_response(r) for r in rows]


@router.post("/lexicon/{item_id}/keep", response_model=schemas.LexiconItemResponse)
async def keep_lexicon(request: Request, item_id: int) -> schemas.LexiconItemResponse:
    if not request.url.path.startswith("/api/v1/"):
        raise NotFound("not found")
    learner = learner_for_request(request)
    user_id = request_user_id(request)
    row = await asyncio.to_thread(learner.keep_lexicon, user_id, item_id)
    return _item_response(row)


@router.post("/lexicon/{item_id}/skip", response_model=schemas.LexiconItemResponse)
async def skip_lexicon(request: Request, item_id: int) -> schemas.LexiconItemResponse:
    if not request.url.path.startswith("/api/v1/"):
        raise NotFound("not found")
    learner = learner_for_request(request)
    user_id = request_user_id(request)
    row = await asyncio.to_thread(learner.skip_lexicon, user_id, item_id)
    return _item_response(row)