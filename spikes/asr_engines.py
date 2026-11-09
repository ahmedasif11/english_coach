"""ASR engine adapters for S1 latency spikes."""

from __future__ import annotations

import time
import wave
from abc import ABC, abstractmethod
from dataclasses import dataclass
from pathlib import Path
from typing import Literal

AsrEngineId = Literal["fake", "faster-whisper", "moonshine", "parakeet"]

DEFAULT_WHISPER_MODEL = "base.en"
DEFAULT_WHISPER_COMPUTE_TYPE = "int8"


@dataclass(frozen=True)
class TranscribeResult:
    text: str
    audio_duration_s: float
    process_s: float

    @property
    def rtf(self) -> float:
        if self.audio_duration_s <= 0:
            return 0.0
        return self.process_s / self.audio_duration_s


def wav_duration_s(path: Path) -> float:
    with wave.open(str(path), "r") as wf:
        return wf.getnframes() / float(wf.getframerate())


class AsrEngine(ABC):
    @property
    @abstractmethod
    def name(self) -> str: ...

    @abstractmethod
    def load(self) -> float:
        """Load model; return wall seconds for load."""

    @abstractmethod
    def transcribe(self, wav_path: Path) -> TranscribeResult: ...

    @abstractmethod
    def close(self) -> None: ...

    def __enter__(self) -> AsrEngine:
        self.load()
        return self

    def __exit__(self, *exc: object) -> None:
        self.close()


class FakeAsrEngine(AsrEngine):
    """Deterministic stub: fixed text and synthetic latency."""

    def __init__(self, *, rtf: float = 0.2, load_s: float = 0.05) -> None:
        self._rtf = rtf
        self._load_s = load_s
        self._loaded = False

    @property
    def name(self) -> str:
        return "fake"

    def load(self) -> float:
        if self._loaded:
            return 0.0
        time.sleep(self._load_s)
        self._loaded = True
        return self._load_s

    def transcribe(self, wav_path: Path) -> TranscribeResult:
        if not self._loaded:
            msg = "FakeAsrEngine.load() must be called first"
            raise RuntimeError(msg)
        duration = wav_duration_s(wav_path)
        time.sleep(duration * self._rtf)
        return TranscribeResult(
            text="synthetic transcript",
            audio_duration_s=duration,
            process_s=duration * self._rtf,
        )

    def close(self) -> None:
        self._loaded = False


class FasterWhisperAsrEngine(AsrEngine):
    def __init__(
        self,
        model_size: str = DEFAULT_WHISPER_MODEL,
        compute_type: str = DEFAULT_WHISPER_COMPUTE_TYPE,
        download_root: Path | None = None,
    ) -> None:
        self._model_size = model_size
        self._compute_type = compute_type
        self._download_root = download_root
        self._model: object | None = None

    @property
    def name(self) -> str:
        return f"faster-whisper-{self._model_size}-{self._compute_type}"

    def load(self) -> float:
        if self._model is not None:
            return 0.0
        start = time.perf_counter()
        from faster_whisper import WhisperModel

        kwargs: dict[str, object] = {
            "device": "cpu",
            "compute_type": self._compute_type,
        }
        if self._download_root is not None:
            kwargs["download_root"] = str(self._download_root)
        self._model = WhisperModel(self._model_size, **kwargs)
        return time.perf_counter() - start

    def transcribe(self, wav_path: Path) -> TranscribeResult:
        if self._model is None:
            msg = "FasterWhisperAsrEngine.load() must be called first"
            raise RuntimeError(msg)
        import numpy as np
        import soundfile as sf

        duration = wav_duration_s(wav_path)
        audio, sample_rate = sf.read(str(wav_path), dtype="float32", always_2d=False)
        if audio.ndim > 1:
            audio = audio.mean(axis=1)
        start = time.perf_counter()
        if sample_rate != 16_000:
            import numpy as np_resample

            ratio = 16_000 / float(sample_rate)
            new_len = max(1, int(len(audio) * ratio))
            audio = np_resample.interp(
                np.linspace(0, len(audio), new_len, endpoint=False),
                np.arange(len(audio)),
                audio,
            )
        segments, _info = self._model.transcribe(  # type: ignore[union-attr]
            np.asarray(audio, dtype=np.float32),
            beam_size=1,
            vad_filter=False,
        )
        text = " ".join(seg.text.strip() for seg in segments)
        process_s = time.perf_counter() - start
        return TranscribeResult(text=text, audio_duration_s=duration, process_s=process_s)

    def close(self) -> None:
        self._model = None


def _pick_onnx(model_dir: Path, stem: str) -> Path:
    candidates = sorted(model_dir.rglob(f"{stem}*.onnx"))
    if not candidates:
        msg = f"no ONNX for {stem!r} under {model_dir}"
        raise FileNotFoundError(msg)
    preferred = [p for p in candidates if "int8" in p.name]
    return preferred[0] if preferred else candidates[0]


