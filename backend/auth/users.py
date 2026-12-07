from __future__ import annotations

from sqlalchemy import select
from sqlalchemy.orm import Session, sessionmaker

from backend.auth.google import GoogleClaims
from backend.core.clock import Clock
from backend.storage.local_user import ensure_local_user_profile
from backend.storage.models import User


def find_or_create_google_user(
    session_factory: sessionmaker[Session],
    clock: Clock,
    claims: GoogleClaims,
) -> int:
    now = clock.now().isoformat().replace("+00:00", "Z")
    with session_factory() as db:
        row = db.scalars(select(User).where(User.auth_subject == claims.sub)).first()
        if row is not None:
            if claims.email and row.display_email != claims.email:
                row.display_email = claims.email
            return int(row.id)
        user = User(
            created_at=now,
            auth_subject=claims.sub,
            display_email=claims.email,
        )
        db.add(user)
        db.flush()
        ensure_local_user_profile(db, clock, int(user.id))
        db.commit()
        return int(user.id)