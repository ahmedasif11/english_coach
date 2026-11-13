from __future__ import annotations

import asyncio
import json
import threading
import time

from fastapi.testclient import TestClient
from sqlalchemy.orm import sessionmaker

from backend.app.core.config import Settings, load_settings
from backend.app.jobs.runner import JobRunner
from backend.app.main import create_app
from backend.app.storage.db import create_engine_for_path, database_path, run_migrations
from backend.app.storage.models import Review

_API_BASE = "http://127.0.0.1:8765"
_ORIGIN_OK = "http://127.0.0.1:8765"


def _test_settings(**updates: object) -> Settings:
    base = load_settings()
    return base.model_copy(update=updates)


def _client(settings: Settings | None = None) -> tuple[TestClient, str]:
    resolved = settings or _test_settings(offline_guard=False)
    app = create_app(resolved)
    token = app.state.api_token
    client = TestClient(app, base_url=_API_BASE)
    return client, token


def _auth_headers(token: str, *, origin: str | None = _ORIGIN_OK) -> dict[str, str]:
    headers = {"X-Coach-Token": token}
    if origin is not None:
        headers["Origin"] = origin
    return headers


def test_health_no_token_models_jobs_shape() -> None:
    with _client(_test_settings(offline_guard=False))[0] as client:
        resp = client.get("/api/health")
    assert resp.status_code == 200
    body = resp.json()
    assert body["status"] == "ok"
    assert body["offline"] is True
    assert "version" in body
    assert "profile" in body["models"]
    assert body["jobs"]["queued"] == 0
    assert body["jobs"]["running"] is None


def test_forbidden_host() -> None:
    app = create_app(_test_settings(offline_guard=False))
    with TestClient(app, base_url="http://evil.test:8765") as client:
        resp = client.get(
            "/api/health",
            headers={"Host": "evil.test"},
        )
    assert resp.status_code == 403
    assert resp.json()["error"]["code"] == "FORBIDDEN_HOST"


def test_forbidden_origin() -> None:
    app = create_app(_test_settings(offline_guard=False))
    with TestClient(app, base_url=_API_BASE) as client:
        resp = client.get(
            "/api/profile",
            headers=_auth_headers(app.state.api_token, origin="http://evil:8765"),
        )
    assert resp.status_code == 403
    assert resp.json()["error"]["code"] == "FORBIDDEN_ORIGIN"


def test_good_origin_ok() -> None:
    app = create_app(_test_settings(offline_guard=False))
    with TestClient(app, base_url=_API_BASE) as client:
        resp = client.get("/api/profile", headers=_auth_headers(app.state.api_token))
    assert resp.status_code == 200


def test_missing_token_401() -> None:
    app = create_app(_test_settings(offline_guard=False))
    with TestClient(app, base_url=_API_BASE) as client:
        resp = client.get("/api/profile")
    assert resp.status_code == 401
    assert resp.json()["error"]["code"] == "UNAUTHORIZED"


def test_wrong_token_401() -> None:
    app = create_app(_test_settings(offline_guard=False))
    with TestClient(app, base_url=_API_BASE) as client:
        resp = client.get("/api/profile", headers={"X-Coach-Token": "wrong"})
    assert resp.status_code == 401


def test_profile_get_empty_put_partial_get() -> None:
    app = create_app(_test_settings(offline_guard=False))
    token = app.state.api_token
    with TestClient(app, base_url=_API_BASE) as client:
        empty = client.get("/api/profile", headers=_auth_headers(token))
        assert empty.status_code == 200
        assert empty.json()["display_name"] is None
        assert empty.json()["goals"] == []

        put = client.put(
            "/api/profile",
            headers=_auth_headers(token),
            json={"display_name": "Alex", "goals": ["fluency"]},
        )
        assert put.status_code == 200
        assert put.json()["display_name"] == "Alex"
        assert put.json()["goals"] == ["fluency"]

        again = client.get("/api/profile", headers=_auth_headers(token))
        assert again.json()["display_name"] == "Alex"
        assert again.json()["l1"] is None


def test_profile_level_estimate_rejected() -> None:
    app = create_app(_test_settings(offline_guard=False))
    token = app.state.api_token
    with TestClient(app, base_url=_API_BASE) as client:
        resp = client.put(
            "/api/profile",
            headers=_auth_headers(token),
            json={"level_estimate": "B2"},
        )
    assert resp.status_code == 422


