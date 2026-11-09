"""TTS engine adapters for S1 latency spikes."""

from __future__ import annotations

import subprocess
import sys
import time
import wave
from abc import ABC, abstractmethod
from dataclasses import dataclass
from pathlib import Path
from typing import Literal

from spikes.fixtures import OUT_DIR

TtsEngineId = Literal["fake", "kokoro", "piper"]

TTS_TEXT_SET = Literal["one", "two", "three"]


@dataclass(frozen=True)
class SynthResult:
    wav_path: Path
    text: str
    process_s: float
    time_to_first_audio_s: float | None
    audio_duration_s: float

    @property
    def rtf(self) -> float:
        if self.audio_duration_s <= 0:
            return 0.0
        return self.process_s / self.audio_duration_s


def wav_duration_s(path: Path) -> float:
    with wave.open(str(path), "r") as wf:
        return wf.getnframes() / float(wf.getframerate())


class TtsEngine(ABC):
    @property
    @abstractmethod
    def name(self) -> str: ...

    @abstractmethod
    def load(self) -> float:
        """Load model; return wall seconds for load."""

    @abstractmethod
    def synth(self, text: str, *, out_path: Path | None = None) -> SynthResult: ...

    @abstractmethod
    def close(self) -> None: ...

    def __enter__(self) -> TtsEngine:
        self.load()
        return self

    def __exit__(self, *exc: object) -> None:
        self.close()


class FakeTtsEngine(TtsEngine):
    def __init__(self, *, rtf: float = 0.35, load_s: float = 0.05) -> None:
        self._rtf = rtf
        self._load_s = load_s
        self._loaded = False
        self._out_dir = OUT_DIR / "fake_tts"
        self._seq = 0

    @property
    def name(self) -> str:
        return "fake"

    def load(self) -> float:
        if self._loaded:
            return 0.0
        time.sleep(self._load_s)
        self._loaded = True
        self._out_dir.mkdir(parents=True, exist_ok=True)
        return self._load_s

    def synth(self, text: str, *, out_path: Path | None = None) -> SynthResult:
        if not self._loaded:
            msg = "FakeTtsEngine.load() must be called first"
            raise RuntimeError(msg)
        est_duration = max(0.25, len(text.split()) * 0.35)
        process = est_duration * self._rtf
        ttfa = min(process, max(0.01, process * 0.25))
        time.sleep(process)
        self._seq += 1
        path = out_path or (self._out_dir / f"fake_{self._seq}.wav")
        path.parent.mkdir(parents=True, exist_ok=True)
        _write_silent_wav(path, duration_s=est_duration)
        return SynthResult(
            wav_path=path,
            text=text,
            process_s=process,
            time_to_first_audio_s=ttfa,
            audio_duration_s=est_duration,
        )

    def close(self) -> None:
        self._loaded = False


def _write_silent_wav(path: Path, *, duration_s: float, sample_rate: int = 24_000) -> None:
    n_frames = int(sample_rate * duration_s)
    with wave.open(str(path), "w") as wf:
        wf.setnchannels(1)
        wf.setsampwidth(2)
        wf.setframerate(sample_rate)
        wf.writeframes(b"\x00\x00" * n_frames)


def kokoro_paths() -> tuple[Path, Path]:
    root = OUT_DIR / "models" / "kokoro"
    return root / "kokoro-v1.0.onnx", root / "voices-v1.0.bin"


