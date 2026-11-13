from __future__ import annotations

import asyncio
import json
import time

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.orm import Session, sessionmaker

from backend.app.core.config import load_settings
from backend.app.jobs.analyze import AnalyzeDeps, build_analyze_handler
from backend.app.jobs.runner import JobRunner
from backend.app.main import create_app
from backend.app.storage.models import Observation
from backend.app.storage.models import Session as SessionRow
from backend.tests.unit.test_api_rest import _auth_headers
from backend.tests.unit.test_divergence_gate import _default_grammar_deps
from backend.tests.unit.test_grammar_stages import (
    GecScriptedLLM,
    _add_turn,
    _enqueue_analyze,
    _manager_with_gec_llm,
)


class ReviewCapableGecLLM(GecScriptedLLM):
    async def chat(self, messages, *, schema=None, stream=False, options=None):
        text = messages[0].content if messages else ""
        if "FACTS:" in text and "summary" in (schema or {}).get("properties", {}):
            return json.dumps({"summary": "You did well on verb tense today."})
        return await super().chat(messages, schema=schema, stream=stream, options=options)


@pytest.fixture
def session_factory() -> sessionmaker[Session]:
    settings = load_settings()
    from backend.app.storage.db import create_engine_for_path, database_path, run_migrations

    run_migrations(settings)
    engine = create_engine_for_path(database_path(settings))
    factory = sessionmaker(bind=engine, autoflush=False, autocommit=False)
    yield factory
    engine.dispose()


async def _wait_until(predicate, *, timeout: float = 30.0) -> None:
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        if predicate():
            return
        await asyncio.sleep(0.02)
    raise AssertionError("timeout")


def test_analyze_job_review_e2e(session_factory: sessionmaker[Session]) -> None:
    settings = load_settings()
    words = json.dumps(
        [
            {"w": "yesterday", "start_ms": 0, "end_ms": 200, "conf": 0.9},
            {"w": "i", "start_ms": 200, "end_ms": 300, "conf": 0.9},
            {"w": "go", "start_ms": 300, "end_ms": 400, "conf": 0.9},
            {"w": "home", "start_ms": 400, "end_ms": 600, "conf": 0.9},
        ]
    )
    session_id, _ = _add_turn(session_factory, text="Yesterday I go home.", words_json=words)
    llm = ReviewCapableGecLLM()
    deps = AnalyzeDeps(
        session_factory=session_factory,
        model_manager=_manager_with_gec_llm(llm),
        data_dir=settings.data_dir,
        **_default_grammar_deps(settings, session_factory=session_factory),
    )

    async def _run() -> None:
        runner = JobRunner(session_factory)
        runner.register("analyze_session", build_analyze_handler(deps))
        await runner.start()
        job_id = _enqueue_analyze(runner, session_id)
        await _wait_until(lambda: runner.get(job_id).status == "done")
        await runner.stop()

    asyncio.run(_run())

    with session_factory() as db:
        sess = db.get(SessionRow, session_id)
        assert sess is not None
        assert sess.status == "analyzed"
        assert db.scalars(select(Observation)).first() is not None

    app = create_app(settings.model_copy(update={"offline_guard": False}))
    with TestClient(app, base_url="http://127.0.0.1:8765") as client:
        token = client.app.state.api_token
        resp = client.get(f"/api/sessions/{session_id}/review", headers=_auth_headers(token))
        assert resp.status_code == 200
        body = resp.json()
        assert body["content"].get("focus") is not None
