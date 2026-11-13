from __future__ import annotations

import asyncio
import json
import logging
from pathlib import Path
from typing import Any

from fastapi import APIRouter, Query, Request
from fastapi.responses import FileResponse, JSONResponse
from sqlalchemy import func, select, update
from sqlalchemy.orm import Session, sessionmaker

from backend.app.api import schemas
from backend.app.api.security import Conflict, NotImplementedYet
from backend.app.core.clock import Clock
from backend.app.core.errors import NotFound
from backend.app.jobs.runner import JobRunner, JobView
from backend.app.learner.schemas import AddFactInput, ProfileFactView, UpdateFactInput
from backend.app.learner.service import LearnerService
from backend.app.models_mgr.manager import ModelManager
from backend.app.storage.models import Job, Profile, Review, Turn
from backend.app.storage.models import Session as SessionRow

_LOG = logging.getLogger(__name__)

router = APIRouter(prefix="/api", tags=["api"])

_REVIEW_NOT_READY = "REVIEW_NOT_READY"


def _json_list(raw: str | None) -> list[str]:
    if not raw:
        return []
    data = json.loads(raw)
    if not isinstance(data, list):
        return []
    return [str(x) for x in data if isinstance(x, str)]


def _json_dict(raw: str | None) -> dict[str, Any]:
    if not raw:
        return {}
    data = json.loads(raw)
    if not isinstance(data, dict):
        return {}
    return data


def _profile_row_to_response(row: Profile | None) -> schemas.ProfileResponse:
    if row is None:
        return schemas.ProfileResponse()
    return schemas.ProfileResponse(
        display_name=row.display_name,
        l1=row.l1,
        target_accent=row.target_accent,
        goals=_json_list(row.goals_json),
        interests=_json_list(row.interests_json),
        self_level=row.self_level,
        level_estimate=row.level_estimate,
        available_min_per_day=row.available_min_per_day,
        settings=_json_dict(row.settings_json),
        updated_at=row.updated_at,
    )


def _get_profile_sync(session_factory: sessionmaker[Session]) -> schemas.ProfileResponse:
    with session_factory() as db:
        row = db.get(Profile, 1)
        return _profile_row_to_response(row)


def _upsert_profile_sync(
    session_factory: sessionmaker[Session],
    clock: Clock,
    body: schemas.ProfileUpdateRequest,
) -> schemas.ProfileResponse:
    now = clock.now().isoformat().replace("+00:00", "Z")
    data = body.model_dump(exclude_unset=True)
    with session_factory() as db:
        row = db.get(Profile, 1)
        if row is None:
            row = Profile(id=1, created_at=now)
            db.add(row)
        for key, value in data.items():
            if key == "goals":
                row.goals_json = json.dumps(value, separators=(",", ":"))
            elif key == "interests":
                row.interests_json = json.dumps(value, separators=(",", ":"))
            elif key == "settings":
                row.settings_json = json.dumps(value, separators=(",", ":"))
            else:
                setattr(row, key, value)
        row.updated_at = now
        db.commit()
        db.refresh(row)
        return _profile_row_to_response(row)


def _job_health_sync(session_factory: sessionmaker[Session]) -> dict[str, int | None]:
    with session_factory() as db:
        queued = (
            db.scalar(select(func.count()).select_from(Job).where(Job.status == "queued")) or 0
        )
        running_id = db.scalars(
            select(Job.id).where(Job.status == "running").order_by(Job.id).limit(1)
        ).first()
        return {
            "queued": int(queued),
            "running": int(running_id) if running_id is not None else None,
        }


def _create_session_sync(
    session_factory: sessionmaker[Session],
    clock: Clock,
    body: schemas.SessionCreateRequest,
) -> schemas.SessionCreatedResponse:
    now = clock.now().isoformat().replace("+00:00", "Z")
    with session_factory() as db:
        row = SessionRow(
            mode=body.mode,
            scenario=body.scenario,
            concept_id=body.concept_id,
            status="active",
            started_at=now,
        )
        db.add(row)
        db.commit()
        db.refresh(row)
        return schemas.SessionCreatedResponse(id=row.id, ws_url=f"/ws/session/{row.id}")