class KokoroTtsEngine(TtsEngine):
    def __init__(self, voice: str = "af_sarah") -> None:
        self._voice = voice
        self._kokoro: object | None = None

    @property
    def name(self) -> str:
        return f"kokoro-{self._voice}"

    def load(self) -> float:
        if self._kokoro is not None:
            return 0.0
        model_path, voices_path = kokoro_paths()
        if not model_path.is_file() or not voices_path.is_file():
            msg = f"Kokoro ONNX assets missing under {model_path.parent}"
            raise FileNotFoundError(msg)
        start = time.perf_counter()
        from kokoro_onnx import Kokoro

        self._kokoro = Kokoro(str(model_path), str(voices_path))
        return time.perf_counter() - start

    def synth(self, text: str, *, out_path: Path | None = None) -> SynthResult:
        if self._kokoro is None:
            msg = "KokoroTtsEngine.load() must be called first"
            raise RuntimeError(msg)
        start = time.perf_counter()
        samples, sample_rate = self._kokoro.create(text, voice=self._voice, speed=1.0)  # type: ignore[union-attr]
        process_s = time.perf_counter() - start
        path = out_path or (OUT_DIR / "kokoro" / "last.wav")
        path.parent.mkdir(parents=True, exist_ok=True)
        import numpy as np
        import soundfile as sf

        sf.write(str(path), np.asarray(samples), sample_rate)
        duration = wav_duration_s(path)
        return SynthResult(
            wav_path=path,
            text=text,
            process_s=process_s,
            time_to_first_audio_s=process_s,
            audio_duration_s=duration,
        )

    def close(self) -> None:
        self._kokoro = None


def piper_paths() -> tuple[Path, Path]:
    root = OUT_DIR / "models" / "piper"
    return root / "en_US-lessac-medium.onnx", root / "en_US-lessac-medium.onnx.json"


def resolve_piper_executable() -> Path:
    """Piper GPL binary: prefer venv console script from piper-tts."""
    import shutil

    for name in ("piper", "piper-tts"):
        found = shutil.which(name)
        if found:
            return Path(found)
    venv_piper = Path(sys.executable).parent / "piper"
    if venv_piper.is_file():
        return venv_piper
    msg = "piper executable not found (install piper-tts in speech group)"
    raise FileNotFoundError(msg)


class PiperTtsEngine(TtsEngine):
    """GPL Piper via separate subprocess only."""

    def __init__(self) -> None:
        self._model: Path | None = None
        self._config: Path | None = None
        self._piper_bin: Path | None = None

    @property
    def name(self) -> str:
        return "piper-subprocess"

    def load(self) -> float:
        model, config = piper_paths()
        if not model.is_file() or not config.is_file():
            msg = f"Piper voice missing under {model.parent}"
            raise FileNotFoundError(msg)
        start = time.perf_counter()
        self._piper_bin = resolve_piper_executable()
        self._model, self._config = model, config
        return time.perf_counter() - start

    def synth(self, text: str, *, out_path: Path | None = None) -> SynthResult:
        if self._model is None or self._config is None or self._piper_bin is None:
            msg = "PiperTtsEngine.load() must be called first"
            raise RuntimeError(msg)
        path = out_path or (OUT_DIR / "piper" / "last.wav")
        path.parent.mkdir(parents=True, exist_ok=True)
        start = time.perf_counter()
        cmd = [
            str(self._piper_bin),
            "--model",
            str(self._model),
            "--output_file",
            str(path),
        ]
        config = self._config
        if config.suffix == ".json":
            cmd.extend(["--config", str(config)])
        proc = subprocess.run(
            cmd,
            input=text,
            text=True,
            capture_output=True,
            check=False,
        )
        process_s = time.perf_counter() - start
        if proc.returncode != 0:
            err = (proc.stderr or proc.stdout or "").strip()
            msg = f"piper failed ({proc.returncode}): {err[:500]}"
            raise RuntimeError(msg)
        duration = wav_duration_s(path)
        return SynthResult(
            wav_path=path,
            text=text,
            process_s=process_s,
            time_to_first_audio_s=None,
            audio_duration_s=duration,
        )

    def close(self) -> None:
        self._model = None
        self._config = None


def make_tts_engine(engine_id: TtsEngineId, *, voice: str = "af_sarah") -> TtsEngine:
    if engine_id == "fake":
        return FakeTtsEngine()
    if engine_id == "kokoro":
        return KokoroTtsEngine(voice=voice)
    if engine_id == "piper":
        return PiperTtsEngine()
    msg = f"unknown TTS engine: {engine_id!r}"
    raise ValueError(msg)
