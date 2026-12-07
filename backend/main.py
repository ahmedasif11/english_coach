from __future__ import annotations

import asyncio
import logging
import os
import secrets
from contextlib import asynccontextmanager
from pathlib import Path
from typing import TYPE_CHECKING

import uvicorn
import yaml
from fastapi import FastAPI
from fastapi.responses import JSONResponse

from backend.analysis.grammar import (
    load_gec_prompts,
    load_grammar_map,
    load_grammar_runtime,
)
from backend.analysis.review import load_review_categories, load_review_prompts
from backend.api.rest import router as api_router
from backend.api.security import ApiSecurityMiddleware
from backend.api.static_ui import router as static_ui_router
from backend.api.ws import router as ws_router
from backend.auth.google import GoogleIdTokenVerifier
from backend.auth.rate_limit import RateLimiter
from backend.auth.routes import router as auth_router
from backend.auth.tokens import TokenService
from backend.conversation.engine import ConversationEngine
from backend.core.clock import Clock, SystemClock
from backend.core.config import Settings, load_settings
from backend.core.errors import CoachError
from backend.core.logging import setup_logging
from backend.core.offline import (
    install_offline_guard,
    resolve_egress_extra_hosts,
    uninstall_offline_guard,
)
from backend.jobs.analyze import AnalyzeDeps, build_analyze_handler
from backend.jobs.runner import JobRunner
from backend.learner.concepts import default_concepts_path, load_concepts, sync_concepts
from backend.learner.service import LearnerService
from backend.models_mgr import ModelManager
from backend.providers.models_config import PROVIDER_ROLE_NAMES, load_models_yaml
from backend.storage.audio_store import AudioStore
from backend.storage.blobs import FileBlobStore
from backend.storage.db import open_database
from backend.storage.local_user import ensure_local_user_and_profile
from backend.storage.models import Session as SessionRow
from backend.storage.retention import sweep_audio
from backend.voice.events import AudioEvent, VoiceEvent
from backend.voice.loop import VoiceLoop

if TYPE_CHECKING:
    from collections.abc import AsyncIterator, Awaitable, Callable

    from sqlalchemy.orm import Session, sessionmaker

_LOG = logging.getLogger(__name__)


def _register_analyze_handler(
    job_runner: JobRunner,
    *,
    analyze_deps: AnalyzeDeps,
    session_factory: sessionmaker[Session],
    data_dir: Path,
    settings: Settings,
    clock: Clock,
) -> None:
    handler = build_analyze_handler(analyze_deps)

    async def _analyze_with_retention(ctx: object) -> None:
        await handler(ctx)  # type: ignore[arg-type]
        try:
            user_id: int | None = None
            payload = getattr(ctx, "payload", None)
            if isinstance(payload, dict) and payload.get("session_id") is not None:
                sid = int(payload["session_id"])

                def _session_user() -> int | None:
                    with session_factory() as db:
                        row = db.get(SessionRow, sid)
                        return int(row.user_id) if row is not None else None

                user_id = await asyncio.to_thread(_session_user)
            await asyncio.to_thread(
                sweep_audio,
                session_factory,
                data_dir,
                settings.audio_retention_days,
                clock.now(),
                user_id=user_id,
            )
        except Exception:
            _LOG.exception("audio retention sweep failed after analyze_session")

    job_runner.register("analyze_session", _analyze_with_retention)


async def restart_job_runner(app: FastAPI) -> JobRunner:
    """Stop the current runner and start a fresh one with the same handlers."""
    old: JobRunner | None = getattr(app.state, "job_runner", None)
    if old is not None:
        await old.stop()
    session_factory: sessionmaker[Session] = app.state.db
    clock = app.state.clock
    settings: Settings = app.state.settings
    runner = JobRunner(session_factory, clock=clock)
    _register_analyze_handler(
        runner,
        analyze_deps=app.state.analyze_deps,
        session_factory=session_factory,
        data_dir=settings.data_dir,
        settings=settings,
        clock=clock,
    )
    await runner.start()
    app.state.job_runner = runner
    return runner


