from __future__ import annotations

import asyncio
import os
from collections.abc import Awaitable, Callable, Coroutine
from pathlib import Path

from backend.core.errors import ProviderTimeout

_MODELS_DIR_ENV = "ENGLISH_COACH_MODELS_DIR"
_MODELS_CONFIG_ENV = "ENGLISH_COACH_MODELS_CONFIG"
_REPO_ROOT = Path(__file__).resolve().parents[2]


def resolve_models_root(*, data_dir: Path | None = None) -> Path:
    """Configurable model asset root (never the repo)."""
    if data_dir is not None:
        return data_dir.expanduser() / "models"
    override = os.environ.get(_MODELS_DIR_ENV)
    if override:
        return Path(override).expanduser()
    from backend.core.config import load_settings

    return load_settings().data_dir / "models"


def models_yaml_path() -> Path:
    override = os.environ.get(_MODELS_CONFIG_ENV)
    if not override:
        return _REPO_ROOT / "config" / "models.yaml"
    path = Path(override).expanduser()
    if not path.is_absolute():
        return (_REPO_ROOT / path).resolve()
    return path.resolve()


def pcm16_to_float32(pcm16: bytes) -> tuple[object, int]:
    """Return (float32 ndarray, num_samples). Lazy-imports numpy."""
    if len(pcm16) % 2 != 0:
        msg = "pcm16 length must be even"
        raise ValueError(msg)
    import numpy as np

    samples = np.frombuffer(pcm16, dtype=np.int16).astype(np.float32) / 32768.0
    return samples, len(samples)


def pcm16_duration_ms(pcm16: bytes, sr: int) -> int:
    n_samples = len(pcm16) // 2
    if sr <= 0:
        return 0
    return int(1000.0 * n_samples / sr)


def float32_to_pcm16_bytes(samples: object) -> bytes:
    import numpy as np

    arr = np.asarray(samples, dtype=np.float32)
    clipped = np.clip(arr, -1.0, 1.0)
    return (clipped * 32767.0).astype(np.int16).tobytes()


async def run_with_timeout[T](
    coro: Coroutine[object, object, T] | Awaitable[T],
    timeout_s: float,
    *,
    label: str,
) -> T:
    try:
        return await asyncio.wait_for(coro, timeout=timeout_s)
    except TimeoutError as exc:
        raise ProviderTimeout(f"{label} timed out after {timeout_s}s") from exc


async def thread_with_timeout[T](
    fn: Callable[[], T],
    timeout_s: float,
    *,
    label: str,
) -> T:
    return await run_with_timeout(asyncio.to_thread(fn), timeout_s, label=label)
