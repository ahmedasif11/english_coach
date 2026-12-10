from __future__ import annotations

import asyncio
import logging
from pathlib import Path
from typing import TYPE_CHECKING

from backend.jobs.analyze import AnalyzeDeps, build_analyze_handler
from backend.jobs.runner import JobRunner
from backend.storage.blobs import BlobStore
from backend.storage.retention import sweep_audio
from backend.storage.temp_audio import make_session_audio_cleanup

if TYPE_CHECKING:
    from sqlalchemy.orm import Session, sessionmaker

    from backend.core.clock import Clock
    from backend.core.config import Settings

_LOG = logging.getLogger(__name__)


def register_analyze_handler(
    job_runner: JobRunner,
    *,
    analyze_deps: AnalyzeDeps,
    session_factory: sessionmaker[Session],
    data_dir: Path,
    settings: Settings,
    clock: Clock,
    blobs: BlobStore | None = None,
) -> None:
    handler = build_analyze_handler(analyze_deps)
    cleanup = make_session_audio_cleanup(session_factory, data_dir, blobs=blobs)
    job_runner.set_session_audio_cleanup(cleanup)

    async def _analyze_with_sweep(ctx: object) -> None:
        await handler(ctx)  # type: ignore[arg-type]
        try:
            await asyncio.to_thread(
                sweep_audio,
                session_factory,
                data_dir,
                settings.temp_audio_ttl_s,
                clock.now(),
                user_id=None,
                blobs=blobs,
            )
        except Exception:
            _LOG.exception("temp audio sweep failed after analyze_session")

    job_runner.register("analyze_session", _analyze_with_sweep)