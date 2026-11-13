from __future__ import annotations

from pathlib import Path

import pytest

_REAL_DATA_DIR = Path("~/.local/share/english_coach").expanduser()
_REAL_DB = _REAL_DATA_DIR / "app.sqlite"


def _real_data_snapshot() -> tuple[bool, int | None, list[str] | None]:
    db_exists = _REAL_DB.exists()
    db_mtime_ns = _REAL_DB.stat().st_mtime_ns if db_exists else None
    if _REAL_DATA_DIR.is_dir():
        listing = sorted(entry.name for entry in _REAL_DATA_DIR.iterdir())
    else:
        listing = None
    return db_exists, db_mtime_ns, listing


@pytest.fixture(scope="session", autouse=True)
def _guard_owner_real_data_dir() -> None:
    """Fail the suite if tests mutate the owner's real data directory (read-only guard)."""
    before = _real_data_snapshot()
    yield
    after = _real_data_snapshot()
    if before != after:
        db_exists_b, mtime_b, listing_b = before
        db_exists_a, mtime_a, listing_a = after
        msg = (
            "PRIVACY LEAK: tests modified the real English Coach data directory "
            f"{_REAL_DATA_DIR} (never open or write there in tests).\n"
            f"  app.sqlite existed before={db_exists_b}, after={db_exists_a}\n"
            f"  app.sqlite st_mtime_ns before={mtime_b}, after={mtime_a}\n"
            f"  directory listing before={listing_b!r}, after={listing_a!r}"
        )
        pytest.fail(msg)


@pytest.fixture(autouse=True)
def _isolated_data_dir(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    data = tmp_path / "english_coach_data"
    data.mkdir()
    monkeypatch.setenv("ENGLISH_COACH_DATA_DIR", str(data))
