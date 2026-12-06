from __future__ import annotations

import os
from pathlib import Path

from alembic import command
from alembic.config import Config
from sqlalchemy import Engine, create_engine
from sqlalchemy.orm import Session, sessionmaker

from backend.app.core.config import Settings

_REPO_ROOT = Path(__file__).resolve().parents[3]
_MIGRATIONS_DIR = _REPO_ROOT / "backend" / "app" / "storage" / "migrations"
CONFIGURED_BY_APP = "configured_by_app"


def alembic_sqlalchemy_url(database_url: str) -> str:
    """Escape % for Alembic's ConfigParser (e.g. search_path query options)."""
    return database_url.replace("%", "%%")


def ensure_data_dir(settings: Settings) -> Path:
    root = settings.data_dir
    root.mkdir(parents=True, exist_ok=True)
    os.chmod(root, 0o700)
    return root


def create_engine_for_settings(settings: Settings, *, echo: bool = False) -> Engine:
    return create_engine(settings.database_url, echo=echo, pool_pre_ping=True)


def _alembic_config() -> Config:
    cfg = Config(str(_REPO_ROOT / "alembic.ini"))
    cfg.set_main_option("script_location", str(_MIGRATIONS_DIR))
    cfg.set_main_option("prepend_sys_path", str(_REPO_ROOT))
    return cfg


def run_migrations(settings: Settings) -> None:
    """Apply Alembic migrations to head for the configured database URL."""
    ensure_data_dir(settings)
    cfg = _alembic_config()
    cfg.set_main_option("sqlalchemy.url", alembic_sqlalchemy_url(settings.database_url))
    cfg.attributes[CONFIGURED_BY_APP] = True
    command.upgrade(cfg, "head")


def open_database(settings: Settings) -> tuple[Engine, sessionmaker[Session]]:
    """Ensure schema is current and return engine + session factory."""
    run_migrations(settings)
    engine = create_engine_for_settings(settings)
    factory: sessionmaker[Session] = sessionmaker(bind=engine, autoflush=False, autocommit=False)
    return engine, factory
