from __future__ import annotations

from sqlalchemy import select
from sqlalchemy.orm import Session

from backend.core.clock import Clock
from backend.storage.models import Profile, User


def _iso_now(clock: Clock) -> str:
    return clock.now().isoformat().replace("+00:00", "Z")


def ensure_local_user(db: Session, clock: Clock) -> int:
    """Return the local-offline user id; insert one row if migration 003 did not."""
    row = db.scalars(
        select(User).where(User.deleted_at.is_(None)).order_by(User.id.asc()).limit(1)
    ).first()
    if row is None:
        now = _iso_now(clock)
        row = User(created_at=now)
        db.add(row)
        db.flush()
    return int(row.id)


def ensure_local_user_profile(db: Session, clock: Clock, user_id: int) -> Profile:
    profile = db.scalars(select(Profile).where(Profile.user_id == user_id)).first()
    if profile is not None:
        return profile
    now = _iso_now(clock)
    profile = Profile(user_id=user_id, created_at=now)
    db.add(profile)
    db.flush()
    return profile


def ensure_local_user_and_profile(db: Session, clock: Clock) -> tuple[int, Profile]:
    user_id = ensure_local_user(db, clock)
    profile = ensure_local_user_profile(db, clock, user_id)
    return user_id, profile


def clear_local_profile(db: Session, user_id: int, clock: Clock) -> None:
    """Reset the profile row for ``user_id`` without deleting the user."""
    now = _iso_now(clock)
    profile = db.scalars(select(Profile).where(Profile.user_id == user_id)).first()
    if profile is None:
        db.add(Profile(user_id=user_id, created_at=now))
        return
    profile.display_name = None
    profile.l1 = None
    profile.target_accent = None
    profile.goals_json = None
    profile.interests_json = None
    profile.self_level = None
    profile.level_estimate = None
    profile.available_min_per_day = None
    profile.settings_json = None
    profile.updated_at = now