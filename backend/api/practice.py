"""Practice HTTP routes (doc 10 §11.5) — /api/v1 only."""

from __future__ import annotations

import asyncio
import json
import logging
from typing import Any

from fastapi import APIRouter, Request
from fastapi.responses import JSONResponse
from sqlalchemy import select, update
from sqlalchemy.orm import Session, sessionmaker

from backend.analysis.correct_use import P2_CARD_IDS, load_p2_card
from backend.api import schemas
from backend.api.idempotency import remember_idempotency, replay_idempotency
from backend.audio.ingest import extract_multipart_fields, ingest_upload
from backend.auth.context import request_user_id
from backend.core.clock import Clock
from backend.core.errors import (
    AudioTooLong,
    Conflict,
    DecoderUnavailable,
    NoCard,
    NotFound,
    PayloadTooLarge,
    SessionActive,
    UnsupportedAudio,
)
from backend.planner.planner import PlannerService
from backend.practice.engine import (
    AbandonedStep,
    AttemptResult,
    DiagnoseStep,
    ItemStep,
    NoticingStep,
    PracticeEngine,
    PracticeStep,
    TeachStep,
    VerdictStep,
)
from backend.practice.items import load_concept_card
from backend.storage.models import Concept, MasteryState, PracticeRun
from backend.storage.models import Session as SessionRow

_LOG = logging.getLogger(__name__)

router = APIRouter(tags=["practice"])


def _is_v1_request(request: Request) -> bool:
    return request.url.path.startswith("/api/v1/")


def _require_v1(request: Request) -> None:
    if not _is_v1_request(request):
        raise NotFound("not found")


def _practice_engine(request: Request) -> PracticeEngine:
    return request.app.state.practice


def _planner(request: Request) -> PlannerService:
    return request.app.state.planner


def _practice_plan_attempt_hooks(request: Request, user_id: int, run_id: int) -> None:
    factory: sessionmaker[Session] = request.app.state.db
    with factory() as db:
        run = db.get(PracticeRun, run_id)
        if run is None or int(run.user_id) != user_id:
            return
        rec_id = run.recommendation_id
        stage = str(run.stage or "")
    planner = _planner(request)
    if rec_id is not None and stage == "verdict":
        planner.mark_recommendation_done(user_id, int(rec_id))
    else:
        planner.mark_stale(user_id)


def _practice_plan_end_hooks(request: Request, user_id: int, run_id: int) -> None:
    factory: sessionmaker[Session] = request.app.state.db
    with factory() as db:
        run = db.get(PracticeRun, run_id)
        if run is None or int(run.user_id) != user_id:
            return
        rec_id = run.recommendation_id
    planner = _planner(request)
    if rec_id is not None:
        planner.mark_recommendation_done(user_id, int(rec_id))
    else:
        planner.mark_stale(user_id)


def _card_teach_view(card: dict[str, Any], *, concept_id: str, title: str | None) -> dict[str, Any]:
    ladder = card.get("ladder") if isinstance(card.get("ladder"), dict) else {}
    prompts = ladder.get("prompt") if isinstance(ladder.get("prompt"), dict) else {}
    return {
        "concept_id": concept_id,
        "title": title,
        "level": card.get("level"),
        "card_version": card.get("card_version"),
        "reviewed_by_owner": bool(card.get("reviewed_by_owner")),
        "explain": card.get("explain"),
        "contrast": card.get("contrast"),
        "examples": card.get("examples"),
        "common_mistakes": card.get("common_mistakes"),
        "l1_notes": card.get("l1_notes"),
        "ladder": {"prompt": prompts},
    }


