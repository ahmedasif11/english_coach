from __future__ import annotations

import logging
from datetime import UTC, datetime
from threading import Lock

from sqlalchemy import func, select
from sqlalchemy.orm import Session, sessionmaker

from backend.core.clock import Clock
from backend.core.config import Settings
from backend.core.errors import Conflict
from backend.core.offline import endpoint_is_non_loopback
from backend.providers.base import Usage
from backend.providers.llm_select import effective_llm_provider_name
from backend.providers.models_config import load_models_yaml
from backend.storage.models import Session as SessionRow
from backend.storage.models import Usage as UsageRow

_LOG = logging.getLogger(__name__)
_ALERT_LOG_LOCK = Lock()
_ALERT_LOGGED: set[tuple[int, str]] = set()


class SessionCapExceeded(Conflict):
    code = "SESSION_CAP_EXCEEDED"

    def __init__(self) -> None:
        super().__init__("session time limit reached")


def _parse_ts(ts: str | None) -> datetime | None:
    if not ts:
        return None
    text = ts.strip()
    if not text:
        return None
    if text.endswith("Z"):
        text = f"{text[:-1]}+00:00"
    try:
        parsed = datetime.fromisoformat(text)
    except ValueError:
        return None
    if parsed.tzinfo is None:
        return parsed.replace(tzinfo=UTC)
    return parsed.astimezone(UTC)


def session_elapsed_seconds(started_at: str | None, now: datetime) -> float | None:
    started = _parse_ts(started_at)
    if started is None:
        return None
    now_utc = now.astimezone(UTC) if now.tzinfo else now.replace(tzinfo=UTC)
    return (now_utc - started).total_seconds()


def session_over_cap_sync(
    session_factory: sessionmaker[Session],
    session_id: int,
    now: datetime,
    cap_s: int,
) -> bool:
    if cap_s <= 0:
        return False
    with session_factory() as db:
        row = db.get(SessionRow, session_id)
        if row is None:
            return False
        elapsed = session_elapsed_seconds(row.started_at, now)
        if elapsed is None:
            return False
        return elapsed > float(cap_s)


def assert_session_not_capped_sync(
    session_factory: sessionmaker[Session],
    session_id: int,
    *,
    settings: Settings,
    now: datetime,
) -> None:
    if settings.profile != "hosted":
        return
    if settings.session_cap_s <= 0:
        return
    if session_over_cap_sync(
        session_factory, session_id, now, settings.session_cap_s
    ):
        raise SessionCapExceeded()


def _utc_day_bounds(now: datetime) -> tuple[str, str]:
    now_utc = now.astimezone(UTC) if now.tzinfo else now.replace(tzinfo=UTC)
    start = now_utc.replace(hour=0, minute=0, second=0, microsecond=0)
    end = start.replace(hour=23, minute=59, second=59, microsecond=999_999)
    return (
        start.isoformat().replace("+00:00", "Z"),
        end.isoformat().replace("+00:00", "Z"),
    )


def tokens_today_for_user_sync(
    session_factory: sessionmaker[Session],
    user_id: int,
    now: datetime,
) -> int:
    day_start, day_end = _utc_day_bounds(now)
    with session_factory() as db:
        total = db.scalar(
            select(func.coalesce(func.sum(UsageRow.units), 0)).where(
                UsageRow.user_id == user_id,
                UsageRow.unit_kind == "tokens",
                UsageRow.ts >= day_start,
                UsageRow.ts <= day_end,
            )
        )
        return int(total or 0)


def maybe_record_conversation_llm_usage(
    *,
    session_factory: sessionmaker[Session],
    settings: Settings,
    session_id: int,
    usage: Usage,
    clock: Clock,
) -> None:
    if settings.profile != "hosted":
        return
    role_cfg = load_models_yaml().provider_role("conversation_llm")
    if not endpoint_is_non_loopback(role_cfg.endpoint):
        return
    provider = effective_llm_provider_name(role_cfg).strip().lower()
    if provider == "fake":
        return
    units = int(usage.input_tokens) + int(usage.output_tokens)
    ts = clock.now().isoformat().replace("+00:00", "Z")
    with session_factory() as db:
        row = db.get(SessionRow, session_id)
        if row is None:
            return
        db.add(
            UsageRow(
                user_id=int(row.user_id),
                ts=ts,
                role="conversation_llm",
                provider=provider,
                units=units,
                unit_kind="tokens",
            )
        )
        db.commit()


def maybe_log_usage_alert(user_id: int, tokens_today: int, threshold: int) -> bool:
    if threshold <= 0 or tokens_today <= threshold:
        return False
    now_utc = datetime.now(UTC)
    day_key = now_utc.date().isoformat()
    key = (user_id, day_key)
    with _ALERT_LOG_LOCK:
        if key in _ALERT_LOGGED:
            return True
        _ALERT_LOGGED.add(key)
    _LOG.warning(
        "usage alert user_id=%s tokens_today=%s threshold=%s",
        user_id,
        tokens_today,
        threshold,
    )
    return True