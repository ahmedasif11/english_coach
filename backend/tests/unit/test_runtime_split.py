from __future__ import annotations

import os
import subprocess
import sys
import threading
import time
from pathlib import Path

import pytest
from alembic import command
from alembic.config import Config
from fastapi.testclient import TestClient
from sqlalchemy.orm import sessionmaker

from backend.api.live_slot import acquire_live_slot_sync, release_live_slot_sync
from backend.core.config import Settings, load_settings
from backend.jobs.runner import JobRunner
from backend.main import create_app
from backend.storage.db import (
    alembic_sqlalchemy_url,
    create_engine_for_settings,
    run_migrations,
    schema_at_head,
)
from backend.tests.conftest import schema_database_url
from backend.tests.unit.test_api_rest import _API_BASE, _auth_headers, _test_settings
from backend.tests.unit.test_api_ws import (
    _install_fake_factory,
    _recv_json,
    _voice_settings,
    _ws_headers,
    _ws_subprotocols,
)

_REPO = Path(__file__).resolve().parents[3]


@pytest.fixture
def session_factory() -> sessionmaker:
    settings = load_settings()
    run_migrations(settings)
    engine = create_engine_for_settings(settings)
    factory = sessionmaker(bind=engine, autoflush=False, autocommit=False)
    yield factory
    engine.dispose()


def _create_session(client: TestClient, token: str) -> int:
    resp = client.post(
        "/api/sessions",
        headers=_auth_headers(token),
        json={"mode": "conversation"},
    )
    assert resp.status_code == 201
    return int(resp.json()["id"])


def test_skip_locked_claim_two_runners(session_factory: sessionmaker) -> None:
    import json

    from backend.storage.models import Job

    runner_a = JobRunner(session_factory)
    runner_b = JobRunner(session_factory)
    now = "2026-06-01T12:00:00Z"
    with session_factory() as db:
        db.add(
            Job(
                type="work",
                payload_json=json.dumps({"n": 1}),
                status="queued",
                attempts=0,
                created_at=now,
            )
        )
        db.add(
            Job(
                type="work",
                payload_json=json.dumps({"n": 2}),
                status="queued",
                attempts=0,
                created_at=now,
            )
        )
        db.commit()

    first = runner_a._claim_next()
    second = runner_b._claim_next()
    assert first is not None
    assert second is not None
    assert first[0] != second[0]

    third = runner_b._claim_next()
    assert third is None


def test_two_users_both_hold_live_lock(tmp_path: Path) -> None:
    from sqlalchemy import text

    settings = _voice_settings(tmp_path)
    with TestClient(create_app(settings), base_url=_API_BASE) as client:
        engine = client.app.state.db_engine
        factory = client.app.state.db
        now = "2026-06-01T12:00:00Z"
        with factory() as db:
            uid_a = int(
                db.execute(
                    text('INSERT INTO "user" (created_at) VALUES (:ts) RETURNING id'),
                    {"ts": now},
                ).scalar_one()
            )
            uid_b = int(
                db.execute(
                    text('INSERT INTO "user" (created_at) VALUES (:ts) RETURNING id'),
                    {"ts": now},
                ).scalar_one()
            )
            sid_a = int(
                db.execute(
                    text(
                        'INSERT INTO session (user_id, mode, status, started_at) '
                        "VALUES (:u, 'conversation', 'active', :ts) RETURNING id"
                    ),
                    {"u": uid_a, "ts": now},
                ).scalar_one()
            )
            sid_b = int(
                db.execute(
                    text(
                        'INSERT INTO session (user_id, mode, status, started_at) '
                        "VALUES (:u, 'conversation', 'active', :ts) RETURNING id"
                    ),
                    {"u": uid_b, "ts": now},
                ).scalar_one()
            )
            db.commit()
        conn_a = acquire_live_slot_sync(
            engine,
            user_id=uid_a,
            session_id=sid_a,
            acquired_at=now,
        )
        conn_b = acquire_live_slot_sync(
            engine,
            user_id=uid_b,
            session_id=sid_b,
            acquired_at=now,
        )
        assert conn_a is not None
        assert conn_b is not None
        release_live_slot_sync(conn_a, user_id=uid_a)
        release_live_slot_sync(conn_b, user_id=uid_b)


