from __future__ import annotations

import asyncio
import contextlib
import logging
import multiprocessing
import os
import threading
from multiprocessing.connection import Connection
from typing import Any

from backend.core.errors import ProviderTimeout, ProviderUnavailable
from backend.models_mgr.workers.asr_worker import (
    DEFAULT_WORKER_TARGET,
    dict_to_transcript,
    worker_main,
)
from backend.providers.base import Transcript
from backend.providers.models_config import ProviderRole
from backend.providers.util import run_with_timeout

logger = logging.getLogger(__name__)

_READY_TIMEOUT_S = 120.0
_SHUTDOWN_GRACE_S = 5.0


class AsrWorkerClient:
    """ASR-B provider proxy: torch runs in a spawn subprocess."""

    def __init__(
        self,
        *,
        role_cfg: ProviderRole | None = None,
        model: str | None = None,
        target_spec: str | None = None,
        timeout_s: float = 120.0,
        ready_timeout_s: float = _READY_TIMEOUT_S,
    ) -> None:
        if role_cfg is not None:
            self.name = role_cfg.model
        elif model is not None:
            self.name = model
        else:
            self.name = "wav2vec2-base-960h"
        self._target_spec = target_spec or DEFAULT_WORKER_TARGET
        self._timeout_s = timeout_s
        self._ready_timeout_s = ready_timeout_s
        self._ctx = multiprocessing.get_context("spawn")
        self._process: multiprocessing.Process | None = None
        self._conn: Connection | None = None
        self._io_lock = threading.Lock()
        self._pending_respawn = False
        self._loaded = False

    def pid(self) -> int | None:
        if self._process is not None and self._process.is_alive():
            return self._process.pid
        return None

    def load(self) -> None:
        if self._loaded and self._process is not None and self._process.is_alive():
            return
        self._spawn_worker()
        self._loaded = True

    def unload(self) -> None:
        self._shutdown_worker(wait=True)
        self._loaded = False
        self._pending_respawn = False

    def _spawn_worker(self) -> None:
        self._shutdown_worker(wait=True)
        parent_conn, child_conn = self._ctx.Pipe(duplex=True)
        proc = self._ctx.Process(
            target=worker_main,
            args=(child_conn, self._target_spec),
            name="asr_b_worker",
        )
        proc.start()
        child_conn.close()
        if not parent_conn.poll(self._ready_timeout_s):
            proc.kill()
            proc.join(timeout=_SHUTDOWN_GRACE_S)
            parent_conn.close()
            raise ProviderUnavailable("ASR-B worker failed to become ready (timeout)")
        ready = parent_conn.recv()
        if ready.get("op") == "error":
            proc.join(timeout=_SHUTDOWN_GRACE_S)
            parent_conn.close()
            raise ProviderUnavailable(
                f"ASR-B worker failed to start: {ready.get('message', ready)}"
            )
        if ready.get("op") != "ready":
            proc.kill()
            proc.join(timeout=_SHUTDOWN_GRACE_S)
            parent_conn.close()
            raise ProviderUnavailable(f"unexpected worker ready message: {ready!r}")
        startup_ms = ready.get("startup_ms", 0.0)
        logger.info(
            "ASR-B worker started pid=%s startup_ms=%.1f target=%s",
            proc.pid,
            float(startup_ms),
            self._target_spec,
        )
        if name := ready.get("name"):
            self.name = str(name)
        self._process = proc
        self._conn = parent_conn
        self._pending_respawn = False

    def _shutdown_worker(self, *, wait: bool) -> None:
        conn = self._conn
        proc = self._process
        if conn is not None and proc is not None and proc.is_alive():
            try:
                conn.send({"op": "shutdown"})
                if wait and conn.poll(_SHUTDOWN_GRACE_S):
                    _ = conn.recv()
            except (BrokenPipeError, EOFError, OSError, ValueError):
                pass
        if conn is not None:
            with contextlib.suppress(OSError):
                conn.close()
        self._conn = None
        if proc is not None:
            if proc.is_alive():
                proc.terminate()
            if wait:
                proc.join(timeout=_SHUTDOWN_GRACE_S)
                if proc.is_alive():
                    proc.kill()
                    proc.join(timeout=_SHUTDOWN_GRACE_S)
            self._process = None

    def _rpc(self, msg: dict[str, Any]) -> dict[str, object]:
        with self._io_lock:
            if self._process is None or not self._process.is_alive():
                if self._pending_respawn:
                    self._spawn_worker()
                else:
                    if self._process is not None:
                        self._mark_dead()
                    raise ProviderUnavailable("ASR-B worker is not running")
            elif self._pending_respawn:
                self._spawn_worker()
            conn = self._conn
            assert conn is not None
            try:
                conn.send(msg)
            except (BrokenPipeError, EOFError, OSError) as exc:
                self._mark_dead()
                raise ProviderUnavailable("ASR-B worker connection broken") from exc
            if not conn.poll(self._timeout_s):
                self._mark_dead()
                self._shutdown_worker(wait=True)
                raise ProviderTimeout(
                    f"ASR-B worker timed out after {self._timeout_s}s",
                )
            try:
                return conn.recv()
            except (EOFError, OSError) as exc:
                self._mark_dead()
                raise ProviderUnavailable("ASR-B worker died during request") from exc

    def _mark_dead(self) -> None:
        self._pending_respawn = True
        self._shutdown_worker(wait=True)

    def _transcribe_sync(self, pcm16: bytes, sr: int) -> Transcript:
        resp = self._rpc({"op": "transcribe", "pcm16": pcm16, "sr": sr})
        if resp.get("op") == "error":
            raise ProviderUnavailable(
                f"ASR-B worker error: {resp.get('message', resp)}",
            )
        if resp.get("op") != "transcript":
            raise ProviderUnavailable(f"unexpected worker response: {resp!r}")
        return dict_to_transcript(resp)

    def ping_offline_guard(self) -> bool:
        resp = self._rpc({"op": "ping_guard"})
        return bool(resp.get("offline_guard"))

    async def transcribe(
        self,
        pcm16: bytes,
        sr: int = 16_000,
        *,
        hints: list[str] | None = None,
    ) -> Transcript:
        _ = hints
        if not self._loaded:
            raise ProviderUnavailable("ASR-B worker not loaded; call load() first")

        async def _run() -> Transcript:
            return await asyncio.to_thread(self._transcribe_sync, pcm16, sr)

        return await run_with_timeout(_run(), self._timeout_s, label="ASR-B worker")


def process_alive(pid: int) -> bool:
    try:
        os.kill(pid, 0)
    except ProcessLookupError:
        return False
    except PermissionError:
        return True
    return True