def _session_to_summary(row: SessionRow) -> schemas.SessionSummary:
    return schemas.SessionSummary(
        id=row.id,
        mode=row.mode,
        scenario=row.scenario,
        concept_id=row.concept_id,
        started_at=row.started_at,
        ended_at=row.ended_at,
        status=row.status,
    )


def _list_sessions_sync(
    session_factory: sessionmaker[Session],
    limit: int,
    offset: int,
) -> schemas.SessionListResponse:
    with session_factory() as db:
        rows = db.scalars(
            select(SessionRow).order_by(SessionRow.id.desc()).limit(limit).offset(offset)
        ).all()
        return schemas.SessionListResponse(
            sessions=[_session_to_summary(r) for r in rows],
            limit=limit,
            offset=offset,
        )


def _get_session_sync(
    session_factory: sessionmaker[Session],
    session_id: int,
) -> schemas.SessionSummary:
    with session_factory() as db:
        row = db.get(SessionRow, session_id)
        if row is None:
            raise NotFound(f"session not found: {session_id}")
        return _session_to_summary(row)


def _end_session_begin_sync(
    session_factory: sessionmaker[Session],
    clock: Clock,
    session_id: int,
) -> None:
    now = clock.now().isoformat().replace("+00:00", "Z")
    with session_factory() as db:
        result = db.execute(
            update(SessionRow)
            .where(SessionRow.id == session_id, SessionRow.status == "active")
            .values(status="analyzing", ended_at=now)
        )
        if result.rowcount == 0:
            exists = db.get(SessionRow, session_id) is not None
            if exists:
                raise Conflict("session is not active")
            raise NotFound(f"session not found: {session_id}")
        db.commit()


def _end_session_rollback_sync(session_factory: sessionmaker[Session], session_id: int) -> None:
    with session_factory() as db:
        row = db.get(SessionRow, session_id)
        if row is not None:
            row.status = "ended"
            db.commit()


async def end_session_and_enqueue(
    session_factory: sessionmaker[Session],
    clock: Clock,
    runner: JobRunner,
    session_id: int,
) -> int:
    """Mark session analyzing and enqueue analyze_session. Returns job id."""
    await asyncio.to_thread(_end_session_begin_sync, session_factory, clock, session_id)
    payload = {"session_id": session_id, "stages": {}, "progress": 0.0}
    try:
        job_id = await asyncio.to_thread(runner.enqueue, "analyze_session", payload)
    except Exception:
        await asyncio.to_thread(_end_session_rollback_sync, session_factory, session_id)
        raise
    return job_id


def _get_review_sync(
    session_factory: sessionmaker[Session],
    session_id: int,
) -> schemas.ReviewResponse | tuple[str, str | None]:
    with session_factory() as db:
        session_row = db.get(SessionRow, session_id)
        if session_row is None:
            raise NotFound(f"session not found: {session_id}")
        review = db.scalars(select(Review).where(Review.session_id == session_id)).first()
        if review is None:
            return _REVIEW_NOT_READY, session_row.status
        content = _json_dict(review.content_json)
        return schemas.ReviewResponse(
            session_id=session_id,
            status=session_row.status,
            content=content,
            generated_at=review.generated_at,
        )


def _insert_review_sync(
    session_factory: sessionmaker[Session],
    session_id: int,
    content: dict[str, Any],
    generated_at: str,
) -> None:
    with session_factory() as db:
        db.add(
            Review(
                session_id=session_id,
                content_json=json.dumps(content, separators=(",", ":")),
                generated_at=generated_at,
            )
        )
        db.commit()


def _app_version() -> str:
    from importlib.metadata import PackageNotFoundError, version

    try:
        return version("english-coach")
    except PackageNotFoundError:
        return "0.0.0"


def _resolve_audio_file(data_dir: Path, audio_path: str) -> Path | None:
    raw = Path(audio_path)
    candidate = raw if raw.is_absolute() else data_dir / raw
    try:
        resolved = candidate.resolve()
    except OSError:
        return None
    audio_root = (data_dir / "audio").resolve()
    if not resolved.is_file():
        return None
    try:
        resolved.relative_to(audio_root)
    except ValueError:
        return None
    return resolved