def _tokens_path(model_dir: Path) -> Path:
    hits = sorted(model_dir.rglob("tokens.txt"))
    if not hits:
        msg = f"tokens.txt missing under {model_dir}"
        raise FileNotFoundError(msg)
    return hits[0]


class MoonshineSherpaAsrEngine(AsrEngine):
    def __init__(self, model_dir: Path | None = None) -> None:
        self._model_dir = model_dir or _resolve_sherpa_dir("moonshine")
        self._recognizer: object | None = None

    @property
    def name(self) -> str:
        return "sherpa-moonshine-base-en-int8"

    def load(self) -> float:
        if self._recognizer is not None:
            return 0.0
        if not self._model_dir.is_dir():
            msg = f"model_dir missing: {self._model_dir}"
            raise FileNotFoundError(msg)
        start = time.perf_counter()
        import sherpa_onnx

        tokens = _tokens_path(self._model_dir)
        pre = _pick_onnx(self._model_dir, "preprocess")
        enc = _pick_onnx(self._model_dir, "encode")
        uncached = _pick_onnx(self._model_dir, "uncached_decode")
        cached = _pick_onnx(self._model_dir, "cached_decode")
        self._recognizer = sherpa_onnx.OfflineRecognizer.from_moonshine(
            preprocessor=str(pre),
            encoder=str(enc),
            uncached_decoder=str(uncached),
            cached_decoder=str(cached),
            tokens=str(tokens),
            num_threads=4,
            provider="cpu",
        )
        return time.perf_counter() - start

    def transcribe(self, wav_path: Path) -> TranscribeResult:
        return _sherpa_transcribe(self._recognizer, wav_path)

    def close(self) -> None:
        self._recognizer = None


class ParakeetSherpaAsrEngine(AsrEngine):
    def __init__(self, model_dir: Path | None = None) -> None:
        self._model_dir = model_dir or _resolve_sherpa_dir("parakeet")
        self._recognizer: object | None = None

    @property
    def name(self) -> str:
        return "sherpa-parakeet-tdt-0.6b-v2-int8"

    def load(self) -> float:
        if self._recognizer is not None:
            return 0.0
        if not self._model_dir.is_dir():
            msg = f"model_dir missing: {self._model_dir}"
            raise FileNotFoundError(msg)
        start = time.perf_counter()
        import sherpa_onnx

        tokens = _tokens_path(self._model_dir)
        encoder = _pick_onnx(self._model_dir, "encoder")
        decoder = _pick_onnx(self._model_dir, "decoder")
        joiner = _pick_onnx(self._model_dir, "joiner")
        self._recognizer = sherpa_onnx.OfflineRecognizer.from_transducer(
            tokens=str(tokens),
            encoder=str(encoder),
            decoder=str(decoder),
            joiner=str(joiner),
            num_threads=4,
            provider="cpu",
            model_type="nemo_transducer",
        )
        return time.perf_counter() - start

    def transcribe(self, wav_path: Path) -> TranscribeResult:
        return _sherpa_transcribe(self._recognizer, wav_path)

    def close(self) -> None:
        self._recognizer = None


def _sherpa_transcribe(recognizer: object | None, wav_path: Path) -> TranscribeResult:
    if recognizer is None:
        msg = "Sherpa recognizer.load() must be called first"
        raise RuntimeError(msg)
    import numpy as np
    import soundfile as sf

    duration = wav_duration_s(wav_path)
    audio, sample_rate = sf.read(str(wav_path), dtype="float32", always_2d=False)
    if audio.ndim > 1:
        audio = audio.mean(axis=1)
    stream = recognizer.create_stream()  # type: ignore[union-attr]
    start = time.perf_counter()
    stream.accept_waveform(sample_rate, np.asarray(audio, dtype=np.float32))
    recognizer.decode_stream(stream)  # type: ignore[union-attr]
    text = stream.result.text
    process_s = time.perf_counter() - start
    return TranscribeResult(text=text, audio_duration_s=duration, process_s=process_s)


def _resolve_sherpa_dir(engine_id: Literal["moonshine", "parakeet"]) -> Path:
    root = Path("spikes/out") / "models" / engine_id
    if not root.is_dir():
        return root
    if any(root.rglob("tokens.txt")):
        return root
    nested = sorted(root.glob("sherpa-onnx-*"))
    if nested:
        return nested[0]
    return root


def make_asr_engine(engine_id: AsrEngineId) -> AsrEngine:
    if engine_id == "fake":
        return FakeAsrEngine()
    if engine_id == "faster-whisper":
        root = Path("spikes/out/models/faster-whisper-base.en")
        return FasterWhisperAsrEngine(download_root=root if root.is_dir() else None)
    if engine_id == "moonshine":
        return MoonshineSherpaAsrEngine()
    if engine_id == "parakeet":
        return ParakeetSherpaAsrEngine()
    msg = f"unknown ASR engine: {engine_id!r}"
    raise ValueError(msg)


def try_make_asr_engine(engine_id: AsrEngineId) -> AsrEngine | None:
    if engine_id == "fake":
        return FakeAsrEngine()
    try:
        return make_asr_engine(engine_id)
    except Exception:
        return None
