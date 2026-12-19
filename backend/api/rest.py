from __future__ import annotations

import asyncio
import hashlib
import hmac
import json
import logging
import os
import secrets
from pathlib import Path
from typing import Any

from fastapi import APIRouter, HTTPException, Query, Request, Response
from fastapi.responses import FileResponse, JSONResponse
from sqlalchemy import delete, func, select, text, update
from sqlalchemy.orm import Session, sessionmaker

from backend.analysis.markers import lookup_timed_talk_prompt
from backend.api import schemas
from backend.api.active_session import abandon_session_sync, prepare_for_new_live_session
from backend.api.idempotency import remember_idempotency, replay_idempotency
from backend.api.lexicon import router as lexicon_router
from backend.api.live_slot import session_is_live_sync, user_is_live_sync
from backend.api.plan import router as plan_router
from backend.api.practice import router as practice_router
from backend.api.scenarios_route import router as scenarios_router
from backend.api.security import Unauthorized
from backend.api.summary import router as summary_router
from backend.audio.ingest import extract_multipart_file, ingest_upload, wav_duration_ms
from backend.auth.context import learner_for_request, request_user_id
from backend.auth.refresh_store import revoke_all_for_user
from backend.auth.users import (
    WrongPasswordError,
    get_me_sync,
    update_password_user_email,
)
from backend.conversation.scenarios import lookup_scenario
from backend.conversation.topics import lookup_topic
from backend.core.clock import Clock
from backend.core.config import Settings
from backend.core.errors import (
    AudioNotRetained,
    AuthKind,
    Conflict,
    InvalidScenarioId,
    InvalidTimedTalk,
    InvalidTopicId,
    NotFound,
    PayloadTooLarge,
)
from backend.jobs.runner import JobRunner, JobView, _parse_payload
from backend.learner.schemas import AddFactInput, ProfileFactView, TimedTalkInput, UpdateFactInput
from backend.learner.service import LearnerService
from backend.models_mgr.manager import ModelManager
from backend.models_mgr.registry import ALL_ROLES, LLM_ROLES
from backend.practice.engine import PracticeEngine
from backend.providers.llm_select import effective_llm_provider_name
from backend.providers.models_config import load_models_yaml
from backend.storage.blobs import BlobStore
from backend.storage.db import schema_at_head
from backend.storage.export import build_export_zip, clear_exports_dir
from backend.storage.local_user import clear_local_profile
from backend.storage.models import (
    AppSetting,
    IdempotencyRecord,
    Job,
    LexiconItem,
    Profile,
    Review,
    Turn,
    Usage,
    User,
)
from backend.storage.models import Session as SessionRow
from backend.storage.retention import delete_all_turn_fts, turn_fts_exists
from backend.storage.temp_audio import (
    clear_all_learner_audio_trees,
    hosted_learner_temp_audio_key,
    learner_temp_audio_relpath,
    purge_session_temp_audio,
)
from backend.usage.meter import (
    assert_session_not_capped_sync,
    maybe_log_usage_alert,
    tokens_today_for_user_sync,
)

_LOG = logging.getLogger(__name__)

router = APIRouter(tags=["api"])
router.include_router(practice_router)
router.include_router(plan_router)
router.include_router(summary_router)
router.include_router(lexicon_router)
router.include_router(scenarios_router)

_REVIEW_NOT_READY = "REVIEW_NOT_READY"
_AUDIO_SIGNED_URL_TTL_S = 120


def _is_v1_request(request: Request) -> bool:
    return request.url.path.startswith("/api/v1/")


def _absolute_ws_url(request: Request, session_id: int) -> str:
    ws_scheme = "wss" if request.url.scheme == "https" else "ws"
    host = request.headers.get("host")
    if not host:
        settings = request.app.state.settings
        host = f"{settings.host}:{settings.port}"
    return f"{ws_scheme}://{host}/ws/v1/session/{session_id}"


def _coach_voice_from_config() -> str:
    doc = load_models_yaml()
    return str(doc.provider_role("tts_coach").options.get("voice") or "af_sarah")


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


def _get_profile_sync(
    session_factory: sessionmaker[Session],
    user_id: int,
) -> schemas.ProfileResponse:
    with session_factory() as db:
        row = db.scalars(select(Profile).where(Profile.user_id == user_id)).first()
        return _profile_row_to_response(row)


def _upsert_profile_sync(
    session_factory: sessionmaker[Session],
    clock: Clock,
    user_id: int,
    body: schemas.ProfileUpdateRequest,
) -> schemas.ProfileResponse:
    now = clock.now().isoformat().replace("+00:00", "Z")
    data = body.model_dump(exclude_unset=True)
    with session_factory() as db:
        row = db.scalars(select(Profile).where(Profile.user_id == user_id)).first()
        if row is None:
            row = Profile(user_id=user_id, created_at=now)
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


def _job_health_sync(
    session_factory: sessionmaker[Session],
    user_id: int,
) -> dict[str, int | None]:
    with session_factory() as db:
        queued = (
            db.scalar(
                select(func.count())
                .select_from(Job)
                .where(Job.user_id == user_id, Job.status == "queued")
            )
            or 0
        )
        running_id = db.scalars(
            select(Job.id)
            .where(Job.user_id == user_id, Job.status == "running")
            .order_by(Job.id)
            .limit(1)
        ).first()
        return {
            "queued": int(queued),
            "running": int(running_id) if running_id is not None else None,
        }


