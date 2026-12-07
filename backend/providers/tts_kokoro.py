from __future__ import annotations

import re
from collections.abc import AsyncIterator
from pathlib import Path

from backend.core.errors import ProviderUnavailable
from backend.providers.models_config import ProviderRole
from backend.providers.paths import kokoro_paths
from backend.providers.util import (
    float32_to_pcm16_bytes,
    resolve_models_root,
    thread_with_timeout,
)


class KokoroTtsProvider:
    sample_rate: int = 24_000

    def __init__(
        self,
        *,
        role_cfg: ProviderRole | None = None,
        models_root: Path | None = None,
        timeout_s: float = 120.0,
        default_voice: str | None = None,
    ) -> None:
        self._models_root = models_root or resolve_models_root()
        self._timeout_s = timeout_s
        self._kokoro: object | None = None
        if default_voice is not None:
            self._default_voice = default_voice
        elif role_cfg is not None:
            self._default_voice = str(role_cfg.options.get("voice") or "af_sarah")
        else:
            self._default_voice = "af_sarah"

    def load(self) -> None:
        self._ensure_loaded()

    def unload(self) -> None:
        self._kokoro = None

    def _ensure_loaded(self) -> None:
        if self._kokoro is not None:
            return
        model_path, voices_path = kokoro_paths(self._models_root)
        if not model_path.is_file() or not voices_path.is_file():
            raise ProviderUnavailable(
                f"Kokoro ONNX assets missing (expected {model_path} and {voices_path})"
            )
        try:
            from kokoro_onnx import Kokoro
        except ImportError as exc:
            raise ProviderUnavailable("kokoro-onnx not installed (uv group speech)") from exc

        self._kokoro = Kokoro(str(model_path), str(voices_path))

    def _synth_sentence(self, sentence: str, *, voice: str, speed: float) -> bytes:
        self._ensure_loaded()
        samples, _sr = self._kokoro.create(sentence, voice=voice, speed=speed)  # type: ignore[union-attr]
        return float32_to_pcm16_bytes(samples)

    async def synthesize(
        self,
        text: str,
        *,
        voice: str,
        speed: float = 1.0,
    ) -> AsyncIterator[bytes]:
        sentences = [s.strip() for s in re.split(r"(?<=[.!?])\s+", text) if s.strip()]
        if not sentences:
            sentences = [text.strip() or "."]
        for sentence in sentences:
            pcm = await thread_with_timeout(
                lambda s=sentence: self._synth_sentence(s, voice=voice, speed=speed),
                self._timeout_s,
                label="Kokoro TTS",
            )
            yield pcm
