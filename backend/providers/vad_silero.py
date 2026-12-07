from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Protocol

from backend.core.errors import ProviderUnavailable
from backend.providers.base import VADEvent
from backend.providers.models_config import ProviderRole
from backend.providers.paths import silero_vad_path
from backend.providers.util import pcm16_to_float32, resolve_models_root
from backend.providers.vad_segment import VadSegmentTracker


@dataclass(frozen=True)
class VadConfig:
    hangover_ms: int = 2000
    min_segment_ms: int = 400
    sample_rate: int = 16_000
    threshold: float = 0.5


def vad_config_from_role(role_cfg: ProviderRole) -> VadConfig:
    opts = role_cfg.options
    return VadConfig(
        hangover_ms=int(opts.get("hangover_ms") or 2000),
        min_segment_ms=int(opts.get("min_segment_ms") or 400),
        threshold=float(opts.get("threshold") or 0.5),
    )


class _VadBackend(Protocol):
    def is_speech_detected(self) -> bool: ...

    def accept_waveform(self, samples: object) -> None: ...

    def reset(self) -> None: ...


class SileroVadProvider:
    def __init__(
        self,
        *,
        models_root: Path | None = None,
        config: VadConfig | None = None,
        backend: _VadBackend | None = None,
    ) -> None:
        self._models_root = models_root or resolve_models_root()
        self._config = config or VadConfig()
        self._backend_injected = backend is not None
        self._backend = backend
        self._tracker = VadSegmentTracker(
            hangover_ms=self._config.hangover_ms,
            min_segment_ms=self._config.min_segment_ms,
        )

    def load(self) -> None:
        self._ensure_loaded()

    def unload(self) -> None:
        if not self._backend_injected:
            self._backend = None

    def _ensure_loaded(self) -> _VadBackend:
        if self._backend is not None:
            return self._backend
        model_path = silero_vad_path(self._models_root)
        if not model_path.is_file():
            raise ProviderUnavailable(
                f"Silero VAD model missing at {model_path} (fetch via scripts/bootstrap)"
            )
        try:
            import sherpa_onnx
        except ImportError as exc:
            raise ProviderUnavailable("sherpa-onnx not installed (uv group speech)") from exc

        silero = sherpa_onnx.SileroVadModelConfig(
            model=str(model_path),
            threshold=self._config.threshold,
            min_silence_duration=0.1,
            min_speech_duration=0.25,
        )
        vad_cfg = sherpa_onnx.VadModelConfig(
            silero_vad=silero,
            sample_rate=self._config.sample_rate,
            num_threads=1,
            provider="cpu",
        )
        if not vad_cfg.validate():
            raise ProviderUnavailable("invalid Silero VAD configuration")
        self._backend = sherpa_onnx.VoiceActivityDetector(vad_cfg, buffer_size_in_seconds=60.0)
        return self._backend

    def feed(self, frame: bytes) -> VADEvent | None:
        vad = self._ensure_loaded()
        audio, n = pcm16_to_float32(frame)
        if n == 0:
            return None
        frame_ms = int(1000.0 * n / self._config.sample_rate)
        vad.accept_waveform(audio)
        detected = vad.is_speech_detected()
        return self._tracker.feed(speech=detected, frame_ms=frame_ms)

    def reset(self) -> None:
        self._tracker = VadSegmentTracker(
            hangover_ms=self._config.hangover_ms,
            min_segment_ms=self._config.min_segment_ms,
        )
        backend = self._backend
        if backend is None:
            return
        if hasattr(backend, "reset"):
            backend.reset()
            return
        if not self._backend_injected:
            self._backend = None
