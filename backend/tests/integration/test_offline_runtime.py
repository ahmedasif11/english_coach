from __future__ import annotations

import ipaddress
import socket
from pathlib import Path
from unittest.mock import patch

import pytest
import yaml
from fastapi.testclient import TestClient

from backend.core.config import load_settings
from backend.core.errors import ConfigError, OfflineViolation
from backend.core.offline import offline_guard_active
from backend.main import create_app, run
from backend.storage.db import run_migrations

_API_BASE = "http://127.0.0.1:8765"
_REPO_ROOT = Path(__file__).resolve().parents[3]


def _is_loopback_bind_host(host: str) -> bool:
    if host in ("localhost", "::1"):
        return True
    try:
        return ipaddress.ip_address(host).is_loopback
    except ValueError:
        return False


def test_lifespan_egress_guard_and_health(tmp_path: Path) -> None:
    settings = load_settings().model_copy(update={"data_dir": tmp_path})
    assert settings.offline_guard is True
    app = create_app(settings)

    with TestClient(app, base_url=_API_BASE) as client:
        assert offline_guard_active() is True

        sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        try:
            with pytest.raises(OfflineViolation):
                sock.connect(("203.0.113.1", 80))
        finally:
            sock.close()

        with pytest.raises(OfflineViolation):
            socket.create_connection(("203.0.113.1", 80), timeout=0.05)

        server = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        server.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        server.bind(("127.0.0.1", 0))
        server.listen(1)
        port = server.getsockname()[1]
        peer = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        try:
            peer.connect(("127.0.0.1", port))
        finally:
            peer.close()
            server.close()

        resp = client.get("/api/health")
        assert resp.status_code == 200
        body = resp.json()
        assert body["status"] == "ok"
        assert "offline" not in body
        assert body["profile"] == "local-offline"
        assert body["providers"]["conversation_llm"] == "ollama"

    assert offline_guard_active() is False


def test_hosted_profile_allows_configured_remote_host(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    src = yaml.safe_load((_REPO_ROOT / "config" / "models.yaml").read_text(encoding="utf-8"))
    src["roles"]["conversation_llm"]["endpoint"] = "https://api.example.com/v1"
    models_path = tmp_path / "models.yaml"
    models_path.write_text(yaml.dump(src), encoding="utf-8")
    monkeypatch.setenv("ENGLISH_COACH_MODELS_CONFIG", str(models_path))

    settings = load_settings().model_copy(
        update={
            "profile": "hosted",
            "host": "0.0.0.0",
            "data_dir": tmp_path,
            "auth_secret": "integration-test-secret",
            "google_client_id": "integration-client",
            "allowed_hosts": ("127.0.0.1", "localhost"),
        }
    )
    run_migrations(settings)
    app = create_app(settings)
    from backend.core.offline import destination_allowed

    with TestClient(app, base_url=_API_BASE) as client:
        assert offline_guard_active() is True
        assert destination_allowed(("api.example.com", 443))
        sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        try:
            with pytest.raises(OfflineViolation):
                sock.connect(("203.0.113.1", 80))
        finally:
            sock.close()
        resp = client.get("/api/health")
        assert resp.status_code == 200
        assert resp.json()["profile"] == "hosted"

    assert offline_guard_active() is False


def test_non_loopback_host_in_yaml_rejected(tmp_path: Path) -> None:
    src = _REPO_ROOT / "config" / "app.yaml"
    data = yaml.safe_load(src.read_text(encoding="utf-8")) or {}
    data["host"] = "0.0.0.0"
    data["data_dir"] = str(tmp_path)
    cfg = tmp_path / "app_bad_host.yaml"
    cfg.write_text(yaml.dump(data), encoding="utf-8")

    with pytest.raises(ConfigError, match="loopback"):
        load_settings(cfg, env={})


def test_run_requests_loopback_bind_only() -> None:
    with patch("backend.main.uvicorn.run") as mock_run:
        run()
    mock_run.assert_called_once()
    call = mock_run.call_args
    assert call.args[0] == "backend.main:create_app"
    assert call.kwargs["factory"] is True
    assert _is_loopback_bind_host(call.kwargs["host"])