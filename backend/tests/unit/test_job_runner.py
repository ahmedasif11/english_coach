from __future__ import annotations

import asyncio
import time
from datetime import UTC, datetime
from typing import Any

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session, sessionmaker

from backend.app.core.clock import FixedClock
from backend.app.core.config import load_settings
from backend.app.core.errors import CoachError, NotFound
from backend.app.jobs.analyze import ANALYZE_STAGE_ORDER, AnalyzeDeps, build_analyze_handler
from backend.app.jobs.runner import MAX_ATTEMPTS, JobContext, JobRunner
from backend.app.main import create_app
from backend.app.storage.db import create_engine_for_path, database_path, run_migrations
from backend.app.storage.models import Session as SessionRow
from backend.tests.unit.test_divergence_gate import _manager_no_asr_b


@pytest.fixture
def session_factory() -> sessionmaker[Session]:
    settings = load_settings()
    run_migrations(settings)
    engine = create_engine_for_path(database_path(settings))
    factory = sessionmaker(bind=engine, autoflush=False, autocommit=False)
    yield factory
    engine.dispose()


async def _wait_until(predicate, *, timeout: float = 5.0) -> None:
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        if predicate():
            return
        await asyncio.sleep(0.02)
    raise AssertionError("condition not met before timeout")


def test_enqueue_unknown_type_raises(session_factory: sessionmaker[Session]) -> None:
    runner = JobRunner(session_factory)
    runner.register("known", lambda _ctx: asyncio.sleep(0))
    with pytest.raises(ValueError, match="unknown job type"):
        runner.enqueue("missing", {})


def test_enqueue_to_done(session_factory: sessionmaker[Session]) -> None:
    done = asyncio.Event()

    async def handler(_ctx: JobContext) -> None:
        done.set()

    async def _run() -> None:
        runner = JobRunner(session_factory)
        runner.register("echo", handler)
        await runner.start()
        job_id = runner.enqueue("echo", {"n": 1})
        await asyncio.wait_for(done.wait(), timeout=5.0)
        await runner.stop()
        view = runner.get(job_id)
        assert view.status == "done"
        assert view.attempts == 1
        assert view.finished_at is not None

    asyncio.run(_run())


def test_fifo_one_at_a_time(session_factory: sessionmaker[Session]) -> None:
    order: list[int] = []
    gate = asyncio.Event()
    started_first = asyncio.Event()

    async def handler(ctx: JobContext) -> None:
        order.append(ctx.job_id)
        if len(order) == 1:
            started_first.set()
            await gate.wait()
        gate.set()

    async def _run() -> None:
        runner = JobRunner(session_factory)
        runner.register("seq", handler)
        await runner.start()
        id_a = runner.enqueue("seq", {})
        id_b = runner.enqueue("seq", {})
        assert id_a < id_b
        await asyncio.wait_for(started_first.wait(), timeout=5.0)
        assert order == [id_a]
        gate.set()
        await _wait_until(lambda: runner.get(id_b).status == "done")
        await runner.stop()
        assert order == [id_a, id_b]

    asyncio.run(_run())


def test_retryable_failure_then_success(session_factory: sessionmaker[Session]) -> None:
    calls = {"n": 0}

    async def handler(_ctx: JobContext) -> None:
        calls["n"] += 1
        if calls["n"] < 2:
            raise TimeoutError("transient")

    async def _run() -> None:
        runner = JobRunner(session_factory)
        runner.register("flaky", handler)
        await runner.start()
        job_id = runner.enqueue("flaky", {})
        await _wait_until(lambda: runner.get(job_id).status == "done")
        await runner.stop()
        view = runner.get(job_id)
        assert view.status == "done"
        assert view.attempts == 2

    asyncio.run(_run())


def test_three_failures_then_failed(session_factory: sessionmaker[Session]) -> None:
    async def handler(_ctx: JobContext) -> None:
        raise RuntimeError("always fails")

    async def _run() -> None:
        runner = JobRunner(session_factory)
        runner.register("bad", handler)
        await runner.start()
        job_id = runner.enqueue("bad", {})
        await _wait_until(lambda: runner.get(job_id).status == "failed")
        await runner.stop()
        view = runner.get(job_id)
        assert view.status == "failed"
        assert view.attempts == MAX_ATTEMPTS

    asyncio.run(_run())