def _step_to_api(step: PracticeStep) -> dict[str, Any]:
    if isinstance(step, DiagnoseStep):
        return {"kind": "diagnose", "evidence": step.evidence}
    if isinstance(step, TeachStep):
        return {"kind": "teach", "sections": step.sections}
    if isinstance(step, NoticingStep):
        return {"kind": "noticing", "pairs": step.pairs}
    if isinstance(step, ItemStep):
        body: dict[str, Any] = {
            "kind": "item",
            "item_id": step.item_id,
            "type": step.item_type,
            "prompt": step.prompt,
            "spoken": step.spoken,
        }
        if step.choices is not None:
            body["choices"] = step.choices
        return body
    if isinstance(step, VerdictStep):
        return {
            "kind": "verdict",
            "verdict": step.verdict,
            "evidence": step.evidence,
        }
    if isinstance(step, AbandonedStep):
        return {"kind": "abandoned", "stage": "abandoned"}
    raise TypeError(f"unknown practice step: {type(step)}")


def _attempt_to_api(result: AttemptResult) -> dict[str, Any]:
    outcome = result.outcome
    if outcome == "ended":
        outcome = "incorrect"
    body: dict[str, Any] = {"outcome": outcome}
    if result.rung is not None:
        body["rung"] = result.rung
    if result.credit is not None:
        body["credit"] = result.credit
    if result.feedback is not None:
        body["feedback"] = {
            "kind": result.feedback.kind,
            "text": result.feedback.text,
        }
    if result.you_said:
        body["you_said"] = result.you_said
    body["next"] = "retry" if result.outcome == "retry" else "advance"
    return body


def _list_concepts_sync(
    session_factory: sessionmaker[Session],
    user_id: int,
) -> list[dict[str, Any]]:
    rows: list[dict[str, Any]] = []
    with session_factory() as db:
        for concept_id in sorted(P2_CARD_IDS):
            card = load_p2_card(concept_id)
            if card is None:
                continue
            concept = db.get(Concept, concept_id)
            mastery = db.get(MasteryState, {"user_id": user_id, "concept_id": concept_id})
            state = str(mastery.state) if mastery and mastery.state else "unassessed"
            rows.append(
                {
                    "concept_id": concept_id,
                    "title": concept.title if concept else concept_id,
                    "level": card.get("level") or (concept.level if concept else None),
                    "card_version": card.get("card_version"),
                    "reviewed_by_owner": bool(card.get("reviewed_by_owner")),
                    "state": state,
                }
            )
    return rows


def _get_card_sync(
    session_factory: sessionmaker[Session],
    user_id: int,
    concept_id: str,
) -> dict[str, Any]:
    card = load_concept_card(concept_id)
    if card is None:
        raise NoCard(f"no card for concept {concept_id}")
    with session_factory() as db:
        concept = db.get(Concept, concept_id)
        if concept is None:
            raise NoCard(f"no card for concept {concept_id}")
        _ = user_id
        return _card_teach_view(card, concept_id=concept_id, title=concept.title)


def _assert_no_active_session(
    session_factory: sessionmaker[Session],
    user_id: int,
) -> None:
    with session_factory() as db:
        active = db.scalars(
            select(SessionRow).where(
                SessionRow.user_id == user_id,
                SessionRow.status == "active",
            )
        ).first()
        if active is not None:
            extras: dict[str, Any] = {
                "session_id": int(active.id),
                "mode": str(active.mode or ""),
            }
            if active.concept_id:
                extras["concept_id"] = str(active.concept_id)
            run_row = db.scalars(
                select(PracticeRun)
                .where(
                    PracticeRun.user_id == user_id,
                    PracticeRun.session_id == active.id,
                    PracticeRun.stage != "abandoned",
                )
                .order_by(PracticeRun.id.desc())
                .limit(1),
            ).first()
            if run_row is not None:
                extras["run_id"] = int(run_row.id)
            raise SessionActive(
                "user already has an active session",
                api_extras=extras,
            )


