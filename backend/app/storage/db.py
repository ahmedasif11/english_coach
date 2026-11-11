from __future__ import annotations

import os
from pathlib import Path

from alembic import command
from alembic.config import Config
from sqlalchemy import Engine, create_engine, event
from sqlalchemy.orm import Session, sessionmaker

from backend.app.core.config import Settings

_REPO_ROOT = Path(__file__).resolve().parents[3]
_MIGRATIONS_DIR = _REPO_ROOT / "backend" / "app" / "storage" / "migrations"
DB_FILENAME = "app.sqlite"
_BUSY_TIMEOUT_MS = 5000
CONFIGURED_BY_APP = "configured_by_app"


def database_path(settings: Settings) -> Path:
    return settings.data_dir / DB_FILENAME


def sqlite_url(path: Path) -> str:
    return f"sqlite:///{path.resolve()}"


def ensure_data_dir(settings: Settings) -> Path:
    root = settings.data_dir
    root.mkdir(parents=True, exist_ok=True)
    os.chmod(root, 0o700)
    return root


def _apply_sqlite_pragmas(dbapi_connection: object, _connection_record: object) -> None:
    cursor = dbapi_connection.cursor()  # type: ignore[attr-defined]
    cursor.execute("PRAGMA journal_mode=WAL")
    cursor.execute("PRAGMA foreign_keys=ON")
    cursor.execute(f"PRAGMA busy_timeout={_BUSY_TIMEOUT_MS}")
    cursor.execute("PRAGMA synchronous=NORMAL")
    cursor.close()


def create_engine_for_path(db_path: Path, *, echo: bool = False) -> Engine:
    engine = create_engine(sqlite_url(db_path), echo=echo)
    event.listen(engine, "connect", _apply_sqlite_pragmas)
    return engine


def _alembic_config() -> Config:
    cfg = Config(str(_REPO_ROOT / "alembic.ini"))
    cfg.set_main_option("script_location", str(_MIGRATIONS_DIR))
    cfg.set_main_option("prepend_sys_path", str(_REPO_ROOT))
    return cfg


def run_migrations(settings: Settings) -> Path:
    """Apply Alembic migrations to head for the configured data directory."""
    ensure_data_dir(settings)
    db_path = database_path(settings)
    cfg = _alembic_config()
    cfg.set_main_option("sqlalchemy.url", sqlite_url(db_path))
    cfg.attributes[CONFIGURED_BY_APP] = True
    command.upgrade(cfg, "head")
    return db_path


def open_database(settings: Settings) -> tuple[Engine, sessionmaker[Session]]:
    """Ensure schema is current and return engine + session factory."""
    db_path = run_migrations(settings)
    engine = create_engine_for_path(db_path)
    factory: sessionmaker[Session] = sessionmaker(bind=engine, autoflush=False, autocommit=False)
    return engine, factory
