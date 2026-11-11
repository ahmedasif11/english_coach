from __future__ import annotations

from contextlib import asynccontextmanager
from importlib.metadata import PackageNotFoundError, version
from typing import TYPE_CHECKING

import uvicorn
from fastapi import FastAPI
from fastapi.responses import JSONResponse

from backend.app.core.config import Settings, load_settings
from backend.app.core.errors import CoachError
from backend.app.core.logging import setup_logging
from backend.app.core.offline import install_offline_guard, uninstall_offline_guard
from backend.app.models_mgr import ModelManager

if TYPE_CHECKING:
    from collections.abc import AsyncIterator


def _app_version() -> str:
    try:
        return version("english-coach")
    except PackageNotFoundError:
        return "0.0.0"


def create_app(settings: Settings | None = None) -> FastAPI:
    resolved = settings or load_settings()
    setup_logging(resolved.log_level)

    @asynccontextmanager
    async def lifespan(app: FastAPI) -> AsyncIterator[None]:
        app.state.settings = resolved
        app.state.db = None
        app.state.job_runner = None
        model_manager = ModelManager()
        app.state.model_manager = model_manager
        if resolved.offline_guard:
            install_offline_guard()
        try:
            yield
        finally:
            await model_manager.shutdown()
            if resolved.offline_guard:
                uninstall_offline_guard()

    app = FastAPI(lifespan=lifespan)
    app.state.settings = resolved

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

    @app.get("/api/health")
    async def health() -> dict[str, object]:
        return {
            "status": "ok",
            "offline": True,
            "version": _app_version(),
        }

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
