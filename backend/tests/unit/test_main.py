from __future__ import annotations

from fastapi.testclient import TestClient

from backend.app.core.config import load_settings
from backend.app.core.errors import ModelUnavailable, NotFound
from backend.app.main import create_app

_API_BASE = "http://127.0.0.1:8765"


def test_health_offline_flag() -> None:
    settings = load_settings().model_copy(update={"offline_guard": False})
    app = create_app(settings)
    with TestClient(app, base_url=_API_BASE) as client:
        resp = client.get("/api/health")
    assert resp.status_code == 200
    body = resp.json()
    assert body["status"] == "ok"
    assert body["offline"] is True
    assert "version" in body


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
