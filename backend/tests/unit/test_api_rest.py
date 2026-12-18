from __future__ import annotations

import asyncio
import json
import threading
import time

from fastapi.testclient import TestClient
from sqlalchemy import func, select
from sqlalchemy.orm import sessionmaker

from backend.core.config import Settings, load_settings
from backend.jobs.runner import JobRunner
from backend.main import create_app
from backend.storage.db import create_engine_for_settings, run_migrations
from backend.storage.models import Job, PracticeRun, Review
from backend.storage.models import Session as SessionRow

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
    assert "offline" not in body
    assert body["profile"] == "local-offline"
    assert "conversation_llm" in body["providers"]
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
        ended = client.post(f"/api/sessions/{sid}/end", headers=_auth_headers(token))
        job_id = ended.json()["job_id"]

        not_ready = client.get(f"/api/sessions/{sid}/review", headers=_auth_headers(token))
        assert not_ready.status_code == 404
        body = not_ready.json()
        assert body["error"]["code"] == "REVIEW_NOT_READY"
        assert body["error"]["retryable"] is True
        assert body["status"] == "analyzing"
        assert body["job_id"] == job_id

        with factory() as db:
            job = db.get(Job, job_id)
            assert job is not None
            payload = json.loads(job.payload_json)
            payload["progress"] = 0.42
            job.payload_json = json.dumps(payload, separators=(",", ":"))
            db.commit()

        with_progress = client.get(f"/api/sessions/{sid}/review", headers=_auth_headers(token))
        assert with_progress.status_code == 404
        assert with_progress.json()["progress"] == 0.42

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


def test_delete_data_422_without_valid_confirm() -> None:
    app = create_app(_test_settings(offline_guard=False))
    token = app.state.api_token
    h = _auth_headers(token)
    with TestClient(app, base_url=_API_BASE) as client:
        bad = client.request("DELETE", "/api/data", headers=h, json={"confirm": "NOPE"})
        assert bad.status_code == 422
        no_body = client.delete("/api/data", headers=h)
        assert no_body.status_code == 422


def test_enqueue_from_worker_thread_wakes_runner() -> None:
    settings = load_settings()
    run_migrations(settings)
    engine = create_engine_for_settings(settings)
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


def test_second_session_create_session_active_extras() -> None:
    with _client(_test_settings(offline_guard=False))[0] as client:
        token = client.app.state.api_token
        first = client.post(
            "/api/sessions",
            headers=_auth_headers(token),
            json={"mode": "conversation"},
        )
        assert first.status_code == 201
        blocked = client.post(
            "/api/sessions",
            headers=_auth_headers(token),
            json={"mode": "baseline"},
        )
        assert blocked.status_code == 409
        body = blocked.json()
        assert body["error"]["code"] == "SESSION_ACTIVE"
        assert body["session_id"] == first.json()["id"]
        assert body["mode"] == "conversation"


def test_abandon_session_ended_no_job() -> None:
    with _client(_test_settings(offline_guard=False))[0] as client:
        token = client.app.state.api_token
        factory: sessionmaker = client.app.state.db
        created = client.post(
            "/api/sessions",
            headers=_auth_headers(token),
            json={"mode": "conversation"},
        )
        sid = created.json()["id"]
        with factory() as db:
            before_jobs = int(db.scalar(select(func.count()).select_from(Job)) or 0)
        abandoned = client.post(
            f"/api/sessions/{sid}/abandon",
            headers=_auth_headers(token),
        )
        assert abandoned.status_code == 200
        assert abandoned.json() == {"session_id": sid, "status": "ended"}
        with factory() as db:
            sess = db.get(SessionRow, sid)
            assert sess is not None
            assert sess.status == "ended"
            assert sess.ended_at is not None
            after_jobs = int(db.scalar(select(func.count()).select_from(Job)) or 0)
        assert after_jobs == before_jobs

        second = client.post(f"/api/sessions/{sid}/abandon", headers=_auth_headers(token))
        assert second.status_code == 409


def test_replace_active_abandon_creates_second_session() -> None:
    with _client(_test_settings(offline_guard=False))[0] as client:
        token = client.app.state.api_token
        first = client.post(
            "/api/sessions",
            headers=_auth_headers(token),
            json={"mode": "conversation"},
        )
        assert first.status_code == 201
        first_id = first.json()["id"]
        second = client.post(
            "/api/sessions",
            headers=_auth_headers(token),
            json={"mode": "baseline", "replace_active": "abandon"},
        )
        assert second.status_code == 201
        second_id = second.json()["id"]
        assert second_id != first_id
        factory: sessionmaker = client.app.state.db
        with factory() as db:
            old = db.get(SessionRow, first_id)
            assert old is not None
            assert old.status == "ended"


def test_abandon_active_practice_marks_run_abandoned() -> None:
    _CONCEPT = "gram.verb.past_simple"
    with _client(_test_settings(offline_guard=False))[0] as client:
        token = client.app.state.api_token
        factory: sessionmaker = client.app.state.db
        run_resp = client.post(
            "/api/v1/practice/runs",
            headers={**_auth_headers(token), "Idempotency-Key": "abandon-practice"},
            json={"concept_id": _CONCEPT},
        )
        assert run_resp.status_code == 201
        session_id = run_resp.json()["session_id"]
        run_id = run_resp.json()["run_id"]
        abandoned = client.post(
            f"/api/sessions/{session_id}/abandon",
            headers=_auth_headers(token),
        )
        assert abandoned.status_code == 200
        with factory() as db:
            run = db.get(PracticeRun, run_id)
            assert run is not None
            assert run.stage == "abandoned"