def create_app(settings: Settings | None = None) -> FastAPI:
    resolved = settings or load_settings()
    setup_logging(resolved.log_level)

    @asynccontextmanager
    async def lifespan(app: FastAPI) -> AsyncIterator[None]:
        app.state.settings = resolved
        if getattr(app.state, "clock", None) is None:
            app.state.clock = SystemClock()
        engine, session_factory = open_database(resolved)
        app.state.db = session_factory
        clock = app.state.clock
        with session_factory() as db:
            user_id, _profile = ensure_local_user_and_profile(db, clock)
            concept_entries = load_concepts(default_concepts_path())
            sync_concepts(db, concept_entries)
            db.commit()
        app.state.user_id = user_id
        app.state.learner = LearnerService(session_factory, clock, user_id=user_id)
        model_manager = ModelManager()
        app.state.model_manager = model_manager
        job_runner = JobRunner(session_factory, clock=clock)
        concept_ids = frozenset(e.id for e in concept_entries)
        repo = Path(__file__).resolve().parents[1]
        gmap_path = repo / "content" / "concepts" / "grammar_map.yaml"
        gmap_raw = yaml.safe_load(gmap_path.read_text(encoding="utf-8")) or {}
        gmap_version = str(gmap_raw.get("version", "gmap.v1"))
        analyze_deps = AnalyzeDeps(
            session_factory=session_factory,
            model_manager=model_manager,
            data_dir=resolved.data_dir,
            asr_conf_floor=resolved.asr_conf_floor,
            gec_prompts=load_gec_prompts(),
            grammar_map=load_grammar_map(concept_ids=concept_ids),
            grammar=resolved.grammar,
            grammar_runtime=load_grammar_runtime(grammar_seeds=resolved.grammar.seeds),
            learner=app.state.learner,
            settings=resolved,
            review_categories=load_review_categories(),
            review_prompts=load_review_prompts(),
            gmap_version=gmap_version,
            clock=clock,
        )
        app.state.analyze_deps = analyze_deps
        _register_analyze_handler(
            job_runner,
            analyze_deps=analyze_deps,
            session_factory=session_factory,
            data_dir=resolved.data_dir,
            settings=resolved,
            clock=clock,
        )
        await job_runner.start()
        app.state.job_runner = job_runner
        app.state.audio_store = AudioStore(resolved.data_dir)
        app.state.blobs = FileBlobStore(resolved.data_dir)
        app.state.live_ws_session_id = None
        try:
            await asyncio.to_thread(
                sweep_audio,
                session_factory,
                resolved.data_dir,
                resolved.audio_retention_days,
                clock.now(),
                user_id=user_id,
            )
        except Exception:
            _LOG.exception("audio retention sweep failed at startup")

        def _voice_loop_factory(
            session_id: int,
            emit: Callable[[VoiceEvent], Awaitable[None]],
            emit_audio: Callable[[AudioEvent, bytes], Awaitable[None]],
        ) -> VoiceLoop:
            engine = ConversationEngine(
                session_id,
                session_factory=session_factory,
                model_manager=model_manager,
                settings=resolved,
                emit=emit,
                emit_audio=emit_audio,
                clock=clock,
            )
            return VoiceLoop(
                session_id,
                session_factory=session_factory,
                model_manager=model_manager,
                audio_store=app.state.audio_store,
                settings=resolved,
                emit=emit,
                reply=engine.reply,
                on_start=engine.start,
                on_close=engine.close,
                clock=clock,
            )

        app.state.voice_loop_factory = _voice_loop_factory
        if resolved.offline_guard:
            models_doc = load_models_yaml()
            endpoints = tuple(
                models_doc.provider_role(role).endpoint for role in PROVIDER_ROLE_NAMES
            )
            extra_hosts = resolve_egress_extra_hosts(
                profile=resolved.profile,
                endpoints=endpoints,
                environ=os.environ,
            )
            install_offline_guard(extra_hosts=extra_hosts)
        try:
            yield
        finally:
            await job_runner.stop()
            await model_manager.shutdown()
            engine.dispose()
            if resolved.offline_guard:
                uninstall_offline_guard()

    app = FastAPI(lifespan=lifespan)
    app.state.settings = resolved
    if resolved.profile == "hosted":
        clock_for_auth = SystemClock()
        app.state.token_service = TokenService(resolved.auth_secret or "", clock_for_auth)
        app.state.google_id_token_verifier = GoogleIdTokenVerifier(
            client_id=resolved.google_client_id or "",
            hmac_key=(resolved.auth_secret or "").encode("utf-8"),
            clock=clock_for_auth,
        )
        app.state.rate_limiter = RateLimiter()
    else:
        app.state.api_token = secrets.token_urlsafe(32)
    app.add_middleware(ApiSecurityMiddleware)
    app.include_router(api_router, prefix="/api")
    app.include_router(api_router, prefix="/api/v1")
    app.include_router(auth_router, prefix="/api/auth")
    app.include_router(auth_router, prefix="/api/v1/auth")
    app.include_router(ws_router)
    app.include_router(static_ui_router)

    @app.exception_handler(CoachError)
    async def coach_error_handler(_request: object, exc: CoachError) -> JSONResponse:
        return JSONResponse(
            status_code=exc.http_status,
            content={
                "error": {
                    "code": exc.code,
                    "message": exc.message,
                    "retryable": exc.retryable,
                }
            },
        )

    return app


def run() -> None:
    settings = load_settings()
    uvicorn.run(
        "backend.main:create_app",
        factory=True,
        host=settings.host,
        port=settings.port,
        log_level=settings.log_level.lower(),
    )


if __name__ == "__main__":
    run()