def _topic_id_for_create(raw: str | None) -> str | None:
    if raw is None:
        return None
    if not raw.strip():
        raise InvalidTopicId("topic_id must be a known catalog id")
    if lookup_topic(raw) is None:
        raise InvalidTopicId(f"unknown topic_id: {raw}")
    return raw


def _timed_talk_fields_for_create(
    body: schemas.SessionCreateRequest,
    *,
    learner: LearnerService,
    user_id: int,
) -> tuple[str, int, int | None]:
    if body.mode != "timed_talk":
        if (
            body.prompt_id is not None
            or body.duration_s is not None
            or body.retell_of_session_id is not None
        ):
            raise InvalidTimedTalk("timed talk fields require timed_talk mode")
        return "", 90, None

    if body.scenario_id is not None or body.topic_id is not None or body.level is not None:
        raise InvalidTimedTalk("timed_talk cannot be combined with scenario_id, topic_id, or level")

    raw_prompt = body.prompt_id
    if raw_prompt is None or not str(raw_prompt).strip():
        raise InvalidTimedTalk("prompt_id is required for timed_talk mode")
    prompt_id = str(raw_prompt).strip()
    if lookup_timed_talk_prompt(prompt_id) is None:
        raise InvalidTimedTalk(f"unknown prompt_id: {prompt_id}")

    target_s = body.duration_s if body.duration_s is not None else 90
    if target_s not in (60, 90, 120):
        raise InvalidTimedTalk("duration_s must be 60, 90, or 120")

    retell_of: int | None = body.retell_of_session_id
    if retell_of is None:
        return prompt_id, target_s, None

    original = learner.get_timed_talk(user_id, retell_of)
    if original is None:
        raise NotFound(f"session not found: {retell_of}")
    if original.prompt_id != prompt_id:
        raise InvalidTimedTalk("retell prompt_id must match the original session")
    if original.retell_of_session_id is not None:
        raise InvalidTimedTalk("cannot retell a retell session")
    existing_retell = learner.find_retell_session_id(user_id, retell_of)
    if existing_retell is not None:
        raise InvalidTimedTalk("a retell already exists for this session")
    return prompt_id, target_s, retell_of


def _scenario_fields_for_create(
    body: schemas.SessionCreateRequest,
) -> tuple[str | None, str | None, str | None]:
    raw_id = body.scenario_id
    raw_level = body.level
    if raw_id is None and raw_level is None:
        return None, None, None
    if raw_id is None:
        raise InvalidScenarioId("level requires scenario_id")
    if body.mode != "conversation":
        raise InvalidScenarioId("scenario_id requires conversation mode")
    if not raw_id.strip():
        raise InvalidScenarioId("scenario_id must be a known catalog id")
    if lookup_scenario(raw_id) is None:
        raise InvalidScenarioId(f"unknown scenario_id: {raw_id}")
    if body.topic_id is not None:
        raise InvalidScenarioId("scenario_id and topic_id cannot both be set")
    level = raw_level if raw_level is not None else "default"
    if level not in ("easier", "default", "harder"):
        raise InvalidScenarioId(f"invalid level: {level}")
    return raw_id, level, json.dumps({"scenario_level": level}, separators=(",", ":"))


def _create_session_sync(
    session_factory: sessionmaker[Session],
    clock: Clock,
    user_id: int,
    body: schemas.SessionCreateRequest,
    *,
    learner: LearnerService,
    practice: PracticeEngine | None = None,
) -> schemas.SessionCreatedResponse:
    prepare_for_new_live_session(
        session_factory,
        clock,
        practice,
        user_id,
        body.replace_active,
    )
    if body.mode == "timed_talk":
        prompt_id, target_s, retell_of = _timed_talk_fields_for_create(
            body, learner=learner, user_id=user_id,
        )
        topic_id = None
        scenario_id = None
        plan_json = None
    elif body.mode == "guided_talk":
        if body.scenario_id is not None or body.level is not None:
            raise InvalidScenarioId("scenario_id requires conversation mode")
        if (
            body.prompt_id is not None
            or body.duration_s is not None
            or body.retell_of_session_id is not None
        ):
            raise InvalidTimedTalk("timed talk fields require timed_talk mode")
        prompt_id, target_s, retell_of = "", 90, None
        topic_id = _topic_id_for_create(body.topic_id)
        scenario_id = None
        plan_json = None
    else:
        if (
            body.prompt_id is not None
            or body.duration_s is not None
            or body.retell_of_session_id is not None
        ):
            raise InvalidTimedTalk("timed talk fields require timed_talk mode")
        prompt_id, target_s, retell_of = "", 90, None
        topic_id = _topic_id_for_create(body.topic_id)
        scenario_id, _scenario_level, plan_json_str = _scenario_fields_for_create(body)
        plan_json = plan_json_str
    now = clock.now().isoformat().replace("+00:00", "Z")
    with session_factory() as db:
        row = SessionRow(
            user_id=user_id,
            mode=body.mode,
            scenario=body.scenario,
            scenario_id=scenario_id,
            topic_id=topic_id,
            concept_id=body.concept_id,
            plan_json=plan_json,
            status="active",
            started_at=now,
        )
        db.add(row)
        db.commit()
        db.refresh(row)
        session_id = int(row.id)
    if body.mode == "timed_talk":
        learner.upsert_timed_talk(
            user_id,
            session_id,
            TimedTalkInput(
                prompt_id=prompt_id,
                target_s=target_s,  # type: ignore[arg-type]
                retell_of_session_id=retell_of,
                word_count=None,
                fillers_per_100=None,
                markers_json=None,
            ),
        )
    return schemas.SessionCreatedResponse(id=session_id, ws_url=f"/ws/session/{session_id}")