def test_non_retryable_fails_after_one_attempt(session_factory: sessionmaker[Session]) -> None:
    async def handler(_ctx: JobContext) -> None:
        raise NotFound("nope")

    async def _run() -> None:
        runner = JobRunner(session_factory)
        runner.register("strict", handler)
        await runner.start()
        job_id = runner.enqueue("strict", {})
        await _wait_until(lambda: runner.get(job_id).status == "failed")
        await runner.stop()
        view = runner.get(job_id)
        assert view.status == "failed"
        assert view.attempts == 1
        assert view.error == "nope"

    asyncio.run(_run())


class _FailOnce(CoachError):
    retryable = True
    code = "FAIL_ONCE"


def test_coach_error_retryable(session_factory: sessionmaker[Session]) -> None:
    calls = {"n": 0}

    async def handler(_ctx: JobContext) -> None:
        calls["n"] += 1
        if calls["n"] == 1:
            raise _FailOnce("retry me")

    async def _run() -> None:
        runner = JobRunner(session_factory)
        runner.register("coach", handler)
        await runner.start()
        job_id = runner.enqueue("coach", {})
        await _wait_until(lambda: runner.get(job_id).status == "done")
        await runner.stop()
        assert runner.get(job_id).attempts == 2

    asyncio.run(_run())


def test_crash_resume_skips_checkpointed_stages(session_factory: sessionmaker[Session]) -> None:
    reached = asyncio.Event()
    ran: list[str] = []

    async def staging(ctx: JobContext) -> None:
        stages = ctx.payload.get("stages", {})
        if not (isinstance(stages.get("1"), dict) and stages["1"].get("done")):
            ran.append("1")
            await ctx.checkpoint("1", {})
            reached.set()
            while not ctx.is_stopping():
                await asyncio.sleep(0.01)
            return
        if not (isinstance(stages.get("2"), dict) and stages["2"].get("done")):
            ran.append("2")
            await ctx.checkpoint("2", {})

    async def _run() -> None:
        runner = JobRunner(session_factory)
        runner.register("stagey", staging)
        await runner.start()
        job_id = runner.enqueue("stagey", {"session_id": 1, "stages": {}, "progress": 0.0})
        await asyncio.wait_for(reached.wait(), timeout=5.0)
        await runner.stop()
        assert runner.get(job_id).status == "running"
        assert "1" in runner.get(job_id).payload["stages"]

        runner2 = JobRunner(session_factory)
        runner2.register("stagey", staging)
        await runner2.start()
        await _wait_until(lambda: runner2.get(job_id).status == "done")
        await runner2.stop()
        assert ran == ["1", "2"]

    asyncio.run(_run())


def test_recovery_marks_attempts_ge_three_as_failed(session_factory: sessionmaker[Session]) -> None:
    from backend.app.storage.models import Job

    fixed = FixedClock(datetime(2026, 6, 1, 12, 0, 0, tzinfo=UTC))
    with session_factory() as db:
        row = Job(
            type="orphan",
            payload_json="{}",
            status="running",
            attempts=MAX_ATTEMPTS,
            created_at=fixed.now().isoformat().replace("+00:00", "Z"),
            started_at=fixed.now().isoformat().replace("+00:00", "Z"),
        )
        db.add(row)
        db.commit()
        job_id = row.id

    async def _run() -> None:
        runner = JobRunner(session_factory, clock=fixed)
        runner.register("orphan", lambda _c: asyncio.sleep(0))
        await runner.start()
        await runner.stop()
        view = runner.get(job_id)
        assert view.status == "failed"
        assert view.error == "interrupted"

    asyncio.run(_run())


def test_cancel_queued(session_factory: sessionmaker[Session]) -> None:
    async def _run() -> None:
        runner = JobRunner(session_factory)
        runner.register("slow", lambda _c: asyncio.sleep(10))
        await runner.start()
        job_id = runner.enqueue("slow", {})
        runner.cancel(job_id)
        await _wait_until(lambda: runner.get(job_id).status == "cancelled")
        await runner.stop()

    asyncio.run(_run())


def test_cancel_running_between_stages(session_factory: sessionmaker[Session]) -> None:
    entered = asyncio.Event()

    async def staging(ctx: JobContext) -> None:
        await ctx.checkpoint("1", {})
        entered.set()
        while not ctx.is_cancelled():
            await asyncio.sleep(0.01)

    async def _run() -> None:
        runner = JobRunner(session_factory)
        runner.register("stagey", staging)
        await runner.start()
        job_id = runner.enqueue("stagey", {"stages": {}})
        await asyncio.wait_for(entered.wait(), timeout=5.0)
        runner.cancel(job_id)
        await _wait_until(lambda: runner.get(job_id).status == "cancelled")
        await runner.stop()

    asyncio.run(_run())