def test_session_create_list_get_404() -> None:
    app = create_app(_test_settings(offline_guard=False))
    token = app.state.api_token
    with TestClient(app, base_url=_API_BASE) as client:
        created = client.post(
            "/api/sessions",
            headers=_auth_headers(token),
            json={"mode": "conversation", "scenario": "cafe"},
        )
        assert created.status_code == 201
        body = created.json()
        assert body["ws_url"] == f"/ws/session/{body['id']}"
        sid = body["id"]

        listing = client.get("/api/sessions", headers=_auth_headers(token))
        assert listing.status_code == 200
        assert any(s["id"] == sid for s in listing.json()["sessions"])

        one = client.get(f"/api/sessions/{sid}", headers=_auth_headers(token))
        assert one.json()["mode"] == "conversation"
        assert "plan_json" not in one.json()

        missing = client.get("/api/sessions/99999", headers=_auth_headers(token))
        assert missing.status_code == 404


def test_session_practice_mode_422() -> None:
    app = create_app(_test_settings(offline_guard=False))
    token = app.state.api_token
    with TestClient(app, base_url=_API_BASE) as client:
        resp = client.post(
            "/api/sessions",
            headers=_auth_headers(token),
            json={"mode": "practice"},
        )
    assert resp.status_code == 422


async def _wait_job_done(runner: JobRunner, job_id: int, *, timeout: float = 5.0) -> None:
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        view = runner.get(job_id)
        if view.status == "done":
            return
        await asyncio.sleep(0.02)
    raise AssertionError("job did not finish")


def test_end_session_job_and_conflict() -> None:
    app = create_app(_test_settings(offline_guard=False))
    token = app.state.api_token
    with TestClient(app, base_url=_API_BASE) as client:
        created = client.post(
            "/api/sessions",
            headers=_auth_headers(token),
            json={"mode": "baseline"},
        )
        sid = created.json()["id"]

        ended = client.post(f"/api/sessions/{sid}/end", headers=_auth_headers(token))
        assert ended.status_code == 202
        payload = ended.json()
        assert payload["status"] == "analyzing"
        job_id = payload["job_id"]

        runner: JobRunner = client.app.state.job_runner

        async def _wait() -> None:
            await _wait_job_done(runner, job_id, timeout=10.0)

        asyncio.run(_wait())
        assert runner.get(job_id).status == "done"

        second = client.post(f"/api/sessions/{sid}/end", headers=_auth_headers(token))
        assert second.status_code == 409
        assert second.json()["error"]["code"] == "CONFLICT"


def test_end_unknown_session_404() -> None:
    app = create_app(_test_settings(offline_guard=False))
    token = app.state.api_token
    with TestClient(app, base_url=_API_BASE) as client:
        resp = client.post("/api/sessions/424242/end", headers=_auth_headers(token))
    assert resp.status_code == 404


def test_review_not_ready_then_ready() -> None:
    app = create_app(_test_settings(offline_guard=False))
    token = app.state.api_token
    ts = "2025-01-01T00:00:00Z"

    with TestClient(app, base_url=_API_BASE) as client:
        factory = client.app.state.db
        created = client.post(
            "/api/sessions",
            headers=_auth_headers(token),
            json={"mode": "conversation"},
        )
        sid = created.json()["id"]
        client.post(f"/api/sessions/{sid}/end", headers=_auth_headers(token))

        not_ready = client.get(f"/api/sessions/{sid}/review", headers=_auth_headers(token))
        assert not_ready.status_code == 404
        body = not_ready.json()
        assert body["error"]["code"] == "REVIEW_NOT_READY"
        assert body["error"]["retryable"] is True
        assert body["status"] == "analyzing"

        with factory() as db:
            db.add(
                Review(
                    session_id=sid,
                    content_json=json.dumps({"summary": "ok"}),
                    generated_at=ts,
                )
            )
            db.commit()

        ready = client.get(f"/api/sessions/{sid}/review", headers=_auth_headers(token))
        assert ready.status_code == 200
        assert ready.json()["content"]["summary"] == "ok"


