from __future__ import annotations

from datetime import UTC, datetime

import pytest

from backend.app.core.clock import FixedClock, SystemClock


def test_system_clock_returns_utc_aware() -> None:
    instant = SystemClock().now()
    assert instant.tzinfo is not None
    assert instant.tzinfo == UTC


def test_fixed_clock_returns_configured_instant() -> None:
    fixed = datetime(2024, 6, 1, 12, 0, 0, tzinfo=UTC)
    assert FixedClock(fixed).now() == fixed


def test_fixed_clock_requires_tz_aware() -> None:
    with pytest.raises(ValueError, match="timezone-aware"):
        FixedClock(datetime(2024, 6, 1, 12, 0, 0))