def test_same_user_second_socket_session_busy(tmp_path: Path) -> None:
    settings = _voice_settings(tmp_path)
    app = create_app(settings)
    token = app.state.api_token
    with TestClient(app, base_url=_API_BASE) as client:
        _install_fake_factory(client.app, tmp_path=tmp_path)
        sid = _create_session(client, token)
        with client.websocket_connect(
            f"/ws/session/{sid}",
            headers=_ws_headers(),
            subprotocols=_ws_subprotocols(token),
        ) as ws1:
            _recv_json(ws1)
            with client.websocket_connect(
                f"/ws/session/{sid}",
                headers=_ws_headers(),
                subprotocols=_ws_subprotocols(token),
            ) as ws2:
                err = _recv_json(ws2)
                assert err["code"] == "SESSION_BUSY"


def test_hosted_ready_requires_migrations(
    tmp_path: Path,
    _isolated_postgres_schema: str,
) -> None:
    url = schema_database_url(_isolated_postgres_schema)
    cfg = Config(str(_REPO / "alembic.ini"))
    cfg.set_main_option("sqlalchemy.url", alembic_sqlalchemy_url(url))
    command.upgrade(cfg, "004")
    settings = Settings(
        profile="hosted",
        host="127.0.0.1",
        data_dir=tmp_path,
        offline_guard=False,
        database_url=url,
        auth_secret="hosted-test-secret-value",
        google_client_id="hosted-test-google-client",
        cors_origins=("http://127.0.0.1:8765",),
        embed_worker=False,
    )
    assert schema_at_head(settings) is False
    app = create_app(settings)
    with TestClient(app, base_url=_API_BASE) as client:
        assert client.get("/api/health").status_code == 200
        ready = client.get("/api/health/ready")
        assert ready.status_code == 503
        assert ready.json()["ready"] is False
        assert ready.json()["reason"] == "migrations"
    run_migrations(settings)
    assert schema_at_head(settings) is True
    app2 = create_app(settings)
    with TestClient(app2, base_url=_API_BASE) as client2:
        ok = client2.get("/api/health/ready")
        assert ok.status_code == 200
        assert ok.json()["ready"] is True


def test_idempotency_replay_across_two_engines(tmp_path: Path) -> None:
    settings = _test_settings(offline_guard=False, data_dir=tmp_path)
    app_a = create_app(settings)
    token = app_a.state.api_token
    headers = {**_auth_headers(token), "Idempotency-Key": "cross-proc"}
    body = {"mode": "conversation", "scenario": "cafe"}
    with TestClient(app_a, base_url=_API_BASE) as client_a:
        first = client_a.post("/api/v1/sessions", headers=headers, json=body)
        assert first.status_code == 201
        first_body = first.json()

    app_b = create_app(settings)
    app_b.state.api_token = token
    with TestClient(app_b, base_url=_API_BASE) as client_b:
        second = client_b.post("/api/v1/sessions", headers=headers, json=body)
        assert second.status_code == 201
        assert second.json() == first_body
        listed = client_b.get("/api/v1/sessions", headers=_auth_headers(token))
        assert len(listed.json()["sessions"]) == 1


def test_embed_worker_false_does_not_run_jobs(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("ENGLISH_COACH_EMBED_WORKER", "false")
    settings = load_settings().model_copy(update={"data_dir": tmp_path, "offline_guard": False})
    assert settings.embed_worker is False
    app = create_app(settings)
    done = threading.Event()

    async def handler(_ctx: object) -> None:
        done.set()

    with TestClient(app, base_url=_API_BASE) as client:
        runner: JobRunner = client.app.state.job_runner
        runner.register("noop", handler)  # type: ignore[arg-type]
        runner.enqueue("noop", {})
        time.sleep(0.3)
        assert not done.is_set()
        assert runner._worker_task is None


def test_worker_exits_when_schema_behind(
    tmp_path: Path,
    _isolated_postgres_schema: str,
) -> None:
    url = schema_database_url(_isolated_postgres_schema)
    cfg = Config(str(_REPO / "alembic.ini"))
    cfg.set_main_option("sqlalchemy.url", alembic_sqlalchemy_url(url))
    command.upgrade(cfg, "004")
    env = {
        **os.environ,
        "ENGLISH_COACH_DATABASE_URL": url,
        "ENGLISH_COACH_DATA_DIR": str(tmp_path),
        "ENGLISH_COACH_EMBED_WORKER": "false",
    }
    proc = subprocess.run(
        [sys.executable, "-m", "backend.worker"],
        capture_output=True,
        text=True,
        env=env,
        cwd=str(_REPO),
        timeout=30,
    )
    assert proc.returncode == 1
    assert "migrations" in proc.stderr


def test_v1_health_ready_no_token() -> None:
    with TestClient(create_app(_test_settings(offline_guard=False)), base_url=_API_BASE) as client:
        resp = client.get("/api/v1/health/ready")
        assert resp.status_code == 200
        assert resp.json()["ready"] is True