def _get_turn_audio_sync(
    session_factory: sessionmaker[Session],
    turn_id: int,
    data_dir: Path,
) -> Path:
    with session_factory() as db:
        turn = db.get(Turn, turn_id)
        if turn is None or turn.speaker != "learner" or not turn.audio_path:
            raise NotFound(f"audio not found: {turn_id}")
        resolved = _resolve_audio_file(data_dir, turn.audio_path)
        if resolved is None:
            raise NotFound(f"audio not found: {turn_id}")
        return resolved


@router.get("/audio/{turn_id}")
async def get_turn_audio(request: Request, turn_id: int) -> FileResponse:
    settings = request.app.state.settings
    path = await asyncio.to_thread(
        _get_turn_audio_sync,
        request.app.state.db,
        turn_id,
        settings.data_dir,
    )
    _LOG.info("GET /api/audio/%s status=200", turn_id)
    return FileResponse(path, media_type="audio/wav")


@router.get("/health", response_model=schemas.HealthResponse)
async def get_health(request: Request) -> schemas.HealthResponse:
    session_factory: sessionmaker[Session] = request.app.state.db
    model_manager: ModelManager = request.app.state.model_manager
    jobs = await asyncio.to_thread(_job_health_sync, session_factory)
    return schemas.HealthResponse(
        status="ok",
        offline=True,
        version=_app_version(),
        models=model_manager.health(),
        jobs=jobs,
    )


@router.get("/profile", response_model=schemas.ProfileResponse)
async def get_profile(request: Request) -> schemas.ProfileResponse:
    return await asyncio.to_thread(_get_profile_sync, request.app.state.db)


@router.put("/profile", response_model=schemas.ProfileResponse)
async def put_profile(
    request: Request,
    body: schemas.ProfileUpdateRequest,
) -> schemas.ProfileResponse:
    return await asyncio.to_thread(
        _upsert_profile_sync,
        request.app.state.db,
        request.app.state.clock,
        body,
    )


@router.post("/sessions", status_code=201, response_model=schemas.SessionCreatedResponse)
async def create_session(
    request: Request,
    body: schemas.SessionCreateRequest,
) -> schemas.SessionCreatedResponse:
    created = await asyncio.to_thread(
        _create_session_sync,
        request.app.state.db,
        request.app.state.clock,
        body,
    )
    _LOG.info("POST /api/sessions status=201 id=%s", created.id)
    return created


@router.get("/sessions", response_model=schemas.SessionListResponse)
async def list_sessions(
    request: Request,
    limit: int = Query(50, ge=1, le=200),
    offset: int = Query(0, ge=0),
) -> schemas.SessionListResponse:
    return await asyncio.to_thread(_list_sessions_sync, request.app.state.db, limit, offset)


@router.get("/sessions/{session_id}", response_model=schemas.SessionSummary)
async def get_session(request: Request, session_id: int) -> schemas.SessionSummary:
    return await asyncio.to_thread(_get_session_sync, request.app.state.db, session_id)


@router.post(
    "/sessions/{session_id}/end",
    status_code=202,
    response_model=schemas.SessionEndResponse,
)
async def end_session(request: Request, session_id: int) -> schemas.SessionEndResponse:
    session_factory = request.app.state.db
    clock = request.app.state.clock
    runner: JobRunner = request.app.state.job_runner

    job_id = await end_session_and_enqueue(session_factory, clock, runner, session_id)

    _LOG.info("POST /api/sessions/%s/end status=202 job_id=%s", session_id, job_id)
    return schemas.SessionEndResponse(session_id=session_id, status="analyzing", job_id=job_id)


@router.get("/sessions/{session_id}/review", response_model=None)
async def get_review(request: Request, session_id: int) -> schemas.ReviewResponse | JSONResponse:
    result = await asyncio.to_thread(_get_review_sync, request.app.state.db, session_id)
    if isinstance(result, tuple):
        code, status = result
        return JSONResponse(
            status_code=404,
            content={
                "error": {
                    "code": code,
                    "message": "review not ready",
                    "retryable": True,
                },
                "status": status,
            },
        )
    return result