def test_get_job_and_404() -> None:
    app = create_app(_test_settings(offline_guard=False))
    token = app.state.api_token
    with TestClient(app, base_url=_API_BASE) as client:
        created = client.post(
            "/api/sessions",
            headers=_auth_headers(token),
            json={"mode": "conversation"},
        )
        sid = created.json()["id"]
        ended = client.post(f"/api/sessions/{sid}/end", headers=_auth_headers(token))
        job_id = ended.json()["job_id"]

        view = client.get(f"/api/jobs/{job_id}", headers=_auth_headers(token))
        assert view.status_code == 200
        assert view.json()["id"] == job_id

        missing = client.get("/api/jobs/999999", headers=_auth_headers(token))
        assert missing.status_code == 404


def test_scaffolds_501_and_delete_data_422() -> None:
    app = create_app(_test_settings(offline_guard=False))
    token = app.state.api_token
    h = _auth_headers(token)
    with TestClient(app, base_url=_API_BASE) as client:
        assert client.get("/api/export", headers=h).status_code == 501
        assert client.delete("/api/sessions/1", headers=h).status_code == 501
        bad = client.request("DELETE", "/api/data", headers=h, json={"confirm": "NOPE"})
        assert bad.status_code == 422
        no_body = client.delete("/api/data", headers=h)
        assert no_body.status_code == 422
        ok_confirm = client.request("DELETE", "/api/data", headers=h, json={"confirm": "DELETE"})
        assert ok_confirm.status_code == 501


def test_enqueue_from_worker_thread_wakes_runner() -> None:
    settings = load_settings()
    run_migrations(settings)
    engine = create_engine_for_path(database_path(settings))
    factory = sessionmaker(bind=engine, autoflush=False, autocommit=False)

    async def _run() -> None:
        handled = asyncio.Event()
        runner = JobRunner(factory)

        async def handler(_ctx) -> None:
            handled.set()

        runner.register("wake_test", handler)
        await runner.start()
        await asyncio.sleep(0.05)

        def worker() -> None:
            runner.enqueue("wake_test", {})

        thread = threading.Thread(target=worker)
        thread.start()
        await asyncio.wait_for(handled.wait(), timeout=2.0)
        thread.join(timeout=2.0)
        await runner.stop()

    try:
        asyncio.run(_run())
    finally:
        engine.dispose()


def test_profile_field_max_length_422() -> None:
    app = create_app(_test_settings(offline_guard=False))
    token = app.state.api_token
    with TestClient(app, base_url=_API_BASE) as client:
        resp = client.put(
            "/api/profile",
            headers=_auth_headers(token),
            json={"display_name": "x" * 201},
        )
    assert resp.status_code == 422


def test_profile_goals_list_max_items_422() -> None:
    app = create_app(_test_settings(offline_guard=False))
    token = app.state.api_token
    with TestClient(app, base_url=_API_BASE) as client:
        resp = client.put(
            "/api/profile",
            headers=_auth_headers(token),
            json={"goals": ["ok"] * 21},
        )
    assert resp.status_code == 422


def test_profile_goals_item_max_length_422() -> None:
    app = create_app(_test_settings(offline_guard=False))
    token = app.state.api_token
    with TestClient(app, base_url=_API_BASE) as client:
        resp = client.put(
            "/api/profile",
            headers=_auth_headers(token),
            json={"goals": ["x" * 201]},
        )
    assert resp.status_code == 422


def test_profile_available_min_per_day_bounds_422() -> None:
    app = create_app(_test_settings(offline_guard=False))
    token = app.state.api_token
    headers = _auth_headers(token)
    with TestClient(app, base_url=_API_BASE) as client:
        low = client.put("/api/profile", headers=headers, json={"available_min_per_day": -1})
        high = client.put("/api/profile", headers=headers, json={"available_min_per_day": 1441})
    assert low.status_code == 422
    assert high.status_code == 422


def test_profile_settings_json_size_422() -> None:
    app = create_app(_test_settings(offline_guard=False))
    token = app.state.api_token
    blob = {"k": "v" * 5000}
    with TestClient(app, base_url=_API_BASE) as client:
        resp = client.put(
            "/api/profile",
            headers=_auth_headers(token),
            json={"settings": blob},
        )
    assert resp.status_code == 422
