from __future__ import annotations

from sqlalchemy import select
from sqlalchemy.orm import Session, sessionmaker

from backend.auth.tokens import TokenService, refresh_token_hash
from backend.core.clock import Clock
from backend.storage.models import RefreshToken


def store_refresh(
    session_factory: sessionmaker[Session],
    tokens: TokenService,
    *,
    user_id: int,
    raw_refresh: str,
) -> int:
    with session_factory() as db:
        row = RefreshToken(
            user_id=user_id,
            token_hash=refresh_token_hash(raw_refresh),
            expires_at=tokens.refresh_expires_at(),
        )
        db.add(row)
        db.commit()
        db.refresh(row)
        return int(row.id)


def load_valid_refresh(
    session_factory: sessionmaker[Session],
    raw_refresh: str,
    clock: Clock,
) -> tuple[int, int] | None:
    digest = refresh_token_hash(raw_refresh)
    now = clock.now().isoformat().replace("+00:00", "Z")
    with session_factory() as db:
        row = db.scalars(select(RefreshToken).where(RefreshToken.token_hash == digest)).first()
        if row is None:
            return None
        if row.revoked_at is not None:
            return None
        if row.expires_at <= now:
            return None
        return int(row.id), int(row.user_id)


def rotate_refresh(
    session_factory: sessionmaker[Session],
    tokens: TokenService,
    *,
    old_row_id: int,
    new_raw: str,
    clock: Clock,
) -> bool:
    now = clock.now().isoformat().replace("+00:00", "Z")
    old_id = old_row_id
    with session_factory() as db:
        old = db.get(RefreshToken, old_id)
        if old is None or old.revoked_at is not None:
            return False
        new_row = RefreshToken(
            user_id=int(old.user_id),
            token_hash=refresh_token_hash(new_raw),
            expires_at=tokens.refresh_expires_at(),
        )
        db.add(new_row)
        db.flush()
        old.revoked_at = now
        old.replaced_by = int(new_row.id)
        db.commit()
        return True


def revoke_refresh(
    session_factory: sessionmaker[Session],
    raw_refresh: str,
    clock: Clock,
) -> None:
    digest = refresh_token_hash(raw_refresh)
    now = clock.now().isoformat().replace("+00:00", "Z")
    with session_factory() as db:
        row = db.scalars(select(RefreshToken).where(RefreshToken.token_hash == digest)).first()
        if row is None or row.revoked_at is not None:
            return
        row.revoked_at = now
        db.commit()


def revoke_all_for_user(
    session_factory: sessionmaker[Session],
    user_id: int,
    clock: Clock,
) -> None:
    now = clock.now().isoformat().replace("+00:00", "Z")
    with session_factory() as db:
        rows = db.scalars(
            select(RefreshToken).where(
                RefreshToken.user_id == user_id,
                RefreshToken.revoked_at.is_(None),
            )
        ).all()
        for row in rows:
            row.revoked_at = now
        db.commit()