from __future__ import annotations

from datetime import datetime
from pathlib import Path

from sqlalchemy import inspect, text
from sqlalchemy.engine import Engine
from sqlalchemy.orm import Session, sessionmaker

from backend.storage.blobs import BlobStore
from backend.storage.temp_audio import sweep_temp_audio


def turn_fts_exists(engine: Engine) -> bool:
    if engine.dialect.name != "sqlite":
        return False
    return inspect(engine).has_table("turn_fts")


def delete_turn_fts_rows(db: Session, *, turn_id: int, text_display: str | None) -> None:
    db.execute(
        text(
            "INSERT INTO turn_fts(turn_fts, rowid, text_display) "
            "VALUES ('delete', :rowid, :text_display)"
        ),
        {"rowid": turn_id, "text_display": text_display or ""},
    )


def delete_all_turn_fts(db: Session) -> None:
    db.execute(text("INSERT INTO turn_fts(turn_fts) VALUES ('delete-all')"))


def sweep_audio(
    session_factory: sessionmaker[Session],
    data_dir: Path,
    ttl_s: int,
    now: datetime,
    *,
    user_id: int | None = None,
    blobs: BlobStore | None = None,
) -> int:
    """Delete expired learner temp audio (ADR-024). Returns files removed."""
    return sweep_temp_audio(
        session_factory,
        data_dir,
        ttl_s,
        now,
        user_id=user_id,
        blobs=blobs,
    )