from __future__ import annotations

import asyncio
import logging
import secrets
from contextlib import asynccontextmanager
from pathlib import Path
from typing import TYPE_CHECKING

import uvicorn
import yaml
from fastapi import FastAPI
from fastapi.responses import JSONResponse

from backend.app.analysis.grammar import (
    load_gec_prompts,
    load_grammar_map,
    load_grammar_runtime,
)
from backend.app.analysis.review import load_review_categories, load_review_prompts
from backend.app.api.rest import router as api_router
from backend.app.api.security import ApiSecurityMiddleware
from backend.app.api.static_ui import router as static_ui_router
from backend.app.api.ws import router as ws_router
from backend.app.conversation.engine import ConversationEngine
from backend.app.core.clock import Clock, SystemClock
from backend.app.core.config import Settings, load_settings
from backend.app.core.errors import CoachError
from backend.app.core.logging import setup_logging
from backend.app.core.offline import install_offline_guard, uninstall_offline_guard
from backend.app.jobs.analyze import AnalyzeDeps, build_analyze_handler
from backend.app.jobs.runner import JobRunner
from backend.app.learner.concepts import default_concepts_path, load_concepts, sync_concepts
from backend.app.learner.service import LearnerService
from backend.app.models_mgr import ModelManager
from backend.app.storage.audio_store import AudioStore
from backend.app.storage.db import open_database
from backend.app.storage.retention import sweep_audio
from backend.app.voice.events import AudioEvent, VoiceEvent
from backend.app.voice.loop import VoiceLoop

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
            await asyncio.to_thread(
                sweep_audio,
                session_factory,
                data_dir,
                settings.audio_retention_days,
                clock.now(),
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
        app.state.clock = SystemClock()
        engine, session_factory = open_database(resolved)
        app.state.db = session_factory
        clock = app.state.clock
        concept_entries = load_concepts(default_concepts_path())
        with session_factory() as db:
            sync_concepts(db, concept_entries)
        app.state.learner = LearnerService(session_factory, clock)
        model_manager = ModelManager()
        app.state.model_manager = model_manager
        job_runner = JobRunner(session_factory, clock=clock)
        concept_ids = frozenset(e.id for e in concept_entries)
        repo = Path(__file__).resolve().parents[2]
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
        app.state.live_ws_session_id = None
        try:
            await asyncio.to_thread(
                sweep_audio,
                session_factory,
                resolved.data_dir,
                resolved.audio_retention_days,
                clock.now(),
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
            install_offline_guard()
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
    app.state.api_token = secrets.token_urlsafe(32)
    app.add_middleware(ApiSecurityMiddleware)
    app.include_router(api_router)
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
        "backend.app.main:create_app",
        factory=True,
        host=settings.host,
        port=settings.port,
        log_level=settings.log_level.lower(),
    )


if __name__ == "__main__":
    run()
