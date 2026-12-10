from __future__ import annotations

import asyncio
import contextlib
import json
import logging
import threading
from collections.abc import Awaitable, Callable
from pathlib import Path
from typing import Any

from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session, sessionmaker

from backend.core.clock import Clock, SystemClock
from backend.core.errors import CoachError
from backend.storage.local_user import ensure_local_user
from backend.storage.models import Job
from backend.storage.models import Session as SessionRow
from backend.storage.retention import sweep_audio
from backend.storage.temp_audio import SessionAudioCleanup

_LOG = logging.getLogger(__name__)

MAX_ATTEMPTS = 3
_STATUS_QUEUED = "queued"
_STATUS_RUNNING = "running"
_STATUS_DONE = "done"
_STATUS_FAILED = "failed"
_STATUS_CANCELLED = "cancelled"

Handler = Callable[["JobContext"], Awaitable[None]]


class JobView(BaseModel):
    id: int
    type: str
    status: str
    attempts: int
    error: str | None = None
    payload: dict[str, Any] = Field(default_factory=dict)
    created_at: str | None = None
    started_at: str | None = None
    finished_at: str | None = None


class JobContext:
    """Execution context passed to job handlers."""

    def __init__(
        self,
        runner: JobRunner,
        job_id: int,
        job_type: str,
        payload: dict[str, Any],
    ) -> None:
        self._runner = runner
        self.job_id = job_id
        self.type = job_type
        self.payload = payload

    async def checkpoint(self, stage: str, result: dict[str, Any]) -> None:
        await self._runner._checkpoint(self.job_id, stage, result)
        self.payload = await asyncio.to_thread(self._runner._load_payload, self.job_id)

    def is_cancelled(self) -> bool:
        return self._runner._is_cancelled(self.job_id)

    def is_stopping(self) -> bool:
        return self._runner._stopping

    async def progress(self, value: float) -> None:
        await self._runner._update_progress(self.job_id, value)


