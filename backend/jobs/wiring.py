from __future__ import annotations

import asyncio
import logging
from pathlib import Path
from typing import TYPE_CHECKING

from backend.jobs.analyze import AnalyzeDeps, build_analyze_handler
from backend.jobs.runner import JobRunner
from backend.storage.models import Session as SessionRow
from backend.storage.retention import sweep_audio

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