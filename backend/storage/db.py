from __future__ import annotations

import os
from pathlib import Path

from alembic import command
from alembic.config import Config
from alembic.script import ScriptDirectory
from sqlalchemy import Engine, create_engine, text
from sqlalchemy.orm import Session, sessionmaker

from backend.core.config import Settings

_REPO_ROOT = Path(__file__).resolve().parents[2]
_MIGRATIONS_DIR = Path(__file__).resolve().parent / "migrations"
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


def _alembic_head_revision() -> str:
    cfg = _alembic_config()
    script = ScriptDirectory.from_config(cfg)
    head = script.get_current_head()
    if head is None:
        msg = "no Alembic head revision"
        raise RuntimeError(msg)
    return head


def schema_at_head(settings: Settings) -> bool:
    """True when alembic_version matches the script head (missing table => false)."""
    engine = create_engine_for_settings(settings)
    try:
        from sqlalchemy import inspect

        with engine.connect() as conn:
            if not inspect(conn).has_table("alembic_version"):
                return False
            row = conn.execute(text("SELECT version_num FROM alembic_version LIMIT 1")).first()
            if row is None:
                return False
            current = str(row[0])
    finally:
        engine.dispose()
    return current == _alembic_head_revision()


def open_database(
    settings: Settings,
    *,
    migrate: bool | None = None,
) -> tuple[Engine, sessionmaker[Session]]:
    """Open the database; migrate on start only for local-offline unless overridden."""
    if migrate is None:
        migrate = settings.profile == "local-offline"
    if migrate:
        run_migrations(settings)
    engine = create_engine_for_settings(settings)
    factory: sessionmaker[Session] = sessionmaker(bind=engine, autoflush=False, autocommit=False)
    return engine, factory