@router.get("/jobs/{job_id}", response_model=JobView)
async def get_job(request: Request, job_id: int) -> JobView:
    runner: JobRunner = request.app.state.job_runner

    def _get() -> JobView:
        try:
            return runner.get(job_id)
        except KeyError as exc:
            raise NotFound(f"job not found: {job_id}") from exc

    return await asyncio.to_thread(_get)


def _fact_to_schema(fact: ProfileFactView) -> schemas.ProfileFactResponse:
    return schemas.ProfileFactResponse(
        id=fact.id,
        key=fact.key,
        value=fact.value,
        pinned=fact.pinned,
        source_turn_id=fact.source_turn_id,
        confidence=fact.confidence,
        updated_at=fact.updated_at,
    )


@router.get("/profile/facts", response_model=schemas.ProfileFactListResponse)
async def list_profile_facts(request: Request) -> schemas.ProfileFactListResponse:
    learner: LearnerService = request.app.state.learner
    facts = await asyncio.to_thread(learner.list_facts)
    return schemas.ProfileFactListResponse(facts=[_fact_to_schema(f) for f in facts])


@router.post(
    "/profile/facts",
    status_code=201,
    response_model=schemas.ProfileFactResponse,
)
async def create_profile_fact(
    request: Request,
    body: schemas.ProfileFactCreateRequest,
) -> schemas.ProfileFactResponse:
    learner: LearnerService = request.app.state.learner
    created = await asyncio.to_thread(
        learner.add_fact,
        AddFactInput(
            key=body.key,
            value=body.value,
            pinned=body.pinned,
            source_turn_id=body.source_turn_id,
            confidence=body.confidence,
        ),
    )
    _LOG.info("POST /api/profile/facts status=201 id=%s", created.id)
    return _fact_to_schema(created)


@router.patch(
    "/profile/facts/{fact_id}",
    response_model=schemas.ProfileFactResponse,
)
async def patch_profile_fact(
    request: Request,
    fact_id: int,
    body: schemas.ProfileFactPatchRequest,
) -> schemas.ProfileFactResponse:
    learner: LearnerService = request.app.state.learner
    updated = await asyncio.to_thread(
        learner.update_fact,
        fact_id,
        UpdateFactInput(
            key=body.key,
            value=body.value,
            pinned=body.pinned,
        ),
    )
    _LOG.info("PATCH /api/profile/facts/%s status=200", fact_id)
    return _fact_to_schema(updated)


@router.delete("/profile/facts/{fact_id}", status_code=204)
async def delete_profile_fact(request: Request, fact_id: int) -> None:
    learner: LearnerService = request.app.state.learner
    await asyncio.to_thread(learner.delete_fact, fact_id)
    _LOG.info("DELETE /api/profile/facts/%s status=204", fact_id)


@router.post(
    "/observations/{observation_id}/dispute",
    response_model=schemas.ObservationDisputeResponse,
)
async def dispute_observation(
    request: Request,
    observation_id: int,
    body: schemas.ObservationDisputeRequest,
) -> schemas.ObservationDisputeResponse:
    learner: LearnerService = request.app.state.learner
    result = await asyncio.to_thread(
        learner.dispute,
        observation_id,
        body.reason,
        body.note,
    )
    _LOG.info(
        "POST /api/observations/%s/dispute status=200 dispute_id=%s",
        observation_id,
        result.dispute_id,
    )
    return schemas.ObservationDisputeResponse(
        observation_id=result.observation_id,
        dispute_id=result.dispute_id,
        status=result.status,
    )


@router.get("/export")
async def export_data() -> None:
    raise NotImplementedYet("export not implemented")


@router.delete("/data")
async def delete_all_data(body: schemas.DeleteDataRequest) -> None:
    raise NotImplementedYet("delete all data not implemented")


@router.delete("/sessions/{session_id}")
async def delete_session(session_id: int) -> None:
    raise NotImplementedYet("session delete not implemented")
