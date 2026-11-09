"""Wav2Vec2 CTC (ASR-B) and espeak phone recogniser adapters."""

from __future__ import annotations

import time
import wave
from dataclasses import dataclass
from pathlib import Path

import numpy as np

from spikes.asr_engines import wav_duration_s
from spikes.fixtures import OUT_DIR
from spikes.s5_metrics import tokenize_espeak_phones

W2V_ASR_MODEL = OUT_DIR / "models" / "wav2vec2-base-960h"
W2V_PHONE_MODEL = OUT_DIR / "models" / "wav2vec2-lv-60-espeak-cv-ft"


@dataclass(frozen=True)
class CtcResult:
    text: str
    audio_duration_s: float
    process_s: float

    @property
    def rtf(self) -> float:
        if self.audio_duration_s <= 0:
            return 0.0
        return self.process_s / self.audio_duration_s


@dataclass(frozen=True)
class PhoneCtcResult(CtcResult):
    phones: tuple[str, ...]


def _load_wav_float32(path: Path, target_sr: int = 16_000) -> tuple[np.ndarray, int]:
    with wave.open(str(path), "r") as wf:
        sr = wf.getframerate()
        frames = wf.readframes(wf.getnframes())
        sw = wf.getsampwidth()
        ch = wf.getnchannels()
    if sw != 2:
        msg = "expected 16-bit PCM"
        raise ValueError(msg)
    audio = np.frombuffer(frames, dtype=np.int16).astype(np.float32) / 32768.0
    if ch > 1:
        audio = audio.reshape(-1, ch).mean(axis=1)
    if sr != target_sr:
        from spikes.speech_fixtures import _resample

        audio = _resample(audio, sr, target_sr)
        sr = target_sr
    return audio, sr


class Wav2Vec2AsrB:
    def __init__(self, model_dir: Path | None = None) -> None:
        self._dir = model_dir or W2V_ASR_MODEL
        self._model = None
        self._processor = None

    @property
    def name(self) -> str:
        return "wav2vec2-base-960h-ctc"

    def load(self) -> float:
        if self._model is not None:
            return 0.0
        start = time.perf_counter()
        from transformers import Wav2Vec2ForCTC, Wav2Vec2Processor

        self._processor = Wav2Vec2Processor.from_pretrained(self._dir)
        self._model = Wav2Vec2ForCTC.from_pretrained(self._dir)
        self._model.eval()
        return time.perf_counter() - start

    def transcribe(self, wav_path: Path) -> CtcResult:
        if self._model is None or self._processor is None:
            msg = "call load() first"
            raise RuntimeError(msg)
        import torch

        start = time.perf_counter()
        audio, sr = _load_wav_float32(wav_path)
        inputs = self._processor(audio, sampling_rate=sr, return_tensors="pt", padding=True)
        with torch.no_grad():
            logits = self._model(inputs.input_values).logits
        pred_ids = torch.argmax(logits, dim=-1)
        text = self._processor.batch_decode(pred_ids)[0]
        dur = wav_duration_s(wav_path)
        proc = time.perf_counter() - start
        return CtcResult(text=text.strip(), audio_duration_s=dur, process_s=proc)

    def close(self) -> None:
        self._model = None
        self._processor = None


class Wav2Vec2PhoneAsr:
    def __init__(self, model_dir: Path | None = None) -> None:
        self._dir = model_dir or W2V_PHONE_MODEL
        self._model = None
        self._processor = None

    @property
    def name(self) -> str:
        return "wav2vec2-lv-60-espeak-phone-ctc"

    def load(self) -> float:
        if self._model is not None:
            return 0.0
        start = time.perf_counter()
        from transformers import Wav2Vec2ForCTC, Wav2Vec2Processor

        kwargs: dict[str, object] = {}
        try:
            self._processor = Wav2Vec2Processor.from_pretrained(
                self._dir, **kwargs, do_phonemize=False
            )
        except TypeError:
            self._processor = Wav2Vec2Processor.from_pretrained(self._dir)
        self._model = Wav2Vec2ForCTC.from_pretrained(self._dir)
        self._model.eval()
        return time.perf_counter() - start

    def transcribe_phones(self, wav_path: Path) -> PhoneCtcResult:
        if self._model is None or self._processor is None:
            msg = "call load() first"
            raise RuntimeError(msg)
        import torch

        start = time.perf_counter()
        audio, sr = _load_wav_float32(wav_path)
        inputs = self._processor(audio, sampling_rate=sr, return_tensors="pt", padding=True)
        with torch.no_grad():
            logits = self._model(inputs.input_values).logits
        pred_ids = torch.argmax(logits, dim=-1)
        raw = self._processor.batch_decode(pred_ids)[0]
        phones = tuple(tokenize_espeak_phones(raw))
        dur = wav_duration_s(wav_path)
        return PhoneCtcResult(
            text=raw.strip(),
            phones=phones,
            audio_duration_s=dur,
            process_s=time.perf_counter() - start,
        )

    def close(self) -> None:
        self._model = None
        self._processor = None
