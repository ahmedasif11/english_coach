from __future__ import annotations

import html
from pathlib import Path

from fastapi.testclient import TestClient

from backend.core.config import Settings, load_settings
from backend.main import create_app
from backend.storage.db import run_migrations

_API_BASE = "http://127.0.0.1:8765"
_HOST_OK = {"Host": "127.0.0.1:8765"}


def _test_settings(frontend_dir: Path, **updates: object) -> Settings:
    base = load_settings().model_copy(update={"offline_guard": False, "frontend_dir": frontend_dir})
    return base.model_copy(update=updates)


def _client(frontend_dir: Path) -> tuple[TestClient, str]:
    app = create_app(_test_settings(frontend_dir))
    return TestClient(app, base_url=_API_BASE), app.state.api_token


def _write_ui(
    root: Path,
    *,
    index_body: str | None = None,
    extra: dict[str, str] | None = None,
) -> None:
    root.mkdir(parents=True, exist_ok=True)
    body = index_body if index_body is not None else (
        '<!DOCTYPE html><html><head>'
        '<meta name="coach-token" content="__COACH_TOKEN__" />'
        "</head><body>home</body></html>"
    )
    (root / "index.html").write_text(body, encoding="utf-8")
    for rel, content in (extra or {}).items():
        path = root / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(content, encoding="utf-8")


def test_hosted_static_root_404_no_placeholder(tmp_path: Path) -> None:
    ui = tmp_path / "ui"
    _write_ui(ui)
    settings = _test_settings(
        ui,
        profile="hosted",
        auth_secret="hosted-auth-secret-at-least-16",
        google_client_id="test-google-client-id",
    )
    run_migrations(settings)
    app = create_app(settings)
    with TestClient(app, base_url=_API_BASE) as client:
        resp = client.get("/", headers=_HOST_OK)
    assert resp.status_code == 404
    assert "__COACH_TOKEN__" not in resp.text


def test_root_injects_token_with_security_headers(tmp_path: Path) -> None:
    ui = tmp_path / "ui"
    _write_ui(ui)
    client, token = _client(ui)
    with client:
        resp = client.get("/", headers=_HOST_OK)
    assert resp.status_code == 200
    assert token in resp.text
    assert "__COACH_TOKEN__" not in resp.text
    assert resp.headers["cache-control"] == "no-store"
    assert resp.headers["x-content-type-options"] == "nosniff"
    assert resp.headers["referrer-policy"] == "no-referrer"
    assert resp.headers["x-frame-options"] == "DENY"


def test_token_html_escaped(tmp_path: Path) -> None:
    ui = tmp_path / "ui"
    _write_ui(ui)
    app = create_app(_test_settings(ui))
    app.state.api_token = '<>&"\''
    with TestClient(app, base_url=_API_BASE) as client:
        resp = client.get("/", headers=_HOST_OK)
    escaped = html.escape('<>&"\'', quote=True)
    assert escaped in resp.text
    assert '<>&"\'' not in resp.text


def test_nested_trailing_slash_index(tmp_path: Path) -> None:
    ui = tmp_path / "ui"
    _write_ui(ui, extra={"about/index.html": "<html>about</html>"})
    with _client(ui)[0] as client:
        resp = client.get("/about/", headers=_HOST_OK)
    assert resp.status_code == 200
    assert "about" in resp.text


def test_asset_content_type_and_no_injection(tmp_path: Path) -> None:
    ui = tmp_path / "ui"
    _write_ui(ui, extra={"_next/static/chunk.js": "console.log('x');"})
    client, token = _client(ui)
    with client:
        resp = client.get("/_next/static/chunk.js", headers=_HOST_OK)
    assert resp.status_code == 200
    assert resp.headers["content-type"].startswith("text/javascript")
    assert token not in resp.text
    assert "immutable" in resp.headers.get("cache-control", "")


def test_path_traversal_rejected(tmp_path: Path) -> None:
    ui = tmp_path / "ui"
    _write_ui(ui)
    with _client(ui)[0] as client:
        for path in (
            "/%2e%2e%2findex.html",
            "/foo/%2e%2e/%2e%2e/etc/passwd",
            "/%2fetc%2fpasswd",
        ):
            resp = client.get(path, headers=_HOST_OK)
            assert resp.status_code == 404


def test_bad_host_html_and_asset(tmp_path: Path) -> None:
    ui = tmp_path / "ui"
    _write_ui(ui, extra={"app.js": "// js"})
    with _client(ui)[0] as client:
        html_resp = client.get("/", headers={"Host": "evil.test"})
        asset_resp = client.get("/app.js", headers={"Host": "evil.test"})
    assert html_resp.status_code == 403
    assert html_resp.json()["error"]["code"] == "FORBIDDEN_HOST"
    assert asset_resp.status_code == 403
    assert asset_resp.json()["error"]["code"] == "FORBIDDEN_HOST"


def test_missing_build_503_no_token(tmp_path: Path) -> None:
    ui = tmp_path / "empty"
    ui.mkdir()
    app = create_app(_test_settings(ui))
    token = app.state.api_token
    with TestClient(app, base_url=_API_BASE) as client:
        resp = client.get("/", headers=_HOST_OK)
    assert resp.status_code == 503
    assert "pnpm build" in resp.text
    assert token not in resp.text
    assert "__COACH_TOKEN__" not in resp.text


def test_api_unchanged(tmp_path: Path) -> None:
    ui = tmp_path / "ui"
    _write_ui(ui)
    app = create_app(_test_settings(ui))
    token = app.state.api_token
    with TestClient(app, base_url=_API_BASE) as client:
        health = client.get("/api/health", headers=_HOST_OK)
        assert health.status_code == 200
        profile_no = client.get("/api/profile", headers=_HOST_OK)
        assert profile_no.status_code == 401
        profile = client.get(
            "/api/profile",
            headers={**_HOST_OK, "X-Coach-Token": token},
        )
        assert profile.status_code == 200


def test_unknown_api_not_swallowed(tmp_path: Path) -> None:
    ui = tmp_path / "ui"
    _write_ui(ui)
    client, token = _client(ui)
    with client:
        resp = client.get(
            "/api/unknown",
            headers={**_HOST_OK, "X-Coach-Token": token},
        )
    assert resp.status_code == 404
    assert resp.json() == {"detail": "Not Found"}


def test_ws_path_not_swallowed(tmp_path: Path) -> None:
    ui = tmp_path / "ui"
    _write_ui(ui)
    with _client(ui)[0] as client:
        resp = client.get("/ws/session/1", headers=_HOST_OK)
    assert resp.status_code == 404
    assert resp.json() == {"detail": "Not Found"}
