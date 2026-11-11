from __future__ import annotations

from fastapi.testclient import TestClient

from backend.app.core.config import Settings
from backend.app.core.errors import ModelUnavailable, NotFound
from backend.app.main import create_app


def test_health_offline_flag() -> None:
    settings = Settings(offline_guard=False)
    app = create_app(settings)
    with TestClient(app) as client:
        resp = client.get("/api/health")
    assert resp.status_code == 200
    body = resp.json()
    assert body["status"] == "ok"
    assert body["offline"] is True
    assert "version" in body


def test_coach_error_envelope() -> None:
    settings = Settings(offline_guard=False)
    app = create_app(settings)

    @app.get("/api/_test/not-found")
    def _not_found() -> None:
        raise NotFound("missing resource")

    @app.get("/api/_test/model")
    def _model() -> None:
        raise ModelUnavailable("model down")

    with TestClient(app) as client:
        nf = client.get("/api/_test/not-found")
        mo = client.get("/api/_test/model")

    assert nf.status_code == 404
    assert nf.json() == {
        "error": {"code": "NOT_FOUND", "message": "missing resource", "retryable": False}
    }
    assert mo.status_code == 503
    assert mo.json() == {
        "error": {"code": "MODEL_UNAVAILABLE", "message": "model down", "retryable": True}
    }
