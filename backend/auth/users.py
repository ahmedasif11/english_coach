from __future__ import annotations

from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session, sessionmaker

from backend.auth.google import GoogleClaims
from backend.auth.passwords import auth_subject_for_email, hash_password, verify_password
from backend.core.clock import Clock
from backend.core.errors import Conflict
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


def _email_taken(db: Session, normalized_email: str) -> bool:
    subject = auth_subject_for_email(normalized_email)
    row = db.scalars(
        select(User.id).where(
            or_(
                User.auth_subject == subject,
                func.lower(func.coalesce(User.display_email, "")) == normalized_email,
            )
        )
    ).first()
    return row is not None


def register_password_user(
    session_factory: sessionmaker[Session],
    clock: Clock,
    *,
    email: str,
    password: str,
) -> int:
    now = clock.now().isoformat().replace("+00:00", "Z")
    subject = auth_subject_for_email(email)
    with session_factory() as db:
        if _email_taken(db, email):
            raise Conflict("email already registered")
        user = User(
            created_at=now,
            auth_subject=subject,
            display_email=email,
            password_hash=hash_password(password),
        )
        db.add(user)
        db.flush()
        ensure_local_user_profile(db, clock, int(user.id))
        db.commit()
        return int(user.id)


def authenticate_password_user(
    session_factory: sessionmaker[Session],
    *,
    email: str,
    password: str,
) -> int | None:
    subject = auth_subject_for_email(email)
    with session_factory() as db:
        row = db.scalars(select(User).where(User.auth_subject == subject)).first()
        if row is None or row.password_hash is None:
            return None
        if row.deleted_at is not None:
            return None
        if not verify_password(password, row.password_hash):
            return None
        return int(row.id)