def test_analyze_session_no_stage_nine(session_factory: sessionmaker[Session]) -> None:
    settings = load_settings()
    with session_factory() as db:
        row = SessionRow(mode="conversation", status="analyzing")
        db.add(row)
        db.commit()
        session_id = row.id

    from backend.app.analysis.grammar import (
        load_gec_prompts,
        load_grammar_map,
        load_grammar_runtime,
    )

    deps = AnalyzeDeps(
        session_factory=session_factory,
        model_manager=_manager_no_asr_b(),
        data_dir=settings.data_dir,
        asr_conf_floor=settings.asr_conf_floor,
        gec_prompts=load_gec_prompts(),
        grammar_map=load_grammar_map(),
        grammar=settings.grammar,
        grammar_runtime=load_grammar_runtime(grammar_seeds=settings.grammar.seeds),
    )

    async def _run() -> None:
        runner = JobRunner(session_factory)
        runner.register("analyze_session", build_analyze_handler(deps))
        await runner.start()
        payload = {"session_id": session_id, "stages": {}, "progress": 0.0}
        job_id = runner.enqueue("analyze_session", payload)
        await _wait_until(lambda: runner.get(job_id).status == "done")
        await runner.stop()
        payload = runner.get(job_id).payload
        assert "9" not in payload.get("stages", {})
        assert set(payload["stages"].keys()) == set(ANALYZE_STAGE_ORDER)
        assert runner.get(job_id).payload.get("progress") == 1.0
        stage3 = payload["stages"]["3"]["result"]
        assert "raw_total" in stage3 and "kept_total" in stage3

    asyncio.run(_run())


def test_worker_stop_wakeup_not_lost_during_empty_claim(
    session_factory: sessionmaker[Session],
) -> None:
    async def _run() -> None:
        runner = JobRunner(session_factory)
        async def noop(_ctx: JobContext) -> None:
            pass

        runner.register("noop", noop)
        await runner.start()

        def claim_sets_stop_during_empty() -> None:
            time.sleep(0.1)
            runner._stopping = True
            runner._wake.set()
            return None

        runner._claim_next = claim_sets_stop_during_empty  # type: ignore[method-assign]
        runner._wake.set()
        assert runner._worker_task is not None
        await asyncio.wait_for(runner._worker_task, timeout=2.0)
        assert runner._worker_task.done()

    asyncio.run(_run())


def test_worker_enqueue_wakeup_not_lost_during_empty_claim(
    session_factory: sessionmaker[Session],
) -> None:
    done = asyncio.Event()

    async def handler(_ctx: JobContext) -> None:
        done.set()

    async def _run() -> None:
        runner = JobRunner(session_factory)
        runner.register("noop", handler)
        await runner.start()

        original_claim = runner._claim_next

        def claim_enqueues_during_empty() -> tuple[int, str, dict[str, Any], int] | None:
            time.sleep(0.1)
            runner.enqueue("noop", {})
            runner._claim_next = original_claim
            return None

        runner._claim_next = claim_enqueues_during_empty  # type: ignore[method-assign]
        runner._wake.set()
        await asyncio.wait_for(done.wait(), timeout=2.0)
        await asyncio.wait_for(runner.stop(), timeout=2.0)

    asyncio.run(_run())


def test_cancel_then_raise_marks_cancelled_not_retry(
    session_factory: sessionmaker[Session],
) -> None:
    entered = asyncio.Event()

    async def handler(ctx: JobContext) -> None:
        entered.set()
        while not ctx.is_cancelled():
            await asyncio.sleep(0.01)
        raise RuntimeError("after cancel")

    async def _run() -> None:
        runner = JobRunner(session_factory)
        runner.register("fragile", handler)
        await runner.start()
        job_id = runner.enqueue("fragile", {})
        await asyncio.wait_for(entered.wait(), timeout=2.0)
        runner.cancel(job_id)
        await _wait_until(lambda: runner.get(job_id).status == "cancelled", timeout=2.0)
        await runner.stop()
        view = runner.get(job_id)
        assert view.status == "cancelled"
        assert view.attempts == 1

    asyncio.run(_run())


def test_lifespan_db_and_job_runner() -> None:
    settings = load_settings().model_copy(update={"offline_guard": False})
    app = create_app(settings)
    with TestClient(app, base_url="http://127.0.0.1:8765") as client:
        assert client.app.state.db is not None
        assert client.app.state.job_runner is not None
        resp = client.get("/api/health")
        assert resp.status_code == 200
    assert app.state.job_runner is not None
