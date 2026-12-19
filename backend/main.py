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
from backend.auth.google import GoogleIdTokenVerifier, fetch_google_jwks_certs
from backend.auth.local_secret import load_or_create_local_auth_secret
from backend.auth.rate_limit import RateLimiter
from backend.auth.routes import router as auth_router
from backend.auth.tokens import TokenService
from backend.conversation.engine import ConversationEngine
from backend.core.clock import SystemClock
from backend.core.config import Settings, load_settings
from backend.core.errors import CoachError
from backend.core.logging import setup_logging
from backend.core.offline import (
    install_offline_guard,
    resolve_egress_extra_hosts,
    uninstall_offline_guard,
)
from backend.jobs.analyze import AnalyzeDeps
from backend.jobs.runner import JobRunner
from backend.jobs.wiring import register_analyze_handler
from backend.learner.concepts import default_concepts_path, load_concepts, sync_concepts
from backend.learner.service import LearnerService
from backend.models_mgr import ModelManager
from backend.planner.planner import PlannerService
from backend.practice.engine import PracticeEngine
from backend.practice.propose import (
    PracticeProposer,
    make_model_manager_corrector_fn,
    make_model_manager_propose_llm,
)
from backend.providers.models_config import PROVIDER_ROLE_NAMES, load_models_yaml
from backend.storage.audio_store import AudioStore
from backend.storage.blobs import open_blob_store
from backend.storage.db import open_database, schema_at_head
from backend.storage.local_user import ensure_local_user_and_profile
from backend.storage.models import Session as SessionRow
from backend.storage.retention import sweep_audio
from backend.voice.events import AudioEvent, VoiceEvent
from backend.voice.loop import VoiceLoop

if TYPE_CHECKING:
    from collections.abc import AsyncIterator, Awaitable, Callable

    from sqlalchemy.orm import Session, sessionmaker

_LOG = logging.getLogger(__name__)


