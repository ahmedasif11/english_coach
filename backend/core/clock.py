from __future__ import annotations

from datetime import UTC, datetime
from typing import Protocol


class Clock(Protocol):
    def now(self) -> datetime: ...


class SystemClock:
    def now(self) -> datetime:
        return datetime.now(UTC)


class FixedClock:
    def __init__(self, fixed: datetime) -> None:
        if fixed.tzinfo is None:
            msg = "fixed instant must be timezone-aware (UTC)"
            raise ValueError(msg)
        self._fixed = fixed

    def now(self) -> datetime:
        return self._fixed