def _create_practice_run_sync(
    session_factory: sessionmaker[Session],
    clock: Clock,
    practice: PracticeEngine,
    user_id: int,
    body: schemas.PracticeRunCreateRequest,
) -> schemas.PracticeRunCreatedResponse:
    _assert_no_active_session(session_factory, user_id)
    now = clock.now().isoformat().replace("+00:00", "Z")
    lexicon_item_id = body.lexicon_item_id
    concept_id = body.concept_id
    with session_factory() as db:
        row = SessionRow(
            user_id=user_id,
            mode="practice",
            concept_id=concept_id,
            status="active",
            started_at=now,
        )
        db.add(row)
        db.commit()
        db.refresh(row)
        session_id = int(row.id)

    if lexicon_item_id is not None:
        run_id = practice.create_lexicon_run(
            user_id,
            session_id=session_id,
            lexicon_item_id=lexicon_item_id,
        )
    else:
        assert concept_id is not None
        if load_concept_card(concept_id) is None:
            raise NoCard(f"no card for concept {concept_id}")
        run_id = practice.create_run(
            user_id,
            session_id=session_id,
            concept_id=concept_id,
            source_observation_id=body.source_observation_id,
        )
    if body.recommendation_id is not None:
        with session_factory() as db:
            run = db.get(PracticeRun, run_id)
            if run is not None:
                run.recommendation_id = body.recommendation_id
                db.commit()

    with session_factory() as db:
        run = db.get(PracticeRun, run_id)
        if run is None:
            raise NotFound(f"practice run not found: {run_id}")
        stage = str(run.stage or "diagnose")
    return schemas.PracticeRunCreatedResponse(
        run_id=run_id,
        session_id=session_id,
        stage=stage,  # type: ignore[arg-type]
    )


def _end_practice_run_sync(
    session_factory: sessionmaker[Session],
    clock: Clock,
    practice: PracticeEngine,
    user_id: int,
    run_id: int,
) -> dict[str, str]:
    practice.end_run(user_id, run_id)
    now = clock.now().isoformat().replace("+00:00", "Z")
    with session_factory() as db:
        run = db.get(PracticeRun, run_id)
        if run is None or int(run.user_id) != user_id:
            raise NotFound(f"practice run not found: {run_id}")
        session_id = run.session_id
        if session_id is not None:
            result = db.execute(
                update(SessionRow)
                .where(
                    SessionRow.id == session_id,
                    SessionRow.user_id == user_id,
                    SessionRow.status == "active",
                )
                .values(status="ended", ended_at=now)
            )
            if result.rowcount == 0:
                sess = db.get(SessionRow, session_id)
                if sess is None or int(sess.user_id) != user_id:
                    raise NotFound(f"session not found: {session_id}")
        db.commit()
    return {"stage": "abandoned"}


@router.get("/practice/concepts", response_model=list[schemas.PracticeConceptSummary])
async def list_practice_concepts(request: Request) -> list[schemas.PracticeConceptSummary]:
    _require_v1(request)
    user_id = request_user_id(request)
    rows = await asyncio.to_thread(
        _list_concepts_sync,
        request.app.state.db,
        user_id,
    )
    return [schemas.PracticeConceptSummary.model_validate(r) for r in rows]


@router.get("/practice/concepts/{concept_id}/card", response_model=schemas.PracticeCardView)
async def get_practice_card(request: Request, concept_id: str) -> schemas.PracticeCardView:
    _require_v1(request)
    user_id = request_user_id(request)
    payload = await asyncio.to_thread(
        _get_card_sync,
        request.app.state.db,
        user_id,
        concept_id,
    )
    return schemas.PracticeCardView.model_validate(payload)


@router.post(
    "/practice/runs",
    status_code=201,
    response_model=schemas.PracticeRunCreatedResponse,
)
async def create_practice_run(
    request: Request,
    body: schemas.PracticeRunCreateRequest,
) -> schemas.PracticeRunCreatedResponse | JSONResponse:
    _require_v1(request)
    user_id = request_user_id(request)
    body_bytes = body.model_dump_json().encode()
    replay = replay_idempotency(request, user_id=user_id, body_bytes=body_bytes)
    if replay is not None:
        return replay
    created = await asyncio.to_thread(
        _create_practice_run_sync,
        request.app.state.db,
        request.app.state.clock,
        _practice_engine(request),
        user_id,
        body,
    )
    remember_idempotency(
        request,
        user_id=user_id,
        status_code=201,
        body=created.model_dump(),
        body_bytes=body_bytes,
    )
    _LOG.info("POST %s status=201 run_id=%s", request.url.path, created.run_id)
    return created