def _session_to_summary(row: SessionRow) -> schemas.SessionSummary:
    return schemas.SessionSummary(
        id=row.id,
        mode=row.mode,
        scenario=row.scenario,
        scenario_id=row.scenario_id,
        topic_id=row.topic_id,
        concept_id=row.concept_id,
        started_at=row.started_at,
        ended_at=row.ended_at,
        status=row.status,
    )


def _list_sessions_sync(
    session_factory: sessionmaker[Session],
    user_id: int,
    limit: int,
    offset: int,
) -> schemas.SessionListResponse:
    with session_factory() as db:
        rows = db.scalars(
            select(SessionRow)
            .where(SessionRow.user_id == user_id)
            .order_by(SessionRow.id.desc())
            .limit(limit)
            .offset(offset)
        ).all()
        return schemas.SessionListResponse(
            sessions=[_session_to_summary(r) for r in rows],
            limit=limit,
            offset=offset,
        )


def _get_session_sync(
    session_factory: sessionmaker[Session],
    user_id: int,
    session_id: int,
) -> schemas.SessionSummary:
    with session_factory() as db:
        row = db.get(SessionRow, session_id)
        if row is None or int(row.user_id) != user_id:
            raise NotFound(f"session not found: {session_id}")
        return _session_to_summary(row)


def _end_practice_session_sync(
    session_factory: sessionmaker[Session],
    clock: Clock,
    user_id: int,
    session_id: int,
) -> None:
    now = clock.now().isoformat().replace("+00:00", "Z")
    with session_factory() as db:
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
            exists_row = db.get(SessionRow, session_id)
            exists = exists_row is not None and int(exists_row.user_id) == user_id
            if exists:
                raise Conflict("session is not active")
            raise NotFound(f"session not found: {session_id}")
        db.commit()


def _session_mode_sync(
    session_factory: sessionmaker[Session],
    user_id: int,
    session_id: int,
) -> str | None:
    with session_factory() as db:
        row = db.get(SessionRow, session_id)
        if row is None or int(row.user_id) != user_id:
            raise NotFound(f"session not found: {session_id}")
        return row.mode


def _end_session_begin_sync(
    session_factory: sessionmaker[Session],
    clock: Clock,
    user_id: int,
    session_id: int,
) -> None:
    now = clock.now().isoformat().replace("+00:00", "Z")
    with session_factory() as db:
        result = db.execute(
            update(SessionRow)
            .where(
                SessionRow.id == session_id,
                SessionRow.user_id == user_id,
                SessionRow.status == "active",
            )
            .values(status="analyzing", ended_at=now)
        )
        if result.rowcount == 0:
            exists_row = db.get(SessionRow, session_id)
            exists = exists_row is not None and int(exists_row.user_id) == user_id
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
    user_id: int,
    session_id: int,
) -> int:
    """Mark session analyzing and enqueue analyze_session. Returns job id."""
    await asyncio.to_thread(_end_session_begin_sync, session_factory, clock, user_id, session_id)
    payload = {"session_id": session_id, "stages": {}, "progress": 0.0}
    try:
        job_id = await asyncio.to_thread(runner.enqueue, "analyze_session", payload)
    except Exception:
        await asyncio.to_thread(_end_session_rollback_sync, session_factory, session_id)
        raise
    return job_id


def _latest_analyze_job_for_session(
    db: Session,
    user_id: int,
    session_id: int,
) -> tuple[int | None, float | None]:
    rows = db.scalars(
        select(Job)
        .where(Job.user_id == user_id, Job.type == "analyze_session")
        .order_by(Job.id.desc())
    ).all()
    for row in rows:
        payload = _parse_payload(row.payload_json)
        if int(payload.get("session_id", -1)) != session_id:
            continue
        progress_raw = payload.get("progress")
        progress: float | None = None
        if isinstance(progress_raw, (int, float)):
            progress = max(0.0, min(1.0, float(progress_raw)))
        return int(row.id), progress
    return None, None


def _get_review_sync(
    session_factory: sessionmaker[Session],
    user_id: int,
    session_id: int,
) -> schemas.ReviewResponse | tuple[str, str | None, float | None, int | None]:
    with session_factory() as db:
        session_row = db.get(SessionRow, session_id)
        if session_row is None or int(session_row.user_id) != user_id:
            raise NotFound(f"session not found: {session_id}")
        review = db.scalars(select(Review).where(Review.session_id == session_id)).first()
        if review is None:
            job_id, progress = _latest_analyze_job_for_session(db, user_id, session_id)
            return _REVIEW_NOT_READY, session_row.status, progress, job_id
        content = _json_dict(review.content_json)
        raw_cands = content.get("lexicon_candidates")
        if isinstance(raw_cands, list) and raw_cands:
            cand_ids = [
                int(c["id"])
                for c in raw_cands
                if isinstance(c, dict) and c.get("id") is not None
            ]
            if cand_ids:
                still_proposed = {
                    int(row.id)
                    for row in db.scalars(
                        select(LexiconItem).where(
                            LexiconItem.user_id == user_id,
                            LexiconItem.id.in_(cand_ids),
                            LexiconItem.status == "proposed",
                        )
                    )
                }
                filtered = [
                    c
                    for c in raw_cands
                    if isinstance(c, dict) and int(c.get("id", -1)) in still_proposed
                ]
                if filtered:
                    content = {**content, "lexicon_candidates": filtered}
                else:
                    content = {k: v for k, v in content.items() if k != "lexicon_candidates"}
        return schemas.ReviewResponse(
            session_id=session_id,
            status=session_row.status,
            content=content,
            generated_at=review.generated_at,
        )


