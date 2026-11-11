from __future__ import annotations

import importlib
import logging
import time
from collections.abc import Callable
from multiprocessing.connection import Connection
from typing import Any

from backend.app.providers.base import Transcript, Word

logger = logging.getLogger(__name__)

DEFAULT_WORKER_TARGET = "backend.app.models_mgr.workers.asr_worker:wav2vec2_worker_target"


def resolve_target(spec: str) -> Callable[[], Any]:
    module_path, sep, attr = spec.partition(":")
    if not sep or not attr:
        msg = f"worker target must be 'module:factory', got {spec!r}"
        raise ValueError(msg)
    mod = importlib.import_module(module_path)
    target = getattr(mod, attr)
    if not callable(target):
        msg = f"worker target {spec!r} is not callable"
        raise TypeError(msg)
    return target


def wav2vec2_worker_target() -> Any:
    from backend.app.providers.asr_wav2vec2 import Wav2Vec2AsrProvider

    return Wav2Vec2AsrProvider()


def _transcript_to_dict(tr: Transcript) -> dict[str, object]:
    return {
        "text": tr.text,
        "words": [
            {
                "text": w.text,
                "start_ms": w.start_ms,
                "end_ms": w.end_ms,
                "conf": w.conf,
            }
            for w in tr.words
        ],
        "avg_conf": tr.avg_conf,
        "model": tr.model,
        "verbatim": tr.verbatim,
    }


def _dict_to_transcript(data: dict[str, object]) -> Transcript:
    words_raw = data.get("words") or []
    words = [
        Word(
            text=str(w["text"]),
            start_ms=int(w["start_ms"]),
            end_ms=int(w["end_ms"]),
            conf=float(w["conf"]),
        )
        for w in words_raw  # type: ignore[union-attr]
    ]
    return Transcript(
        text=str(data["text"]),
        words=words,
        avg_conf=float(data["avg_conf"]),
        model=str(data["model"]),
        verbatim=bool(data["verbatim"]),
    )


def _transcribe_provider(provider: Any, pcm16: bytes, sr: int) -> Transcript:
    if hasattr(provider, "transcribe_pcm"):
        return provider.transcribe_pcm(pcm16, sr)
    transcribe_sync = getattr(provider, "_transcribe_sync", None)
    if callable(transcribe_sync):
        return transcribe_sync(pcm16, sr)
    msg = f"worker target provider {type(provider)!r} has no transcribe_pcm or _transcribe_sync"
    raise RuntimeError(msg)


def worker_main(conn: Connection, target_spec: str) -> None:
    from backend.app.core.offline import install_offline_guard, offline_guard_active

    install_offline_guard()
    t0 = time.monotonic()
    try:
        provider = resolve_target(target_spec)()
        provider.load()
    except Exception as exc:
        conn.send({"op": "error", "message": str(exc), "type": type(exc).__name__})
        conn.close()
        return

    startup_ms = (time.monotonic() - t0) * 1000.0
    logger.info("asr_b worker ready in %.1f ms (target=%s)", startup_ms, target_spec)
    conn.send(
        {
            "op": "ready",
            "startup_ms": startup_ms,
            "offline_guard": offline_guard_active(),
            "name": getattr(provider, "name", "asr_b"),
        }
    )

    try:
        while True:
            if not conn.poll(timeout=3600.0):
                continue
            msg = conn.recv()
            op = msg.get("op")
            if op == "shutdown":
                break
            if op == "ping_guard":
                conn.send({"op": "pong", "offline_guard": offline_guard_active()})
                continue
            if op == "transcribe":
                pcm16 = msg["pcm16"]
                sr = int(msg.get("sr", 16_000))
                try:
                    tr = _transcribe_provider(provider, pcm16, sr)
                    payload = _transcript_to_dict(tr)
                    conn.send({"op": "transcript", **payload})
                except Exception as exc:
                    conn.send(
                        {
                            "op": "error",
                            "type": type(exc).__name__,
                            "message": str(exc),
                        }
                    )
                continue
            conn.send({"op": "error", "message": f"unknown op {op!r}"})
    except (EOFError, OSError, KeyboardInterrupt):
        pass
    finally:
        unload = getattr(provider, "unload", None)
        if callable(unload):
            unload()
        conn.close()


def dict_to_transcript(data: dict[str, object]) -> Transcript:
    return _dict_to_transcript(data)
