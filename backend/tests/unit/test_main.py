from __future__ import annotations

from pathlib import Path

import pytest
import yaml
from fastapi.testclient import TestClient

from backend.core.config import load_settings
from backend.core.errors import ConfigError, ModelUnavailable, NotFound
from backend.core.offline import offline_guard_active
from backend.main import create_app

_REPO_ROOT = Path(__file__).resolve().parents[3]

_API_BASE = "http://127.0.0.1:8765"


def test_health_profile_and_providers() -> None:
    settings = load_settings().model_copy(update={"offline_guard": False})
    app = create_app(settings)
    with TestClient(app, base_url=_API_BASE) as client:
        resp = client.get("/api/health")
    assert resp.status_code == 200
    body = resp.json()
    assert body["status"] == "ok"
    assert "offline" not in body
    assert body["profile"] == "local-offline"
    assert body["providers"]["conversation_llm"] == "ollama"
    assert "version" in body


def test_local_offline_openai_env_rejects_before_guard(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("ENGLISH_COACH_LLM_PROVIDER", "openai")
    monkeypatch.setenv("OPENAI_API_KEY", "sk-test")
    settings = load_settings().model_copy(update={"offline_guard": True})
    app = create_app(settings)
    with (
        pytest.raises(ConfigError, match="local-offline"),
        TestClient(app, base_url=_API_BASE, raise_server_exceptions=True),
    ):
        pass
    assert offline_guard_active() is False


def test_local_offline_non_loopback_endpoint_rejects_before_guard(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    src = yaml.safe_load((_REPO_ROOT / "config" / "models.yaml").read_text(encoding="utf-8"))
    src["roles"]["conversation_llm"]["endpoint"] = "https://api.example.com/v1"
    models_path = tmp_path / "models.yaml"
    models_path.write_text(yaml.dump(src), encoding="utf-8")
    monkeypatch.setenv("ENGLISH_COACH_MODELS_CONFIG", str(models_path))

    settings = load_settings().model_copy(update={"offline_guard": True, "data_dir": tmp_path})
    app = create_app(settings)
    with (
        pytest.raises(ConfigError, match="local-offline"),
        TestClient(app, base_url=_API_BASE, raise_server_exceptions=True),
    ):
        pass
    assert offline_guard_active() is False


def test_coach_error_envelope() -> None:
    settings = load_settings().model_copy(update={"offline_guard": False})
    app = create_app(settings)

    @app.get("/api/_test/not-found")
    def _not_found() -> None:
        raise NotFound("missing resource")

    @app.get("/api/_test/model")
    def _model() -> None:
        raise ModelUnavailable("model down")

    token = app.state.api_token
    headers = {"X-Coach-Token": token}
    with TestClient(app, base_url=_API_BASE) as client:
        nf = client.get("/api/_test/not-found", headers=headers)
        mo = client.get("/api/_test/model", headers=headers)

    assert nf.status_code == 404
    assert nf.json() == {
        "error": {"code": "NOT_FOUND", "message": "missing resource", "retryable": False}
    }
    assert mo.status_code == 503
    assert mo.json() == {
        "error": {"code": "MODEL_UNAVAILABLE", "message": "model down", "retryable": True}
    }
