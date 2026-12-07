from __future__ import annotations

import uuid
from pathlib import Path
from urllib.parse import quote

import pytest
from sqlalchemy import create_engine, text

DEFAULT_PG_URL = "postgresql+psycopg://coach:coach@127.0.0.1:5433/english_coach"
_ADMIN_APPLICATION_NAME = "coach_test_admin"

_REAL_DATA_DIR = Path("~/.local/share/english_coach").expanduser()
_REAL_DB = _REAL_DATA_DIR / "app.sqlite"


def coach_test_application_name(schema: str) -> str:
    return f"coach_test_{schema}"


def schema_database_url(schema: str) -> str:
    app = quote(coach_test_application_name(schema), safe="")
    return f"{DEFAULT_PG_URL}?application_name={app}&options=-csearch_path%3D{schema}"


def _admin_engine():
    return create_engine(
        DEFAULT_PG_URL,
        pool_pre_ping=True,
        connect_args={"application_name": _ADMIN_APPLICATION_NAME},
    )


def _real_data_snapshot() -> tuple[bool, int | None, list[str] | None]:
    db_exists = _REAL_DB.exists()
    db_mtime_ns = _REAL_DB.stat().st_mtime_ns if db_exists else None
    if _REAL_DATA_DIR.is_dir():
        listing = sorted(entry.name for entry in _REAL_DATA_DIR.iterdir())
    else:
        listing = None
    return db_exists, db_mtime_ns, listing


def _public_schema_snapshot() -> tuple[tuple[str, ...], dict[str, int]]:
    engine = _admin_engine()
    try:
        with engine.connect() as conn:
            tables = tuple(
                conn.execute(
                    text(
                        "SELECT table_name FROM information_schema.tables "
                        "WHERE table_schema = 'public' AND table_type = 'BASE TABLE' "
                        "ORDER BY table_name"
                    )
                ).scalars()
            )
            counts: dict[str, int] = {}
            for name in tables:
                counts[name] = int(
                    conn.execute(text(f'SELECT COUNT(*) FROM public."{name}"')).scalar_one()
                )
            return tables, counts
    finally:
        engine.dispose()


@pytest.fixture(scope="session")
def postgres_reachable() -> None:
    engine = _admin_engine()
    try:
        with engine.connect() as conn:
            conn.execute(text("SELECT 1"))
    except Exception as exc:
        pytest.fail(
            "PostgreSQL is not reachable at 127.0.0.1:5433 (english_coach). "
            "Start the Docker container — see README section 'Database (PostgreSQL)'. "
            f"Error: {exc}"
        )
    finally:
        engine.dispose()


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
            "  (app.sqlite is legacy and is not used by new runs; listing guard still applies.)\n"
            f"  app.sqlite existed before={db_exists_b}, after={db_exists_a}\n"
            f"  app.sqlite st_mtime_ns before={mtime_b}, after={mtime_a}\n"
            f"  directory listing before={listing_b!r}, after={listing_a!r}"
        )
        pytest.fail(msg)


@pytest.fixture(scope="session", autouse=True)
def _guard_public_postgres_schema(postgres_reachable: None) -> None:
    before = _public_schema_snapshot()
    yield
    after = _public_schema_snapshot()
    if before != after:
        tables_b, counts_b = before
        tables_a, counts_a = after
        pytest.fail(
            "PRIVACY/ISOLATION: tests modified the public schema of english_coach "
            "on 127.0.0.1:5433.\n"
            f"  tables before={tables_b!r}, after={tables_a!r}\n"
            f"  row counts before={counts_b!r}, after={counts_a!r}"
        )


def drop_test_schema(schema: str) -> None:
    """Drop an isolated test schema; terminate only this test's application_name backends."""
    app_name = coach_test_application_name(schema)
    admin = _admin_engine()
    try:
        with admin.connect() as conn:
            conn.execute(
                text(
                    "SELECT pg_terminate_backend(pid) FROM pg_stat_activity "
                    "WHERE datname = current_database() "
                    "AND pid <> pg_backend_pid() "
                    "AND application_name = :app"
                ),
                {"app": app_name},
            )
            conn.execute(text(f'DROP SCHEMA IF EXISTS "{schema}" CASCADE'))
            conn.commit()
    finally:
        admin.dispose()


@pytest.fixture(autouse=True)
def _isolated_postgres_schema(monkeypatch: pytest.MonkeyPatch, postgres_reachable: None) -> str:
    schema = f"t_{uuid.uuid4().hex}"
    admin = _admin_engine()
    try:
        with admin.connect() as conn:
            conn.execute(text(f'CREATE SCHEMA "{schema}"'))
            conn.commit()
    finally:
        admin.dispose()
    monkeypatch.setenv("ENGLISH_COACH_DATABASE_URL", schema_database_url(schema))
    yield schema
    drop_test_schema(schema)


@pytest.fixture(autouse=True)
def _isolated_data_dir(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    data = tmp_path / "english_coach_data"
    data.mkdir()
    monkeypatch.setenv("ENGLISH_COACH_DATA_DIR", str(data))


@pytest.fixture(autouse=True)
def _default_user_id_on_inserts() -> None:
    """Fill user_id on personal rows when tests omit it (explicit user_id still wins)."""
    from datetime import UTC, datetime

    from sqlalchemy import event, text
    from sqlalchemy.engine import Connection

    from backend.storage.models import Dispute, Job, Observation, Profile, ProfileFact, Review
    from backend.storage.models import Session as SessionRow

    def _first_user_id(connection: Connection) -> int:
        row = connection.execute(text('SELECT id FROM "user" ORDER BY id LIMIT 1')).first()
        if row is not None:
            return int(row[0])
        now = datetime.now(UTC).isoformat().replace("+00:00", "Z")
        inserted = connection.execute(
            text('INSERT INTO "user" (created_at) VALUES (:ts) RETURNING id'),
            {"ts": now},
        ).first()
        assert inserted is not None
        return int(inserted[0])

    def _fill_user_id(_mapper: object, connection: Connection, target: object) -> None:
        if getattr(target, "user_id", None) is not None:
            return
        target.user_id = _first_user_id(connection)  # type: ignore[attr-defined]

    for model in (SessionRow, ProfileFact, Observation, Job, Review, Dispute, Profile):
        event.listen(model, "before_insert", _fill_user_id, propagate=True)

    yield

    for model in (SessionRow, ProfileFact, Observation, Job, Review, Dispute, Profile):
        event.remove(model, "before_insert", _fill_user_id)
