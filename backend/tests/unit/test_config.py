from __future__ import annotations

from pathlib import Path

import pytest
import yaml

from backend.core.config import Settings, load_settings
from backend.core.errors import ConfigError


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


def test_default_profile_is_local_offline() -> None:
    assert Settings().profile == "local-offline"


def test_hosted_profile_allows_non_loopback_host(tmp_path: Path) -> None:
    cfg = tmp_path / "app.yaml"
    cfg.write_text(
        yaml.dump({"profile": "hosted", "host": "0.0.0.0", "port": 8765}),
        encoding="utf-8",
    )
    settings = load_settings(
        cfg,
        env={
            "ENGLISH_COACH_AUTH_SECRET": "test-secret",
            "ENGLISH_COACH_GOOGLE_CLIENT_ID": "test-client",
        },
    )
    assert settings.profile == "hosted"
    assert settings.host == "0.0.0.0"


def test_hosted_profile_via_settings_model() -> None:
    settings = Settings(
        profile="hosted",
        host="0.0.0.0",
        auth_secret="test-secret",
        google_client_id="test-client",
    )
    assert settings.host == "0.0.0.0"


def test_local_offline_default_rejects_zero_bind(tmp_path: Path) -> None:
    cfg = tmp_path / "app.yaml"
    cfg.write_text(yaml.dump({"host": "0.0.0.0", "port": 8765}), encoding="utf-8")
    with pytest.raises(ConfigError, match="loopback"):
        load_settings(cfg, env={})


def test_local_offline_explicit_rejects_zero_bind(tmp_path: Path) -> None:
    cfg = tmp_path / "app.yaml"
    cfg.write_text(
        yaml.dump({"profile": "local-offline", "host": "0.0.0.0", "port": 8765}),
        encoding="utf-8",
    )
    with pytest.raises(ConfigError, match="loopback"):
        load_settings(cfg, env={})


def test_profile_env_overrides_yaml_to_hosted(tmp_path: Path) -> None:
    cfg = tmp_path / "app.yaml"
    cfg.write_text(
        yaml.dump({"profile": "local-offline", "host": "0.0.0.0", "port": 8765}),
        encoding="utf-8",
    )
    settings = load_settings(
        cfg,
        env={
            "ENGLISH_COACH_PROFILE": "hosted",
            "ENGLISH_COACH_AUTH_SECRET": "test-secret",
            "ENGLISH_COACH_GOOGLE_CLIENT_ID": "test-client",
        },
    )
    assert settings.profile == "hosted"
    assert settings.host == "0.0.0.0"


def test_profile_env_overrides_yaml_to_local_offline(tmp_path: Path) -> None:
    cfg = tmp_path / "app.yaml"
    cfg.write_text(
        yaml.dump({"profile": "hosted", "host": "0.0.0.0", "port": 8765}),
        encoding="utf-8",
    )
    with pytest.raises(ConfigError, match="loopback"):
        load_settings(cfg, env={"ENGLISH_COACH_PROFILE": "local-offline"})


def test_invalid_profile_rejected(tmp_path: Path) -> None:
    cfg = tmp_path / "app.yaml"
    cfg.write_text(yaml.dump({"profile": "cloud", "host": "127.0.0.1"}), encoding="utf-8")
    with pytest.raises(ConfigError, match="invalid configuration"):
        load_settings(cfg, env={})


def test_models_yaml_path_default(monkeypatch: pytest.MonkeyPatch) -> None:
    from backend.providers.util import models_yaml_path

    monkeypatch.delenv("ENGLISH_COACH_MODELS_CONFIG", raising=False)
    repo_root = Path(__file__).resolve().parents[3]
    assert models_yaml_path() == repo_root / "config" / "models.yaml"


def test_models_yaml_path_env_override(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    from backend.providers.util import models_yaml_path

    custom = tmp_path / "my_models.yaml"
    custom.write_text("roles: {}\n", encoding="utf-8")
    monkeypatch.setenv("ENGLISH_COACH_MODELS_CONFIG", str(custom))
    assert models_yaml_path() == custom.resolve()


def test_models_yaml_path_env_relative_to_repo(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    from backend.providers.util import models_yaml_path

    rel_dir = tmp_path / "alt"
    rel_dir.mkdir()
    rel_file = rel_dir / "models.yaml"
    rel_file.write_text("roles: {}\n", encoding="utf-8")
    monkeypatch.chdir(tmp_path)
    monkeypatch.setenv("ENGLISH_COACH_MODELS_CONFIG", "alt/models.yaml")
    path = models_yaml_path()
    repo_root = Path(__file__).resolve().parents[3]
    assert path == (repo_root / "alt" / "models.yaml").resolve()


def test_repo_app_yaml_has_no_secret_values() -> None:
    repo_root = Path(__file__).resolve().parents[3]
    data = yaml.safe_load((repo_root / "config" / "app.yaml").read_text(encoding="utf-8")) or {}

    forbidden_key_suffixes = ("api_key", "api_secret", "password", "secret_key")

    def walk(obj: object, key: str = "") -> None:
        if isinstance(obj, dict):
            for k, v in obj.items():
                lk = str(k).lower()
                assert not any(lk == s or lk.endswith(f"_{s}") for s in forbidden_key_suffixes)
                walk(v, str(k))
        elif isinstance(obj, list):
            for item in obj:
                walk(item, key)
        elif isinstance(obj, str) and key:
            assert not obj.startswith(("sk-", "Bearer "))

    walk(data)
