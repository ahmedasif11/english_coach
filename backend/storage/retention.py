from __future__ import annotations

import logging
from datetime import UTC, datetime, timedelta
from pathlib import Path

from sqlalchemy import inspect, select, text, update
from sqlalchemy.engine import Engine
from sqlalchemy.orm import Session, sessionmaker

from backend.storage.export import _resolve_learner_audio
from backend.storage.models import Session as SessionRow
from backend.storage.models import Turn

_LOG = logging.getLogger(__name__)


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


def _parse_iso(ts: str | None) -> datetime | None:
    if not ts:
        return None
    text = ts.replace("Z", "+00:00")
    try:
        dt = datetime.fromisoformat(text)
    except ValueError:
        return None
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=UTC)
    return dt.astimezone(UTC)


def sweep_audio(
    session_factory: sessionmaker[Session],
    data_dir: Path,
    days: int | None,
    now: datetime,
    *,
    user_id: int | None = None,
) -> int:
    """Delete learner audio for analyzed sessions past retention. Returns files removed."""
    if days is None:
        return 0

    instant = now.astimezone(UTC)
    cutoff = instant if days == 0 else instant - timedelta(days=days)
    removed = 0

    with session_factory() as db:
        stmt = select(SessionRow).where(SessionRow.status == "analyzed")
        if user_id is not None:
            stmt = stmt.where(SessionRow.user_id == user_id)
        rows = db.scalars(stmt.order_by(SessionRow.id)).all()
        for sess in rows:
            ended = _parse_iso(sess.ended_at)
            if ended is None:
                continue
            if days != 0 and ended > cutoff:
                continue
            sid = int(sess.id)
            turns = db.scalars(
                select(Turn).where(
                    Turn.session_id == sid,
                    Turn.speaker == "learner",
                    Turn.audio_path.is_not(None),
                )
            ).all()
            session_dir = (data_dir / "audio" / str(sid)).resolve()
            audio_root = (data_dir / "audio").resolve()
            for turn in turns:
                path_str = turn.audio_path or ""
                resolved = _resolve_learner_audio(data_dir, path_str)
                if resolved is not None:
                    try:
                        resolved.unlink()
                        removed += 1
                    except OSError:
                        pass
            db.execute(
                update(Turn)
                .where(
                    Turn.session_id == sid,
                    Turn.speaker == "learner",
                    Turn.audio_path.is_not(None),
                )
                .values(audio_path=None)
            )
            if session_dir.is_dir() and session_dir.is_relative_to(audio_root):
                try:
                    if not any(session_dir.iterdir()):
                        session_dir.rmdir()
                except OSError:
                    pass
        db.commit()

    _LOG.info("audio retention sweep removed_files=%s days=%s", removed, days)
    return removed