def _insert_review_sync(
    session_factory: sessionmaker[Session],
    user_id: int,
    session_id: int,
    content: dict[str, Any],
    generated_at: str,
) -> None:
    with session_factory() as db:
        db.add(
            Review(
                user_id=user_id,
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


def _audio_upload_key(session_id: int, turn_idx: int) -> str:
    return learner_temp_audio_relpath(session_id, turn_idx)


def _hosted_audio_upload_key(user_id: int, session_id: int, turn_idx: int) -> str:
    return hosted_learner_temp_audio_key(user_id, session_id, turn_idx)


def _blob_store_presigns(blobs: BlobStore) -> bool:
    signed = getattr(blobs, "signed_url", None)
    return callable(signed)


def _audio_upload_key_for_store(
    blobs: BlobStore,
    user_id: int,
    session_id: int,
    turn_idx: int,
) -> str:
    if _blob_store_presigns(blobs):
        return _hosted_audio_upload_key(user_id, session_id, turn_idx)
    return _audio_upload_key(session_id, turn_idx)


def _next_turn_idx(db: Session, session_id: int) -> int:
    current = db.scalar(select(func.max(Turn.idx)).where(Turn.session_id == session_id))
    return 0 if current is None else int(current) + 1


def _audio_file_signature(turn_id: int, exp: int, auth_secret: str) -> str:
    message = f"{turn_id}.{exp}"
    return hmac.new(
        auth_secret.encode("utf-8"),
        message.encode("utf-8"),
        hashlib.sha256,
    ).hexdigest()


def _verify_audio_file_signature(
    turn_id: int,
    exp: int,
    sig: str,
    auth_secret: str,
    *,
    now_ts: int,
) -> None:
    if exp < now_ts:
        raise Unauthorized("missing or invalid token")
    expected = _audio_file_signature(turn_id, exp, auth_secret)
    if not secrets.compare_digest(sig, expected):
        raise Unauthorized("missing or invalid token")


def _absolute_audio_file_url(request: Request, turn_id: int, exp: int, sig: str) -> str:
    scheme = request.url.scheme
    host = request.headers.get("host")
    if not host:
        settings = request.app.state.settings
        host = f"{settings.host}:{settings.port}"
    return f"{scheme}://{host}/api/v1/audio/{turn_id}/file?exp={exp}&sig={sig}"


def _persist_uploaded_turn_sync(
    session_factory: sessionmaker[Session],
    blobs: BlobStore,
    session_id: int,
    user_id: int,
    wav_bytes: bytes,
    *,
    settings: Settings,
    clock: Clock,
) -> schemas.TurnUploadResponse:
    duration_ms = wav_duration_ms(wav_bytes)
    with session_factory() as db:
        session_row = db.get(SessionRow, session_id)
        if session_row is None or int(session_row.user_id) != user_id:
            raise NotFound(f"session not found: {session_id}")
        if session_row.status != "active":
            raise Conflict("session is not active")
    assert_session_not_capped_sync(
        session_factory,
        session_id,
        settings=settings,
        now=clock.now(),
    )
    with session_factory() as db:
        idx = _next_turn_idx(db, session_id)
        audio_key = _audio_upload_key_for_store(blobs, user_id, session_id, idx)
        blobs.put(audio_key, wav_bytes)
        turn = Turn(
            session_id=session_id,
            idx=idx,
            speaker="learner",
            text_display=None,
            audio_path=audio_key,
            asr_info_json=json.dumps({}),
        )
        db.add(turn)
        try:
            db.commit()
        except Exception:
            db.rollback()
            blobs.delete(audio_key)
            raise
        db.refresh(turn)
        return schemas.TurnUploadResponse(
            id=turn.id,
            idx=idx,
            duration_ms=duration_ms,
            audio_path=audio_key,
        )


def _assert_turn_audio_route(
    turn_id: int,
    user_id: int,
    session_factory: sessionmaker[Session],
) -> None:
    with session_factory() as db:
        turn = db.get(Turn, turn_id)
        if turn is None or turn.speaker != "learner":
            raise NotFound(f"audio not found: {turn_id}")
        session_row = db.get(SessionRow, int(turn.session_id))
        if session_row is None or int(session_row.user_id) != user_id:
            raise NotFound(f"audio not found: {turn_id}")
    raise AudioNotRetained("learner audio is not retained after analysis")


def _turn_owner_user_id(session_factory: sessionmaker[Session], turn_id: int) -> int:
    with session_factory() as db:
        turn = db.get(Turn, turn_id)
        if turn is None:
            raise NotFound(f"audio not found: {turn_id}")
        session_row = db.get(SessionRow, int(turn.session_id))
        if session_row is None:
            raise NotFound(f"audio not found: {turn_id}")
        return int(session_row.user_id)


@router.get("/audio/{turn_id}", response_model=None)
async def get_turn_audio(request: Request, turn_id: int) -> None:
    user_id = request_user_id(request)
    await asyncio.to_thread(
        _assert_turn_audio_route,
        turn_id,
        user_id,
        request.app.state.db,
    )


@router.get("/audio/{turn_id}/file")
async def get_turn_audio_file(
    request: Request,
    turn_id: int,
    exp: int = Query(...),
    sig: str = Query(...),
) -> FileResponse:
    settings = request.app.state.settings
    if settings.profile != "hosted":
        raise NotFound("not found")
    auth_secret = settings.auth_secret or ""
    clock = request.app.state.clock
    await asyncio.to_thread(
        _verify_audio_file_signature,
        turn_id,
        exp,
        sig,
        auth_secret,
        now_ts=int(clock.now().timestamp()),
    )
    owner_id = await asyncio.to_thread(_turn_owner_user_id, request.app.state.db, turn_id)
    await asyncio.to_thread(
        _assert_turn_audio_route,
        turn_id,
        owner_id,
        request.app.state.db,
    )
    raise AudioNotRetained("learner audio is not retained after analysis")


@router.post(
    "/sessions/{session_id}/turns",
    status_code=201,
    response_model=schemas.TurnUploadResponse,
)
async def upload_session_turn(
    request: Request,
    session_id: int,
) -> schemas.TurnUploadResponse:
    if not _is_v1_request(request):
        raise NotFound("not found")
    content_length = request.headers.get("content-length")
    if content_length is not None:
        try:
            if int(content_length) > 8 * 1024 * 1024:
                raise PayloadTooLarge("upload exceeds 8 MiB limit")
        except ValueError:
            pass
    body = await request.body()
    header_ct = request.headers.get("content-type")
    if header_ct and "multipart/form-data" in header_ct.lower():
        try:
            raw, upload_ct = extract_multipart_file(body, header_ct)
        except ValueError as exc:
            raise HTTPException(status_code=422, detail=str(exc)) from exc
    else:
        raw = body
        upload_ct = header_ct
    if not raw:
        raise HTTPException(status_code=422, detail="field required")
    settings = request.app.state.settings
    temp_dir = settings.data_dir / "tmp" / "ingest"
    wav = await asyncio.to_thread(
        ingest_upload,
        upload_ct,
        raw,
        temp_dir=temp_dir,
    )
    blobs: BlobStore = request.app.state.blobs
    created = await asyncio.to_thread(
        _persist_uploaded_turn_sync,
        request.app.state.db,
        blobs,
        session_id,
        request_user_id(request),
        wav,
        settings=settings,
        clock=request.app.state.clock,
    )
    _LOG.info(
        "POST /api/v1/sessions/%s/turns status=201 turn_id=%s",
        session_id,
        created.id,
    )
    return created


def _effective_providers_by_role(environ: dict[str, str] | None = None) -> dict[str, str]:
    doc = load_models_yaml()
    env = dict(os.environ) if environ is None else environ
    providers: dict[str, str] = {}
    for role in ALL_ROLES:
        role_cfg = doc.provider_role(role)  # type: ignore[arg-type]
        if role in LLM_ROLES:
            providers[role] = effective_llm_provider_name(role_cfg, environ=env)
        else:
            providers[role] = role_cfg.provider
    return providers


@router.get("/meta", response_model=schemas.MetaResponse)
async def get_meta(request: Request) -> schemas.MetaResponse:
    if not _is_v1_request(request):
        raise NotFound("not found")
    return schemas.MetaResponse(voices=[_coach_voice_from_config()])


@router.get("/health", response_model=schemas.HealthResponse)
async def get_health(request: Request) -> schemas.HealthResponse:
    settings = request.app.state.settings
    session_factory: sessionmaker[Session] = request.app.state.db
    model_manager: ModelManager = request.app.state.model_manager
    jobs = await asyncio.to_thread(_job_health_sync, session_factory, request.app.state.user_id)
    return schemas.HealthResponse(
        status="ok",
        profile=settings.profile,
        providers=_effective_providers_by_role(),
        version=_app_version(),
        models=model_manager.health(),
        jobs=jobs,
    )


@router.get("/health/ready", response_model=schemas.HealthReadyResponse)
async def get_health_ready(request: Request) -> JSONResponse | schemas.HealthReadyResponse:
    settings = request.app.state.settings
    if await asyncio.to_thread(schema_at_head, settings):
        return schemas.HealthReadyResponse(ready=True)
    return JSONResponse(
        status_code=503,
        content=schemas.HealthReadyResponse(ready=False, reason="migrations").model_dump(),
    )


@router.get("/profile", response_model=schemas.ProfileResponse)
async def get_profile(request: Request) -> schemas.ProfileResponse:
    return await asyncio.to_thread(
        _get_profile_sync,
        request.app.state.db,
        request_user_id(request),
    )


@router.put("/profile", response_model=schemas.ProfileResponse)
async def put_profile(
    request: Request,
    body: schemas.ProfileUpdateRequest,
) -> schemas.ProfileResponse:
    return await asyncio.to_thread(
        _upsert_profile_sync,
        request.app.state.db,
        request.app.state.clock,
        request_user_id(request),
        body,
    )


@router.post("/sessions", status_code=201, response_model=schemas.SessionCreatedResponse)
async def create_session(
    request: Request,
    body: schemas.SessionCreateRequest,
) -> schemas.SessionCreatedResponse | JSONResponse:
    user_id = request_user_id(request)
    body_bytes = body.model_dump_json().encode()
    if _is_v1_request(request):
        replay = replay_idempotency(request, user_id=user_id, body_bytes=body_bytes)
        if replay is not None:
            return replay
    created = await asyncio.to_thread(
        _create_session_sync,
        request.app.state.db,
        request.app.state.clock,
        user_id,
        body,
        learner=learner_for_request(request),
        practice=request.app.state.practice,
    )
    if _is_v1_request(request):
        response = schemas.SessionCreatedResponse(
            id=created.id,
            ws_url=_absolute_ws_url(request, created.id),
        )
        remember_idempotency(
            request,
            user_id=user_id,
            status_code=201,
            body=response.model_dump(),
            body_bytes=body_bytes,
        )
        _LOG.info("POST %s status=201 id=%s", request.url.path, created.id)
        return response
    _LOG.info("POST /api/sessions status=201 id=%s", created.id)
    return created


@router.get("/sessions", response_model=schemas.SessionListResponse)
async def list_sessions(
    request: Request,
    limit: int = Query(50, ge=1, le=200),
    offset: int = Query(0, ge=0),
) -> schemas.SessionListResponse:
    return await asyncio.to_thread(
        _list_sessions_sync, request.app.state.db, request_user_id(request), limit, offset
    )


@router.get("/sessions/{session_id}", response_model=schemas.SessionSummary)
async def get_session(request: Request, session_id: int) -> schemas.SessionSummary:
    return await asyncio.to_thread(
        _get_session_sync, request.app.state.db, request_user_id(request), session_id
    )


@router.post(
    "/sessions/{session_id}/end",
    status_code=202,
    response_model=schemas.SessionEndResponse,
)
async def end_session(
    request: Request, session_id: int
) -> schemas.SessionEndResponse | JSONResponse:
    user_id = request_user_id(request)
    body_bytes = b"{}"
    if _is_v1_request(request):
        replay = replay_idempotency(request, user_id=user_id, body_bytes=body_bytes)
        if replay is not None:
            return replay
    session_factory = request.app.state.db
    clock = request.app.state.clock
    runner: JobRunner = request.app.state.job_runner

    mode = await asyncio.to_thread(
        _session_mode_sync,
        session_factory,
        user_id,
        session_id,
    )
    if mode == "practice":
        await asyncio.to_thread(
            _end_practice_session_sync,
            session_factory,
            clock,
            user_id,
            session_id,
        )
        response = schemas.SessionEndResponse(session_id=session_id, status="ended")
    else:
        job_id = await end_session_and_enqueue(
            session_factory, clock, runner, user_id, session_id
        )
        response = schemas.SessionEndResponse(
            session_id=session_id,
            status="analyzing",
            job_id=job_id,
        )
    if _is_v1_request(request):
        remember_idempotency(
            request,
            user_id=user_id,
            status_code=202,
            body=response.model_dump(),
            body_bytes=body_bytes,
        )
    if response.status == "ended":
        _LOG.info("POST /api/sessions/%s/end status=202 session_status=ended", session_id)
    else:
        _LOG.info(
            "POST /api/sessions/%s/end status=202 job_id=%s",
            session_id,
            response.job_id,
        )
    return response


@router.post(
    "/sessions/{session_id}/abandon",
    status_code=200,
    response_model=schemas.SessionAbandonResponse,
)
async def abandon_session(
    request: Request, session_id: int
) -> schemas.SessionAbandonResponse | JSONResponse:
    user_id = request_user_id(request)
    body_bytes = b"{}"
    if _is_v1_request(request):
        replay = replay_idempotency(request, user_id=user_id, body_bytes=body_bytes)
        if replay is not None:
            return replay
    await asyncio.to_thread(
        abandon_session_sync,
        request.app.state.db,
        request.app.state.clock,
        request.app.state.practice,
        user_id,
        session_id,
    )
    response = schemas.SessionAbandonResponse(session_id=session_id)
    if _is_v1_request(request):
        remember_idempotency(
            request,
            user_id=user_id,
            status_code=200,
            body=response.model_dump(),
            body_bytes=body_bytes,
        )
    _LOG.info("POST /api/sessions/%s/abandon status=200 session_status=ended", session_id)
    return response


@router.get("/sessions/{session_id}/review", response_model=None)
async def get_review(request: Request, session_id: int) -> schemas.ReviewResponse | JSONResponse:
    result = await asyncio.to_thread(
        _get_review_sync, request.app.state.db, request_user_id(request), session_id
    )
    if isinstance(result, tuple):
        code, status, progress, job_id = result
        content: dict[str, Any] = {
            "error": {
                "code": code,
                "message": "review not ready",
                "retryable": True,
            },
            "status": status,
        }
        if progress is not None:
            content["progress"] = progress
        if job_id is not None:
            content["job_id"] = job_id
        return JSONResponse(status_code=404, content=content)
    return result


@router.get("/jobs/{job_id}", response_model=JobView)
async def get_job(request: Request, job_id: int) -> JobView:
    runner: JobRunner = request.app.state.job_runner
    user_id = request_user_id(request)

    def _get() -> JobView:
        try:
            return runner.get(job_id, user_id=user_id)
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
    learner = learner_for_request(request)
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
    learner = learner_for_request(request)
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
    learner = learner_for_request(request)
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
    learner = learner_for_request(request)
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
    learner = learner_for_request(request)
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


def _analyze_jobs_blocking(
    session_factory: sessionmaker[Session],
    session_id: int,
) -> bool:
    with session_factory() as db:
        rows = db.scalars(
            select(Job).where(
                Job.type == "analyze_session",
                Job.status.in_(("queued", "running")),
            )
        ).all()
        for row in rows:
            payload = _parse_payload(row.payload_json)
            if int(payload.get("session_id", -1)) == session_id:
                return True
    return False


def _delete_session_sync(
    session_factory: sessionmaker[Session],
    learner: LearnerService,
    data_dir: Path,
    user_id: int,
    session_id: int,
    *,
    blobs: BlobStore,
) -> None:
    with session_factory() as db:
        row = db.get(SessionRow, session_id)
        if row is None or int(row.user_id) != user_id:
            raise NotFound(f"session not found: {session_id}")
        if row.status == "active":
            raise Conflict("session is active")

        audio_paths = [
            p
            for p in db.scalars(
                select(Turn.audio_path).where(
                    Turn.session_id == session_id,
                    Turn.speaker == "learner",
                    Turn.audio_path.is_not(None),
                )
            ).all()
            if p
        ]

        evidence = learner.delete_session_evidence(db, session_id)

        job_rows = db.scalars(
            select(Job).where(Job.user_id == user_id, Job.type == "analyze_session")
        ).all()
        for job in job_rows:
            payload = _parse_payload(job.payload_json)
            if int(payload.get("session_id", -1)) == session_id:
                db.delete(job)
        db.delete(row)
        engine = db.get_bind()
        if turn_fts_exists(engine):
            db.execute(text("INSERT INTO turn_fts(turn_fts) VALUES ('rebuild')"))
        db.commit()
        _LOG.info("delete_session_evidence session_id=%s observations=%s", session_id, evidence)

    purge_session_temp_audio(
        data_dir,
        session_id,
        user_id,
        audio_paths,
        blobs=blobs,
    )
    _LOG.info(
        "session deleted id=%s observations_removed=%s",
        session_id,
        evidence,
    )


def _vacuum_sync(session_factory: sessionmaker[Session]) -> None:
    with session_factory() as db:
        engine = db.get_bind()
    with engine.connect().execution_options(isolation_level="AUTOCOMMIT") as conn:
        conn.execute(text("VACUUM"))


def _clear_audio_tree(data_dir: Path) -> None:
    clear_all_learner_audio_trees(data_dir)


def _delete_all_db_sync(
    session_factory: sessionmaker[Session],
    learner: LearnerService,
    clock: Clock,
    user_id: int,
) -> None:
    with session_factory() as db:
        learner.delete_all_personal(db, user_id)
        engine = db.get_bind()
        if turn_fts_exists(engine):
            delete_all_turn_fts(db)
        owned_sessions = list(
            db.scalars(select(SessionRow.id).where(SessionRow.user_id == user_id)).all()
        )
        if owned_sessions:
            db.execute(delete(Turn).where(Turn.session_id.in_(owned_sessions)))
        db.execute(delete(Review).where(Review.user_id == user_id))
        db.execute(delete(SessionRow).where(SessionRow.user_id == user_id))
        db.execute(delete(Job).where(Job.user_id == user_id))
        db.execute(delete(IdempotencyRecord).where(IdempotencyRecord.user_id == user_id))
        db.execute(delete(AppSetting).where(AppSetting.user_id == user_id))
        clear_local_profile(db, user_id, clock)
        db.commit()
    _LOG.info("delete_all_personal committed user_id=%s", user_id)


def _delete_hosted_account_sync(
    session_factory: sessionmaker[Session],
    learner: LearnerService,
    clock: Clock,
    user_id: int,
    data_dir: Path,
    *,
    blobs: BlobStore,
) -> None:
    now = clock.now().isoformat().replace("+00:00", "Z")
    session_ids: list[int] = []
    paths_by_session: dict[int, list[str]] = {}
    with session_factory() as db:
        learner.delete_all_personal(db, user_id)
        session_ids = list(
            db.scalars(select(SessionRow.id).where(SessionRow.user_id == user_id)).all()
        )
        if session_ids:
            for sid, path in db.execute(
                select(Turn.session_id, Turn.audio_path).where(
                    Turn.session_id.in_(session_ids),
                    Turn.speaker == "learner",
                    Turn.audio_path.is_not(None),
                )
            ).all():
                if path:
                    paths_by_session.setdefault(int(sid), []).append(path)
        if session_ids:
            db.execute(delete(Turn).where(Turn.session_id.in_(session_ids)))
        db.execute(delete(Review).where(Review.user_id == user_id))
        db.execute(delete(SessionRow).where(SessionRow.user_id == user_id))
        db.execute(delete(Job).where(Job.user_id == user_id))
        db.execute(delete(IdempotencyRecord).where(IdempotencyRecord.user_id == user_id))
        db.execute(delete(AppSetting).where(AppSetting.user_id == user_id))
        db.execute(delete(Usage).where(Usage.user_id == user_id))
        engine = db.get_bind()
        if turn_fts_exists(engine):
            db.execute(text("INSERT INTO turn_fts(turn_fts) VALUES ('rebuild')"))
        user = db.get(User, user_id)
        if user is not None:
            user.deleted_at = now
        db.commit()
    for sid in session_ids:
        purge_session_temp_audio(
            data_dir,
            sid,
            user_id,
            paths_by_session.get(sid, []),
            blobs=blobs,
        )
    revoke_all_for_user(session_factory, user_id, clock)
    _LOG.info("delete_hosted_account committed user_id=%s", user_id)


@router.get("/me", response_model=schemas.MeResponse)
async def get_me(request: Request) -> schemas.MeResponse:
    user_id = request_user_id(request)
    display_email, auth_kind, created_at = await asyncio.to_thread(
        get_me_sync,
        request.app.state.db,
        user_id,
    )
    _LOG.info("GET /api/me status=200 user_id=%s", user_id)
    return schemas.MeResponse(
        display_email=display_email,
        auth_kind=auth_kind,  # type: ignore[arg-type]
        created_at=created_at,
    )


@router.patch("/me", response_model=schemas.MeResponse)
async def patch_me(request: Request, body: schemas.PatchMeRequest) -> schemas.MeResponse:
    user_id = request_user_id(request)
    session_factory = request.app.state.db
    try:
        await asyncio.to_thread(
            update_password_user_email,
            session_factory,
            user_id,
            email=body.display_email,
            current_password=body.current_password,
        )
    except WrongPasswordError:
        raise Unauthorized("invalid credentials") from None
    except AuthKind:
        raise
    except Conflict:
        raise
    display_email, auth_kind, created_at = await asyncio.to_thread(
        get_me_sync,
        session_factory,
        user_id,
    )
    _LOG.info("PATCH /api/me status=200 user_id=%s", user_id)
    return schemas.MeResponse(
        display_email=display_email,
        auth_kind=auth_kind,  # type: ignore[arg-type]
        created_at=created_at,
    )


@router.get("/me/usage", response_model=schemas.UsageResponse)
async def get_my_usage(request: Request) -> schemas.UsageResponse:
    if not _is_v1_request(request):
        raise NotFound("not found")
    settings: Settings = request.app.state.settings
    if settings.profile != "hosted":
        raise NotFound("not found")
    user_id = request_user_id(request)
    clock = request.app.state.clock
    tokens_today = await asyncio.to_thread(
        tokens_today_for_user_sync,
        request.app.state.db,
        user_id,
        clock.now(),
    )
    alert = maybe_log_usage_alert(
        user_id,
        tokens_today,
        settings.usage_alert_tokens,
    )
    _LOG.info(
        "GET /api/v1/me/usage status=200 user_id=%s tokens_today=%s alert=%s",
        user_id,
        tokens_today,
        alert,
    )
    return schemas.UsageResponse(tokens_today=tokens_today, alert=alert)


@router.delete("/me", status_code=204, response_class=Response)
async def delete_me(request: Request) -> Response:
    if request.app.state.settings.profile != "hosted":
        raise NotFound("not found")
    user_id = request_user_id(request)
    engine = request.app.state.db_engine
    if await asyncio.to_thread(user_is_live_sync, engine, user_id):
        raise Conflict("live session in progress")
    await asyncio.to_thread(
        _delete_hosted_account_sync,
        request.app.state.db,
        learner_for_request(request),
        request.app.state.clock,
        user_id,
        request.app.state.settings.data_dir,
        blobs=request.app.state.blobs,
    )
    _LOG.info("DELETE /api/me status=204 user_id=%s", user_id)
    return Response(status_code=204)


@router.get("/export")
async def export_data(request: Request) -> FileResponse:
    settings = request.app.state.settings
    clock = request.app.state.clock
    zip_path, sessions, byte_size = await asyncio.to_thread(
        build_export_zip,
        request.app.state.db,
        settings.data_dir,
        user_id=request_user_id(request),
        now=clock.now(),
    )
    _LOG.info("GET /api/export status=200 sessions=%s bytes=%s", sessions, byte_size)
    return FileResponse(
        zip_path,
        media_type="application/zip",
        filename=zip_path.name,
    )


@router.delete("/data", status_code=204, response_class=Response)
async def delete_all_data(request: Request, body: schemas.DeleteDataRequest) -> Response:
    if request.app.state.settings.profile == "hosted":
        raise NotFound("not found")
    engine = request.app.state.db_engine
    user_id = int(request.app.state.user_id)
    if await asyncio.to_thread(user_is_live_sync, engine, user_id):
        raise Conflict("live session in progress")
    session_factory: sessionmaker[Session] = request.app.state.db
    learner: LearnerService = request.app.state.learner
    settings = request.app.state.settings
    runner: JobRunner = request.app.state.job_runner

    await runner.stop()
    try:
        await asyncio.to_thread(
            _delete_all_db_sync,
            session_factory,
            learner,
            request.app.state.clock,
            request.app.state.user_id,
        )
        await asyncio.to_thread(_clear_audio_tree, settings.data_dir)
        await asyncio.to_thread(clear_exports_dir, settings.data_dir)
    finally:
        from backend.main import restart_job_runner

        await restart_job_runner(request.app)

    _LOG.info("DELETE /api/data status=204")
    return Response(status_code=204)


@router.delete("/sessions/{session_id}", status_code=204, response_class=Response)
async def delete_session(request: Request, session_id: int) -> Response:
    user_id = request_user_id(request)
    engine = request.app.state.db_engine
    session_factory = request.app.state.db
    if await asyncio.to_thread(
        session_is_live_sync,
        session_factory,
        engine,
        user_id=user_id,
        session_id=session_id,
    ):
        raise Conflict("session has live websocket")
    if _analyze_jobs_blocking(session_factory, session_id):
        raise Conflict("analyze job in progress")

    with session_factory() as db:
        row = db.get(SessionRow, session_id)
        if row is None or int(row.user_id) != request_user_id(request):
            raise NotFound(f"session not found: {session_id}")
        if row.status == "active":
            raise Conflict("session is active")

    await asyncio.to_thread(
        _delete_session_sync,
        session_factory,
        learner_for_request(request),
        request.app.state.settings.data_dir,
        request_user_id(request),
        session_id,
        blobs=request.app.state.blobs,
    )
    _LOG.info("DELETE /api/sessions/%s status=204", session_id)
    return Response(status_code=204)