async def restart_job_runner(app: FastAPI) -> JobRunner:
    """Stop the current runner and start a fresh one with the same handlers."""
    old: JobRunner | None = getattr(app.state, "job_runner", None)
    if old is not None:
        await old.stop()
    session_factory: sessionmaker[Session] = app.state.db
    clock = app.state.clock
    settings: Settings = app.state.settings
    runner = JobRunner(session_factory, clock=clock)
    register_analyze_handler(
        runner,
        analyze_deps=app.state.analyze_deps,
        session_factory=session_factory,
        data_dir=settings.data_dir,
        settings=settings,
        clock=clock,
        blobs=app.state.blobs,
    )
    await runner.start(
        retention_interval_s=settings.retention_interval_s,
        data_dir=settings.data_dir,
        temp_audio_ttl_s=settings.temp_audio_ttl_s,
    )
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
        app.state.db_engine = engine
        clock = app.state.clock
        concept_entries = load_concepts(default_concepts_path())
        if schema_at_head(resolved):
            with session_factory() as db:
                user_id, _profile = ensure_local_user_and_profile(db, clock)
                sync_concepts(db, concept_entries)
                db.commit()
        else:
            user_id = 0
        app.state.user_id = user_id
        learner = LearnerService(session_factory, clock)
        app.state.learner = learner
        model_manager = ModelManager()
        app.state.model_manager = model_manager
        grammar_seeds_list = list(resolved.grammar.seeds)
        gec_prompts_for_practice = load_gec_prompts()
        practice_proposer = PracticeProposer(
            session_factory=session_factory,
            clock=clock,
            propose_llm=make_model_manager_propose_llm(
                model_manager,
                grammar_seeds=grammar_seeds_list,
            ),
            corrector=make_model_manager_corrector_fn(
                model_manager,
                gec_prompts=gec_prompts_for_practice,
                grammar_seeds=grammar_seeds_list,
                grammar_num_predict=resolved.grammar.num_predict,
            ),
            gec_prompts=gec_prompts_for_practice,
            grammar_seeds=grammar_seeds_list,
        )
        practice = PracticeEngine(
            session_factory,
            clock,
            learner,
            practice_proposer=practice_proposer,
        )
        practice.configure_speech(data_dir=resolved.data_dir, model_manager=model_manager)
        app.state.practice = practice
        app.state.planner = PlannerService(
            session_factory,
            clock,
            learner,
            settings=resolved,
        )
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
            planner=app.state.planner,
        )
        app.state.analyze_deps = analyze_deps
        app.state.audio_store = AudioStore(resolved.data_dir)
        app.state.blobs = open_blob_store(resolved)
        register_analyze_handler(
            job_runner,
            analyze_deps=analyze_deps,
            session_factory=session_factory,
            data_dir=resolved.data_dir,
            settings=resolved,
            clock=clock,
            blobs=app.state.blobs,
        )
        app.state.job_runner = job_runner
        if resolved.embed_worker:
            await job_runner.start(
                retention_interval_s=resolved.retention_interval_s,
                data_dir=resolved.data_dir,
                temp_audio_ttl_s=resolved.temp_audio_ttl_s,
            )
            try:
                await asyncio.to_thread(
                    sweep_audio,
                    session_factory,
                    resolved.data_dir,
                    resolved.temp_audio_ttl_s,
                    clock.now(),
                    user_id=user_id,
                    blobs=app.state.blobs,
                )
            except Exception:
                _LOG.exception("temp audio sweep failed at startup")

        def _voice_loop_factory(
            session_id: int,
            emit: Callable[[VoiceEvent], Awaitable[None]],
            emit_audio: Callable[[AudioEvent, bytes], Awaitable[None]],
            *,
            on_talk_finished: Callable[..., Awaitable[None]] | None = None,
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
            with session_factory() as db:
                row = db.get(SessionRow, session_id)
                is_timed = row is not None and row.mode == "timed_talk"
            if is_timed:
                return VoiceLoop(
                    session_id,
                    session_factory=session_factory,
                    model_manager=model_manager,
                    audio_store=app.state.audio_store,
                    settings=resolved,
                    emit=emit,
                    reply=None,
                    on_start=None,
                    on_close=engine.close,
                    speak_close=engine.speak_close,
                    on_talk_finished=on_talk_finished,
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
                blob_endpoint=resolved.blob_endpoint,
                google_client_id=resolved.google_client_id,
            )
            install_offline_guard(extra_hosts=extra_hosts)
        try:
            yield
        finally:
            if resolved.embed_worker:
                await job_runner.stop()
            await model_manager.shutdown()
            engine.dispose()
            if resolved.offline_guard:
                uninstall_offline_guard()

    app = FastAPI(lifespan=lifespan)
    app.state.settings = resolved
    clock_for_auth = SystemClock()
    jwks_get = fetch_google_jwks_certs if resolved.google_client_id else None
    if resolved.profile == "hosted":
        app.state.token_service = TokenService(resolved.auth_secret or "", clock_for_auth)
        app.state.google_id_token_verifier = GoogleIdTokenVerifier(
            client_id=resolved.google_client_id or "",
            hmac_key=(resolved.auth_secret or "").encode("utf-8"),
            clock=clock_for_auth,
            jwks_get=jwks_get,
        )
        app.state.rate_limiter = RateLimiter()
    else:
        app.state.api_token = secrets.token_urlsafe(32)
        local_secret = resolved.auth_secret or load_or_create_local_auth_secret(resolved.data_dir)
        app.state.token_service = TokenService(local_secret, clock_for_auth)
        app.state.google_id_token_verifier = GoogleIdTokenVerifier(
            client_id=resolved.google_client_id or "",
            hmac_key=local_secret.encode("utf-8"),
            clock=clock_for_auth,
            jwks_get=jwks_get,
        )
        app.state.rate_limiter = RateLimiter()
    app.add_middleware(ApiSecurityMiddleware)
    app.include_router(api_router, prefix="/api")
    app.include_router(api_router, prefix="/api/v1")
    app.include_router(auth_router, prefix="/api/auth")
    app.include_router(auth_router, prefix="/api/v1/auth")
    app.include_router(ws_router)
    app.include_router(static_ui_router)

    @app.exception_handler(CoachError)
    async def coach_error_handler(_request: object, exc: CoachError) -> JSONResponse:
        content: dict[str, object] = {
            "error": {
                "code": exc.code,
                "message": exc.message,
                "retryable": exc.retryable,
            }
        }
        if exc.api_extras:
            content.update(exc.api_extras)
        return JSONResponse(status_code=exc.http_status, content=content)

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
