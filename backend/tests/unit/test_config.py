from __future__ import annotations

from pathlib import Path

import pytest
import yaml

from backend.app.core.config import Settings, load_settings
from backend.app.core.errors import ConfigError


def test_load_settings_from_yaml(tmp_path: Path) -> None:
    cfg = tmp_path / "app.yaml"
    cfg.write_text(
        yaml.dump(
            {
                "host": "127.0.0.1",
                "port": 9000,
                "data_dir": "~/custom_data",
                "log_level": "DEBUG",
                "offline_guard": False,
            }
        ),
        encoding="utf-8",
    )
    settings = load_settings(cfg, env={})
    assert settings.port == 9000
    assert settings.log_level == "DEBUG"
    assert settings.offline_guard is False
    assert settings.data_dir == Path.home() / "custom_data"


def test_data_dir_env_override(tmp_path: Path) -> None:
    cfg = tmp_path / "app.yaml"
    cfg.write_text(yaml.dump({"host": "127.0.0.1", "port": 8765}), encoding="utf-8")
    override = tmp_path / "from_env"
    settings = load_settings(cfg, env={"ENGLISH_COACH_DATA_DIR": str(override)})
    assert settings.data_dir == override


def test_non_loopback_host_rejected(tmp_path: Path) -> None:
    cfg = tmp_path / "app.yaml"
    cfg.write_text(yaml.dump({"host": "203.0.113.1", "port": 8765}), encoding="utf-8")
    with pytest.raises(ConfigError, match="invalid configuration"):
        load_settings(cfg, env={})


def test_settings_model_rejects_bad_host() -> None:
    with pytest.raises(ValueError, match="loopback"):
        Settings(host="8.8.8.8")


def test_default_config_resolves_from_repo_root(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.chdir(tmp_path)
    monkeypatch.delenv("ENGLISH_COACH_CONFIG", raising=False)
    settings = load_settings()
    assert settings.host == "127.0.0.1"
    assert settings.port == 8765


def test_database_url_defaults_to_loopback_postgres(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("ENGLISH_COACH_DATABASE_URL", raising=False)
    settings = Settings()
    assert settings.database_url.startswith("postgresql+psycopg://")
    assert "127.0.0.1:5433" in settings.database_url


def test_database_url_env_override(tmp_path: Path) -> None:
    cfg = tmp_path / "app.yaml"
    cfg.write_text("host: 127.0.0.1\nport: 8765\n", encoding="utf-8")
    url = "postgresql+psycopg://coach:coach@127.0.0.1:5433/english_coach?options=-csearch_path%3Dx"
    settings = load_settings(cfg, env={"ENGLISH_COACH_DATABASE_URL": url})
    assert settings.database_url == url


def test_database_url_rejects_non_loopback() -> None:
    with pytest.raises(ValueError, match="loopback"):
        Settings(database_url="postgresql+psycopg://user:pass@203.0.113.1/db")


def test_database_url_rejects_sqlite() -> None:
    with pytest.raises(ValueError, match="postgresql"):
        Settings(database_url="sqlite:////tmp/x.sqlite")
