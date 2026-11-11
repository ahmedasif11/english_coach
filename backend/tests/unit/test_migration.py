from __future__ import annotations

import logging
from pathlib import Path

import pytest
from alembic import command
from alembic.config import Config
from sqlalchemy import create_engine, inspect, text

from backend.app.core.config import Settings, load_settings
from backend.app.storage.db import DB_FILENAME, database_path, run_migrations

_REPO_ROOT = Path(__file__).resolve().parents[3]


def test_alembic_upgrade_and_downgrade() -> None:
    settings = load_settings()
    db_path = database_path(settings)
    cfg = Config(str(_REPO_ROOT / "alembic.ini"))
    cfg.set_main_option("sqlalchemy.url", f"sqlite:///{db_path.resolve()}")

    command.upgrade(cfg, "head")
    engine = create_engine(f"sqlite:///{db_path.resolve()}")
    with engine.connect() as conn:
        tables = set(inspect(conn).get_table_names())
    assert "session" in tables
    assert "observation" in tables

    command.downgrade(cfg, "base")
    with engine.connect() as conn:
        after = set(inspect(conn).get_table_names())
    engine.dispose()
    assert "session" not in after


def test_run_migrations_from_non_repo_cwd(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    work = tmp_path / "work"
    work.mkdir()
    data_dir = tmp_path / "migrate_data"
    data_dir.mkdir()
    monkeypatch.chdir(work)
    settings = Settings(data_dir=data_dir, offline_guard=False)
    run_migrations(settings)
    assert (data_dir / DB_FILENAME).is_file()


def test_run_migrations_uses_settings_data_dir_not_env(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    dir_a = tmp_path / "env_a"
    dir_b = tmp_path / "settings_b"
    dir_a.mkdir()
    dir_b.mkdir()
    monkeypatch.setenv("ENGLISH_COACH_DATA_DIR", str(dir_a))
    settings = Settings(data_dir=dir_b, offline_guard=False)
    run_migrations(settings)
    assert (dir_b / DB_FILENAME).is_file()
    assert not (dir_a / DB_FILENAME).exists()
    with create_engine(f"sqlite:///{(dir_b / DB_FILENAME).resolve()}").connect() as conn:
        assert inspect(conn).has_table("session")
    if (dir_a / DB_FILENAME).exists():
        pytest.fail("unexpected database in ENGLISH_COACH_DATA_DIR")


def test_run_migrations_preserves_app_loggers() -> None:
    probe = logging.getLogger("backend.app.probe")
    run_migrations(load_settings())
    assert probe.disabled is False


def test_cli_env_derives_db_from_settings(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    data_dir = tmp_path / "cli_data"
    data_dir.mkdir()
    monkeypatch.delenv("ENGLISH_COACH_DATA_DIR", raising=False)
    monkeypatch.setenv("ENGLISH_COACH_DATA_DIR", str(data_dir))
    cfg = Config(str(_REPO_ROOT / "alembic.ini"))
    command.upgrade(cfg, "head")
    db_file = data_dir / DB_FILENAME
    assert db_file.is_file()
    with create_engine(f"sqlite:///{db_file.resolve()}").connect() as conn:
        assert conn.execute(text("SELECT name FROM sqlite_master WHERE name='session'")).scalar()
    command.downgrade(cfg, "base")
