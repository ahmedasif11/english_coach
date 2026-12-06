from __future__ import annotations

import logging
from pathlib import Path

import pytest
from alembic import command
from alembic.config import Config
from sqlalchemy import create_engine, inspect

from backend.app.core.config import Settings, load_settings
from backend.app.storage.db import alembic_sqlalchemy_url, run_migrations
from backend.tests.conftest import schema_database_url

_REPO_ROOT = Path(__file__).resolve().parents[3]


def test_alembic_upgrade_and_downgrade(_isolated_postgres_schema: str) -> None:
    url = schema_database_url(_isolated_postgres_schema)
    cfg = Config(str(_REPO_ROOT / "alembic.ini"))
    cfg.set_main_option("sqlalchemy.url", alembic_sqlalchemy_url(url))

    command.upgrade(cfg, "head")
    engine = create_engine(url, pool_pre_ping=True)
    with engine.connect() as conn:
        tables = set(inspect(conn).get_table_names())
    assert "session" in tables
    assert "observation" in tables

    command.downgrade(cfg, "base")
    with engine.connect() as conn:
        after = set(inspect(conn).get_table_names())
    engine.dispose()
    assert "session" not in after


def test_run_migrations_from_non_repo_cwd(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path, _isolated_postgres_schema: str
) -> None:
    work = tmp_path / "work"
    work.mkdir()
    data_dir = tmp_path / "migrate_data"
    data_dir.mkdir()
    monkeypatch.chdir(work)
    settings = Settings(
        data_dir=data_dir,
        offline_guard=False,
        database_url=schema_database_url(_isolated_postgres_schema),
    )
    run_migrations(settings)
    engine = create_engine(settings.database_url, pool_pre_ping=True)
    with engine.connect() as conn:
        assert inspect(conn).has_table("session")
    engine.dispose()


def test_run_migrations_uses_settings_data_dir_not_env(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
    _isolated_postgres_schema: str,
) -> None:
    dir_a = tmp_path / "env_a"
    dir_b = tmp_path / "settings_b"
    settings = Settings(
        data_dir=dir_b,
        offline_guard=False,
        database_url=schema_database_url(_isolated_postgres_schema),
    )
    monkeypatch.setenv("ENGLISH_COACH_DATA_DIR", str(dir_a))
    run_migrations(settings)
    assert dir_b.is_dir()
    assert not dir_a.exists()


def test_run_migrations_preserves_app_loggers() -> None:
    probe = logging.getLogger("backend.app.probe")
    run_migrations(load_settings())
    assert probe.disabled is False


def test_cli_env_derives_db_from_settings(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
    _isolated_postgres_schema: str,
) -> None:
    data_dir = tmp_path / "cli_data"
    data_dir.mkdir()
    url = schema_database_url(_isolated_postgres_schema)
    monkeypatch.setenv("ENGLISH_COACH_DATABASE_URL", url)
    monkeypatch.delenv("ENGLISH_COACH_DATA_DIR", raising=False)
    monkeypatch.setenv("ENGLISH_COACH_DATA_DIR", str(data_dir))
    cfg = Config(str(_REPO_ROOT / "alembic.ini"))
    command.upgrade(cfg, "head")
    engine = create_engine(url, pool_pre_ping=True)
    with engine.connect() as conn:
        tables = inspect(conn).get_table_names()
        assert "session" in tables
    engine.dispose()
    command.downgrade(cfg, "base")