@router.get("/practice/runs/{run_id}", response_model=schemas.PracticeRunStatus)
async def get_practice_run(request: Request, run_id: int) -> schemas.PracticeRunStatus:
    _require_v1(request)
    user_id = request_user_id(request)
    status = await asyncio.to_thread(
        _practice_engine(request).get_run_status,
        user_id,
        run_id,
    )
    return schemas.PracticeRunStatus.model_validate(status)


@router.get("/practice/runs/{run_id}/next")
async def get_practice_next(request: Request, run_id: int) -> dict[str, Any]:
    _require_v1(request)
    user_id = request_user_id(request)
    step = await asyncio.to_thread(
        _practice_engine(request).get_step,
        user_id,
        run_id,
    )
    return _step_to_api(step)


@router.post("/practice/runs/{run_id}/advance")
async def advance_practice_run(
    request: Request,
    run_id: int,
    body: schemas.PracticeAdvanceRequest,
) -> dict[str, Any]:
    _require_v1(request)
    user_id = request_user_id(request)
    step = await asyncio.to_thread(
        _practice_engine(request).advance,
        user_id,
        run_id,
        body.action,
    )
    return _step_to_api(step)


@router.post("/practice/runs/{run_id}/attempts")
async def submit_practice_attempt(
    request: Request,
    run_id: int,
) -> dict[str, Any]:
    _require_v1(request)
    user_id = request_user_id(request)
    content_type = (request.headers.get("content-type") or "").lower()
    if content_type.startswith("multipart/"):
        body_bytes = await request.body()
        header_ct = request.headers.get("content-type") or ""
        try:
            fields, files = extract_multipart_fields(body_bytes, header_ct)
        except ValueError as exc:
            raise Conflict(str(exc)) from exc
        if "item_id" not in fields:
            raise Conflict("item_id is required")
        try:
            item_id = int(fields["item_id"])
        except ValueError as exc:
            raise Conflict("item_id must be an integer") from exc
        audio_part = files.get("audio") or files.get("file")
        if audio_part is None:
            raise Conflict("audio file is required")
        raw, upload_ct = audio_part
        settings = request.app.state.settings
        temp_dir = settings.data_dir / "tmp" / "ingest"
        try:
            wav = await asyncio.to_thread(
                ingest_upload,
                upload_ct,
                raw,
                temp_dir=temp_dir,
            )
        except (
            UnsupportedAudio,
            AudioTooLong,
            PayloadTooLarge,
            DecoderUnavailable,
            EOFError,
            ValueError,
        ) as exc:
            from backend.core.errors import CoachError

            if isinstance(exc, CoachError):
                raise exc
            raise UnsupportedAudio("invalid audio upload") from exc
        result = await asyncio.to_thread(
            _practice_engine(request).submit_spoken_attempt,
            user_id,
            run_id,
            item_id,
            wav,
        )
        _practice_plan_attempt_hooks(request, user_id, run_id)
        return _attempt_to_api(result)
    try:
        raw = await request.body()
        parsed = json.loads(raw) if raw else {}
    except json.JSONDecodeError as exc:
        raise Conflict("invalid JSON body") from exc
    if not isinstance(parsed, dict):
        raise Conflict("attempt body must be an object")
    body = schemas.PracticeAttemptRequest.model_validate(parsed)
    result = await asyncio.to_thread(
        _practice_engine(request).submit_attempt,
        user_id,
        run_id,
        body.item_id,
        body.answer,
    )
    _practice_plan_attempt_hooks(request, user_id, run_id)
    return _attempt_to_api(result)


@router.post("/practice/runs/{run_id}/end", response_model=schemas.PracticeRunEndResponse)
async def end_practice_run(request: Request, run_id: int) -> schemas.PracticeRunEndResponse:
    _require_v1(request)
    user_id = request_user_id(request)
    payload = await asyncio.to_thread(
        _end_practice_run_sync,
        request.app.state.db,
        request.app.state.clock,
        _practice_engine(request),
        user_id,
        run_id,
    )
    _practice_plan_end_hooks(request, user_id, run_id)
    return schemas.PracticeRunEndResponse.model_validate(payload)