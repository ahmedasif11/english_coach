"""Active session guard, SESSION_ACTIVE extras, and abandon (T-115)."""

from __future__ import annotations

from typing import Any, Literal

from sqlalchemy import select, update
from sqlalchemy.orm import Session, sessionmaker

from backend.core.clock import Clock
from backend.core.errors import Conflict, NotFound, SessionActive
from backend.practice.engine import PracticeEngine
from backend.storage.models import PracticeRun
from backend.storage.models import Session as SessionRow

ReplaceActive = Literal["abandon"] | None


def _active_session_extras(db: Session, active: SessionRow, user_id: int) -> dict[str, Any]:
    extras: dict[str, Any] = {
        "session_id": int(active.id),
        "mode": str(active.mode or ""),
    }
    if active.concept_id:
        extras["concept_id"] = str(active.concept_id)
    if active.scenario_id:
        extras["scenario_id"] = str(active.scenario_id)
    run_row = db.scalars(
        select(PracticeRun)
        .where(
            PracticeRun.user_id == user_id,
            PracticeRun.session_id == active.id,
            PracticeRun.stage != "abandoned",
        )
        .order_by(PracticeRun.id.desc())
        .limit(1),
    ).first()
    if run_row is not None:
        extras["run_id"] = int(run_row.id)
    return extras


def find_active_session_row(db: Session, user_id: int) -> SessionRow | None:
    return db.scalars(
        select(SessionRow).where(
            SessionRow.user_id == user_id,
            SessionRow.status == "active",
        )
    ).first()


def ensure_no_active_session(
    session_factory: sessionmaker[Session],
    user_id: int,
) -> None:
    with session_factory() as db:
        active = find_active_session_row(db, user_id)
        if active is not None:
            raise SessionActive(
                "user already has an active session",
                api_extras=_active_session_extras(db, active, user_id),
            )


def abandon_session_sync(
    session_factory: sessionmaker[Session],
    clock: Clock,
    practice: PracticeEngine | None,
    user_id: int,
    session_id: int,
) -> None:
    run_id: int | None = None
    with session_factory() as db:
        row = db.get(SessionRow, session_id)
        if row is None or int(row.user_id) != user_id:
            raise NotFound(f"session not found: {session_id}")
        if str(row.status or "") != "active":
            raise Conflict("session is not active")
        run_row = db.scalars(
            select(PracticeRun)
            .where(
                PracticeRun.user_id == user_id,
                PracticeRun.session_id == session_id,
                PracticeRun.stage != "abandoned",
            )
            .order_by(PracticeRun.id.desc())
            .limit(1),
        ).first()
        if run_row is not None:
            run_id = int(run_row.id)

    if run_id is not None and practice is not None:
        practice.end_run(user_id, run_id)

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


def abandon_user_active_session_sync(
    session_factory: sessionmaker[Session],
    clock: Clock,
    practice: PracticeEngine | None,
    user_id: int,
) -> None:
    with session_factory() as db:
        active = find_active_session_row(db, user_id)
        if active is None:
            return
        session_id = int(active.id)
    abandon_session_sync(session_factory, clock, practice, user_id, session_id)


def prepare_for_new_live_session(
    session_factory: sessionmaker[Session],
    clock: Clock,
    practice: PracticeEngine | None,
    user_id: int,
    replace_active: ReplaceActive,
) -> None:
    if replace_active == "abandon":
        abandon_user_active_session_sync(session_factory, clock, practice, user_id)
        return
    ensure_no_active_session(session_factory, user_id)