from __future__ import annotations

from typing import TYPE_CHECKING

from sqlalchemy import text
from sqlalchemy.engine import Connection

from backend.storage.models import LiveSlot

if TYPE_CHECKING:
    from sqlalchemy.engine import Engine
    from sqlalchemy.orm import Session, sessionmaker

_LIVE_LOCK_CLASS = 8401


def acquire_live_slot_sync(
    engine: Engine,
    *,
    user_id: int,
    session_id: int,
    acquired_at: str,
) -> Connection | None:
    """Try to hold the per-user live advisory lock; return a dedicated connection or None."""
    conn = engine.connect()
    try:
        locked = conn.execute(
            text("SELECT pg_try_advisory_lock(:class_id, :user_id)"),
            {"class_id": _LIVE_LOCK_CLASS, "user_id": user_id},
        ).scalar()
        if not locked:
            conn.close()
            return None
        conn.execute(
            text(
                "INSERT INTO live_slot (user_id, session_id, acquired_at) "
                "VALUES (:user_id, :session_id, :acquired_at) "
                "ON CONFLICT (user_id) DO UPDATE SET "
                "session_id = EXCLUDED.session_id, "
                "acquired_at = EXCLUDED.acquired_at"
            ),
            {"user_id": user_id, "session_id": session_id, "acquired_at": acquired_at},
        )
        conn.commit()
        return conn
    except Exception:
        conn.close()
        raise


def release_live_slot_sync(conn: Connection, *, user_id: int) -> None:
    try:
        conn.execute(
            text("DELETE FROM live_slot WHERE user_id = :user_id"),
            {"user_id": user_id},
        )
        conn.execute(
            text("SELECT pg_advisory_unlock(:class_id, :user_id)"),
            {"class_id": _LIVE_LOCK_CLASS, "user_id": user_id},
        )
        conn.commit()
    finally:
        conn.close()


def _lock_held_by_other_sync(conn: Connection, *, user_id: int) -> bool:
    locked = conn.execute(
        text("SELECT pg_try_advisory_lock(:class_id, :user_id)"),
        {"class_id": _LIVE_LOCK_CLASS, "user_id": user_id},
    ).scalar()
    if locked:
        conn.execute(
            text("SELECT pg_advisory_unlock(:class_id, :user_id)"),
            {"class_id": _LIVE_LOCK_CLASS, "user_id": user_id},
        )
        conn.commit()
        return False
    return True


def user_is_live_sync(engine: Engine, user_id: int) -> bool:
    """True when another session holds the user's live advisory lock."""
    with engine.connect() as conn:
        return _lock_held_by_other_sync(conn, user_id=user_id)


def session_is_live_sync(
    session_factory: sessionmaker[Session],
    engine: Engine,
    *,
    user_id: int,
    session_id: int,
) -> bool:
    if not user_is_live_sync(engine, user_id):
        return False
    with session_factory() as db:
        row = db.get(LiveSlot, user_id)
        return row is not None and int(row.session_id) == session_id