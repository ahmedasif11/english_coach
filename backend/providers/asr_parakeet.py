from __future__ import annotations

from pathlib import Path

from backend.core.errors import ProviderUnavailable
from backend.providers.base import Transcript
from backend.providers.models_config import ProviderRole
from backend.providers.paths import pick_onnx, sherpa_asr_dir, tokens_path
from backend.providers.sherpa_words import mean_word_conf, sherpa_result_to_words
from backend.providers.util import (
    pcm16_duration_ms,
    pcm16_to_float32,
    resolve_models_root,
    thread_with_timeout,
)


class ParakeetAsrProvider:
    name = "sherpa-parakeet-tdt-0.6b-v2-int8"

    def __init__(
        self,
        *,
        role_cfg: ProviderRole | None = None,
        model: str | None = None,
        models_root: Path | None = None,
        timeout_s: float = 120.0,
        model_dir: Path | None = None,
    ) -> None:
        self._models_root = models_root or resolve_models_root()
        self._model_dir = model_dir
        self._timeout_s = timeout_s
        self._recognizer: object | None = None
        if role_cfg is not None:
            self.name = role_cfg.model
        elif model is not None:
            self.name = model
        else:
            self.name = ParakeetAsrProvider.name

    def load(self) -> None:
        self._ensure_loaded()

    def unload(self) -> None:
        self._recognizer = None

    def _ensure_loaded(self) -> None:
        if self._recognizer is not None:
            return
        try:
            import sherpa_onnx
        except ImportError as exc:
            raise ProviderUnavailable(
                "sherpa-onnx not installed (install uv group speech)"
            ) from exc

        model_dir = self._model_dir or sherpa_asr_dir(self._models_root, "parakeet")
        if not model_dir.is_dir():
            raise ProviderUnavailable(f"Parakeet model directory missing: {model_dir}")
        try:
            tokens = tokens_path(model_dir)
            encoder = pick_onnx(model_dir, "encoder")
            decoder = pick_onnx(model_dir, "decoder")
            joiner = pick_onnx(model_dir, "joiner")
        except FileNotFoundError as exc:
            raise ProviderUnavailable(str(exc)) from exc

        self._recognizer = sherpa_onnx.OfflineRecognizer.from_transducer(
            tokens=str(tokens),
            encoder=str(encoder),
            decoder=str(decoder),
            joiner=str(joiner),
            num_threads=4,
            provider="cpu",
            model_type="nemo_transducer",
        )

    def _transcribe_sync(self, pcm16: bytes, sr: int) -> Transcript:
        self._ensure_loaded()
        import numpy as np

        audio, _n = pcm16_to_float32(pcm16)
        audio_arr = np.asarray(audio, dtype=np.float32)
        duration_ms = pcm16_duration_ms(pcm16, sr)
        stream = self._recognizer.create_stream()  # type: ignore[union-attr]
        stream.accept_waveform(sr, audio_arr)
        self._recognizer.decode_stream(stream)  # type: ignore[union-attr]
        result = stream.result
        text = str(result.text or "").strip()
        words = sherpa_result_to_words(result, duration_ms=duration_ms)
        avg_conf = mean_word_conf(words)
        return Transcript(
            text=text,
            words=words,
            avg_conf=avg_conf,
            model=self.name,
            verbatim=False,
        )

    async def transcribe(
        self,
        pcm16: bytes,
        sr: int = 16_000,
        *,
        hints: list[str] | None = None,
    ) -> Transcript:
        _ = hints
        return await thread_with_timeout(
            lambda: self._transcribe_sync(pcm16, sr),
            self._timeout_s,
            label="Parakeet ASR",
        )