class JobRunner:
    def __init__(
        self,
        session_factory: sessionmaker[Session],
        *,
        clock: Clock | None = None,
    ) -> None:
        self._session_factory = session_factory
        self._clock = clock or SystemClock()
        self._handlers: dict[str, Handler] = {}
        self._wake = asyncio.Event()
        self._worker_task: asyncio.Task[None] | None = None
        self._cancel_flags: set[int] = set()
        self._stopping = False
        self._payload_lock = threading.Lock()
        self._loop: asyncio.AbstractEventLoop | None = None
        self._retention_task: asyncio.Task[None] | None = None
        self._data_dir: Path | None = None
        self._temp_audio_ttl_s: int | None = None
        self._retention_interval_s: int | None = None
        self._session_audio_cleanup: SessionAudioCleanup | None = None

    def register(self, job_type: str, handler: Handler) -> None:
        self._handlers[job_type] = handler

    def set_session_audio_cleanup(self, cleanup: SessionAudioCleanup | None) -> None:
        self._session_audio_cleanup = cleanup

    def enqueue(self, job_type: str, payload: dict[str, Any]) -> int:
        if job_type not in self._handlers:
            msg = f"unknown job type: {job_type}"
            raise ValueError(msg)
        now = self._iso_now()
        with self._session_factory() as db:
            job_user_id: int | None = None
            if job_type == "analyze_session":
                raw_sid = payload.get("session_id")
                if raw_sid is not None:
                    sess = db.get(SessionRow, int(raw_sid))
                    if sess is not None:
                        job_user_id = int(sess.user_id)
            if job_user_id is None:
                job_user_id = ensure_local_user(db, self._clock)
            row = Job(
                user_id=job_user_id,
                type=job_type,
                payload_json=json.dumps(payload, separators=(",", ":")),
                status=_STATUS_QUEUED,
                attempts=0,
                created_at=now,
            )
            db.add(row)
            db.commit()
            job_id = row.id
        _LOG.info(
            "job enqueued id=%s type=%s status=%s attempt=%s",
            job_id,
            job_type,
            _STATUS_QUEUED,
            0,
        )
        self._signal_wake()
        return job_id

    def get(self, job_id: int, *, user_id: int | None = None) -> JobView:
        with self._session_factory() as db:
            row = db.get(Job, job_id)
            if row is None or (user_id is not None and int(row.user_id) != user_id):
                msg = f"job not found: {job_id}"
                raise KeyError(msg)
            return _row_to_view(row)

    def cancel(self, job_id: int) -> None:
        with self._session_factory() as db:
            row = db.get(Job, job_id)
            if row is None:
                return
            status = row.status
            if status in (_STATUS_DONE, _STATUS_FAILED, _STATUS_CANCELLED):
                return
            if status == _STATUS_QUEUED:
                row.status = _STATUS_CANCELLED
                row.finished_at = self._iso_now()
                db.commit()
                _LOG.info(
                    "job cancelled id=%s type=%s status=%s attempt=%s",
                    job_id,
                    row.type,
                    _STATUS_CANCELLED,
                    row.attempts,
                )
                self._maybe_cleanup_session_audio(row.type or "", _parse_payload(row.payload_json))
                return
            if status == _STATUS_RUNNING:
                self._cancel_flags.add(job_id)

    def _signal_wake(self) -> None:
        loop = self._loop
        if loop is None:
            self._wake.set()
            return
        try:
            running = asyncio.get_running_loop()
        except RuntimeError:
            running = None
        if running is loop:
            self._wake.set()
        else:
            loop.call_soon_threadsafe(self._wake.set)

    async def start(
        self,
        *,
        retention_interval_s: int | None = None,
        data_dir: Path | None = None,
        temp_audio_ttl_s: int | None = None,
    ) -> None:
        self._loop = asyncio.get_running_loop()
        self._stopping = False
        self._retention_interval_s = retention_interval_s
        self._data_dir = data_dir
        self._temp_audio_ttl_s = temp_audio_ttl_s
        await asyncio.to_thread(self._recover_interrupted)
        if self._worker_task is None or self._worker_task.done():
            self._wake.set()
            self._worker_task = asyncio.create_task(self._worker_loop())
        if (
            retention_interval_s is not None
            and data_dir is not None
            and (self._retention_task is None or self._retention_task.done())
        ):
            self._retention_task = asyncio.create_task(self._retention_loop())

    async def stop(self) -> None:
        self._stopping = True
        self._wake.set()
        if self._retention_task is not None:
            self._retention_task.cancel()
            with contextlib.suppress(asyncio.CancelledError):
                await self._retention_task
            self._retention_task = None
        if self._worker_task is not None:
            await self._worker_task
            self._worker_task = None

    def _iso_now(self) -> str:
        return self._clock.now().isoformat().replace("+00:00", "Z")

    def _is_cancelled(self, job_id: int) -> bool:
        return job_id in self._cancel_flags

    async def _checkpoint(self, job_id: int, stage: str, result: dict[str, Any]) -> None:
        await asyncio.to_thread(self._checkpoint_sync, job_id, stage, result)

    def _load_payload(self, job_id: int) -> dict[str, Any]:
        with self._session_factory() as db:
            row = db.get(Job, job_id)
            if row is None:
                return {}
            return _parse_payload(row.payload_json)

    def _checkpoint_sync(self, job_id: int, stage: str, result: dict[str, Any]) -> None:
        with self._payload_lock, self._session_factory() as db:
            row = db.get(Job, job_id)
            if row is None:
                return
            payload = _parse_payload(row.payload_json)
            stages = payload.setdefault("stages", {})
            stages[stage] = {"done": True, "result": result}
            row.payload_json = json.dumps(payload, separators=(",", ":"))
            db.commit()

    async def _update_progress(self, job_id: int, value: float) -> None:
        await asyncio.to_thread(self._update_progress_sync, job_id, value)

    def _update_progress_sync(self, job_id: int, value: float) -> None:
        with self._payload_lock, self._session_factory() as db:
            row = db.get(Job, job_id)
            if row is None:
                return
            payload = _parse_payload(row.payload_json)
            payload["progress"] = value
            row.payload_json = json.dumps(payload, separators=(",", ":"))
            db.commit()

    def _recover_interrupted(self) -> None:
        now = self._iso_now()
        with self._session_factory() as db:
            rows = db.scalars(select(Job).where(Job.status == _STATUS_RUNNING)).all()
            for row in rows:
                if row.attempts >= MAX_ATTEMPTS:
                    row.status = _STATUS_FAILED
                    row.error = "interrupted"
                    row.finished_at = now
                    job_type = row.type or ""
                    payload = _parse_payload(row.payload_json)
                    _LOG.info(
                        "job failed id=%s type=%s status=%s attempt=%s",
                        row.id,
                        job_type,
                        _STATUS_FAILED,
                        row.attempts,
                    )
                    self._maybe_cleanup_session_audio(job_type, payload)
                else:
                    row.status = _STATUS_QUEUED
                    _LOG.info(
                        "job requeued id=%s type=%s status=%s attempt=%s",
                        row.id,
                        row.type,
                        _STATUS_QUEUED,
                        row.attempts,
                    )
            db.commit()
        if rows:
            self._wake.set()

    async def _retention_loop(self) -> None:
        interval = self._retention_interval_s
        data_dir = self._data_dir
        if interval is None or data_dir is None:
            return
        while not self._stopping:
            try:
                await asyncio.sleep(interval)
            except asyncio.CancelledError:
                return
            if self._stopping:
                return
            try:
                if self._temp_audio_ttl_s is not None:
                    await asyncio.to_thread(
                        sweep_audio,
                        self._session_factory,
                        data_dir,
                        self._temp_audio_ttl_s,
                        self._clock.now(),
                        user_id=None,
                    )
            except Exception:
                _LOG.exception("scheduled audio retention sweep failed")

    def _claim_next(self) -> tuple[int, str, dict[str, Any], int] | None:
        with self._session_factory() as db:
            row = db.scalars(
                select(Job)
                .where(Job.status == _STATUS_QUEUED)
                .order_by(Job.id)
                .limit(1)
                .with_for_update(skip_locked=True)
            ).first()
            if row is None:
                return None
            now = self._iso_now()
            row.status = _STATUS_RUNNING
            row.attempts = row.attempts + 1
            row.started_at = now
            row.error = None
            db.commit()
            job_id = row.id
            job_type = row.type or ""
            payload = _parse_payload(row.payload_json)
            attempts = row.attempts
            _LOG.info(
                "job claimed id=%s type=%s status=%s attempt=%s",
                job_id,
                job_type,
                _STATUS_RUNNING,
                attempts,
            )
            return job_id, job_type, payload, attempts

    async def _worker_loop(self) -> None:
        while not self._stopping:
            self._wake.clear()
            claimed = await asyncio.to_thread(self._claim_next)
            if claimed is None:
                await self._wake.wait()
                continue
            await self._run_job(*claimed)
        self._stopping = False

    async def _run_job(
        self,
        job_id: int,
        job_type: str,
        payload: dict[str, Any],
        attempts: int,
    ) -> None:
        try:
            if job_type not in self._handlers:
                await asyncio.to_thread(self._mark_failed, job_id, "unknown handler")
                return
            ctx = JobContext(self, job_id, job_type, payload)
            try:
                await self._handlers[job_type](ctx)
            except Exception as exc:
                if job_id in self._cancel_flags:
                    await asyncio.to_thread(self._mark_cancelled, job_id)
                    return
                if not self._stopping:
                    await asyncio.to_thread(self._handle_failure, job_id, attempts, exc)
                return

            if self._stopping:
                return

            if job_id in self._cancel_flags:
                await asyncio.to_thread(self._mark_cancelled, job_id)
                return

            await asyncio.to_thread(self._mark_done, job_id)
        finally:
            self._cancel_flags.discard(job_id)

    def _handle_failure(self, job_id: int, attempts: int, exc: Exception) -> None:
        err_msg = exc.message if isinstance(exc, CoachError) else str(exc)
        retryable = not (isinstance(exc, CoachError) and not exc.retryable)
        with self._session_factory() as db:
            row = db.get(Job, job_id)
            if row is None:
                return
            row.error = err_msg
            now = self._iso_now()
            terminal_failed = not retryable or attempts >= MAX_ATTEMPTS
            if terminal_failed:
                row.status = _STATUS_FAILED
                row.finished_at = now
                _LOG.info(
                    "job failed id=%s type=%s status=%s attempt=%s",
                    job_id,
                    row.type,
                    _STATUS_FAILED,
                    attempts,
                )
            else:
                row.status = _STATUS_QUEUED
                _LOG.info(
                    "job requeued id=%s type=%s status=%s attempt=%s",
                    job_id,
                    row.type,
                    _STATUS_QUEUED,
                    attempts,
                )
            db.commit()
            if terminal_failed:
                self._maybe_cleanup_session_audio(row.type or "", _parse_payload(row.payload_json))
        if retryable and attempts < MAX_ATTEMPTS:
            self._wake.set()

    def _mark_done(self, job_id: int) -> None:
        with self._session_factory() as db:
            row = db.get(Job, job_id)
            if row is None:
                return
            row.status = _STATUS_DONE
            row.finished_at = self._iso_now()
            row.error = None
            job_type = row.type or ""
            payload = _parse_payload(row.payload_json)
            db.commit()
            _LOG.info(
                "job done id=%s type=%s status=%s attempt=%s",
                job_id,
                job_type,
                _STATUS_DONE,
                row.attempts,
            )
            self._maybe_cleanup_session_audio(job_type, payload)

    def _mark_failed(self, job_id: int, error: str) -> None:
        with self._session_factory() as db:
            row = db.get(Job, job_id)
            if row is None:
                return
            row.status = _STATUS_FAILED
            row.error = error
            row.finished_at = self._iso_now()
            job_type = row.type or ""
            payload = _parse_payload(row.payload_json)
            db.commit()
            self._maybe_cleanup_session_audio(job_type, payload)

    def _mark_cancelled(self, job_id: int) -> None:
        with self._session_factory() as db:
            row = db.get(Job, job_id)
            if row is None:
                return
            row.status = _STATUS_CANCELLED
            row.finished_at = self._iso_now()
            job_type = row.type or ""
            payload = _parse_payload(row.payload_json)
            db.commit()
            _LOG.info(
                "job cancelled id=%s type=%s status=%s attempt=%s",
                job_id,
                job_type,
                _STATUS_CANCELLED,
                row.attempts,
            )
            self._maybe_cleanup_session_audio(job_type, payload)

    def _maybe_cleanup_session_audio(self, job_type: str, payload: dict[str, Any]) -> None:
        if job_type != "analyze_session" or self._session_audio_cleanup is None:
            return
        raw_sid = payload.get("session_id")
        if raw_sid is None:
            return
        try:
            self._session_audio_cleanup(int(raw_sid))
        except Exception:
            _LOG.exception("session temp audio cleanup failed session_id=%s", raw_sid)


def _parse_payload(raw: str | None) -> dict[str, Any]:
    if not raw:
        return {}
    data = json.loads(raw)
    if not isinstance(data, dict):
        return {}
    return data


def _row_to_view(row: Job) -> JobView:
    return JobView(
        id=row.id,
        type=row.type or "",
        status=row.status or "",
        attempts=row.attempts,
        error=row.error,
        payload=_parse_payload(row.payload_json),
        created_at=row.created_at,
        started_at=row.started_at,
        finished_at=row.finished_at,
    )
