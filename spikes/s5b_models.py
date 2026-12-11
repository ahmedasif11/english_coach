"""S5b phone recognisers (ZIPA via sherpa-onnx, POWSM-CTC via onnxruntime)."""

from __future__ import annotations

import json
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Protocol

import numpy as np

from spikes.asr_engines import wav_duration_s
from spikes.fixtures import OUT_DIR
from spikes.s5_metrics import normalize_phone_sequence, tokenize_espeak_phones
from spikes.wav2vec_models import _load_wav_float32

ZIPA_RELEASE_TARBALL = (
    "https://github.com/k2-fsa/sherpa-onnx/releases/download/asr-models/"
    "sherpa-onnx-zipa-small-crctc-multi-lang-int8-2026-02-12.tar.bz2"
)
ZIPA_DIR_NAME = "sherpa-onnx-zipa-small-crctc-multi-lang-int8-2026-02-12"

POWSM_HF_BASE = "https://huggingface.co/allan-valin/powsm-ctc-onnx/resolve/main"


@dataclass(frozen=True)
class PhoneDecodeResult:
    phones: tuple[str, ...]
    audio_duration_s: float
    process_s: float

    @property
    def rtf(self) -> float:
        if self.audio_duration_s <= 0:
            return 0.0
        return self.process_s / self.audio_duration_s


class PhoneRecognizer(Protocol):
    @property
    def name(self) -> str: ...

    def load(self) -> float: ...

    def transcribe_phones(self, wav_path: Path) -> PhoneDecodeResult: ...

    def close(self) -> None: ...


def zipa_model_dir(base: Path | None = None) -> Path:
    root = base or (OUT_DIR / "models")
    return root / ZIPA_DIR_NAME


def powsm_model_dir(base: Path | None = None) -> Path:
    root = base or (OUT_DIR / "models")
    return root / "powsm-ctc-int8"


def zipa_model_ready(base: Path | None = None) -> bool:
    d = zipa_model_dir(base)
    return (d / "model.int8.onnx").is_file() and (d / "tokens.txt").is_file()


def powsm_model_ready(base: Path | None = None) -> bool:
    d = powsm_model_dir(base)
    return (
        (d / "model.int8.onnx").is_file()
        and (d / "frontend.json").is_file()
        and (d / "vocab.json").is_file()
    )


_POWSM_DIPH_MERGE: dict[tuple[str, str], str] = {
    ("a", "i"): "aɪ",
    ("e", "i"): "eɪ",
    ("o", "ʊ"): "oʊ",
    ("o", "u"): "oʊ",
}

_POWSM_PHONE_MAP: dict[str, str] = {
    "ʋ": "v",
    "ʈ": "t",
    "ɖ": "d",
    "ɟ": "ɡ",
    "g": "ɡ",
    "r": "ɹ",
    "ɾ": "ɹ",
}


def prepare_phones_for_s5(phones: tuple[str, ...], *, model: str) -> list[str]:
    """Map model IPA tokens into the S5 espeak-normalized scoring alphabet."""
    if model == "powsm-ctc-int8":
        merged: list[str] = []
        seq = list(phones)
        idx = 0
        while idx < len(seq):
            if idx + 1 < len(seq):
                pair = (seq[idx], seq[idx + 1])
                diph = _POWSM_DIPH_MERGE.get(pair)
                if diph is not None:
                    merged.append(diph)
                    idx += 2
                    continue
            raw = seq[idx]
            merged.append(_POWSM_PHONE_MAP.get(raw, raw))
            idx += 1
        return normalize_phone_sequence(merged, strip_non_target_length=False)
    if model == "zipa-cr-small-int8":
        return normalize_phone_sequence(list(phones), strip_non_target_length=False)
    return normalize_phone_sequence(list(phones), strip_non_target_length=False)


def phones_from_zipa_text(raw: str) -> tuple[str, ...]:
    cleaned = raw.strip()
    if not cleaned:
        return ()
    parts = cleaned.split()
    if len(parts) > 1:
        return tuple(parts)
    return tuple(tokenize_espeak_phones(cleaned))


class ZipaCrSmallPhoneRecognizer:
    """ZIPA-Cr-small int8 (sherpa-onnx zipformer CTC, CC BY 4.0)."""

    def __init__(self, model_dir: Path | None = None) -> None:
        self._dir = model_dir or zipa_model_dir()
        self._recognizer: object | None = None

    @property
    def name(self) -> str:
        return "zipa-cr-small-int8"

    def load(self) -> float:
        if self._recognizer is not None:
            return 0.0
        model = self._dir / "model.int8.onnx"
        tokens = self._dir / "tokens.txt"
        if not model.is_file() or not tokens.is_file():
            msg = f"ZIPA model missing under {self._dir}"
            raise FileNotFoundError(msg)
        start = time.perf_counter()
        import sherpa_onnx

        self._recognizer = sherpa_onnx.OfflineRecognizer.from_zipformer_ctc(
            model=str(model),
            tokens=str(tokens),
            num_threads=4,
            provider="cpu",
        )
        return time.perf_counter() - start

    def transcribe_phones(self, wav_path: Path) -> PhoneDecodeResult:
        if self._recognizer is None:
            msg = "call load() first"
            raise RuntimeError(msg)
        import numpy as np
        import soundfile as sf

        duration = wav_duration_s(wav_path)
        audio, sample_rate = sf.read(str(wav_path), dtype="float32", always_2d=False)
        if audio.ndim > 1:
            audio = audio.mean(axis=1)
        stream = self._recognizer.create_stream()  # type: ignore[union-attr]
        start = time.perf_counter()
        stream.accept_waveform(sample_rate, np.asarray(audio, dtype=np.float32))
        self._recognizer.decode_stream(stream)  # type: ignore[union-attr]
        raw = stream.result.text
        phones = prepare_phones_for_s5(phones_from_zipa_text(raw), model=self.name)
        return PhoneDecodeResult(
            phones=tuple(phones),
            audio_duration_s=duration,
            process_s=time.perf_counter() - start,
        )

    def close(self) -> None:
        self._recognizer = None


def _powsm_log_mel(audio: np.ndarray, cfg: dict[str, object]) -> np.ndarray:
    fft = int(cfg["fft"])
    shift = int(cfg["shift"])
    window = np.asarray(cfg["window"], dtype=np.float64)
    if len(window) != fft:
        msg = "frontend window length must match fft"
        raise ValueError(msg)
    n = audio.shape[0]
    if n < fft:
        audio = np.pad(audio, (0, fft - n))
    frames = 1 + (len(audio) - fft) // shift
    spec = np.empty((frames, fft // 2 + 1), dtype=np.float64)
    for i in range(frames):
        start = i * shift
        frame = audio[start : start + fft] * window
        spec[i] = np.abs(np.fft.rfft(frame)) ** 2
    mel = np.zeros((frames, 80), dtype=np.float64)
    filters = cfg["filters"]
    if not isinstance(filters, list):
        msg = "frontend filters must be a list"
        raise TypeError(msg)
    for mel_idx, filt in enumerate(filters):
        if not isinstance(filt, dict):
            continue
        start_bin = int(filt["start"])
        weights = np.asarray(filt["weights"], dtype=np.float64)
        mel[:, mel_idx] = spec[:, start_bin : start_bin + len(weights)] @ weights
    mel = np.log(np.maximum(mel, 1e-10))
    mean = np.asarray(cfg["mean"], dtype=np.float64)
    std = np.asarray(cfg["std"], dtype=np.float64)
    if bool(cfg.get("normMeans", True)):
        mel = mel - mean
    if bool(cfg.get("normVars", True)):
        mel = mel / std
    return mel.astype(np.float32)


class PowsmCtcPhoneRecognizer:
    """POWSM encoder+CTC int8 ONNX (allan-valin/powsm-ctc-onnx, CC BY 4.0)."""

    def __init__(self, model_dir: Path | None = None) -> None:
        self._dir = model_dir or powsm_model_dir()
        self._session: object | None = None
        self._frontend: dict[str, object] | None = None
        self._id_to_phone: dict[int, str] = {}

    @property
    def name(self) -> str:
        return "powsm-ctc-int8"

    def load(self) -> float:
        if self._session is not None:
            return 0.0
        model = self._dir / "model.int8.onnx"
        front = self._dir / "frontend.json"
        vocab = self._dir / "vocab.json"
        if not model.is_file() or not front.is_file() or not vocab.is_file():
            msg = f"POWSM model missing under {self._dir}"
            raise FileNotFoundError(msg)
        start = time.perf_counter()
        import onnxruntime as ort

        self._session = ort.InferenceSession(str(model), providers=["CPUExecutionProvider"])
        self._frontend = json.loads(front.read_text(encoding="utf-8"))
        vocab_data = json.loads(vocab.read_text(encoding="utf-8"))
        phone_vocab = vocab_data.get("vocab", {})
        self._id_to_phone = {int(v): str(k) for k, v in phone_vocab.items()}
        return time.perf_counter() - start

    def _greedy_ctc(self, logits: np.ndarray) -> list[str]:
        ids = np.argmax(logits, axis=-1).tolist()
        blank = 0
        prev = blank
        out: list[str] = []
        for token_id in ids:
            if token_id == blank:
                prev = blank
                continue
            if token_id == prev:
                continue
            prev = token_id
            phone = self._id_to_phone.get(int(token_id))
            if phone:
                out.append(phone)
        return out

    def transcribe_phones(self, wav_path: Path) -> PhoneDecodeResult:
        if self._session is None or self._frontend is None:
            msg = "call load() first"
            raise RuntimeError(msg)
        audio, _sr = _load_wav_float32(wav_path, target_sr=16_000)
        duration = wav_duration_s(wav_path)
        feats = _powsm_log_mel(audio.astype(np.float64), self._frontend)
        feats_batch = feats[np.newaxis, :, :]
        feats_lens = np.asarray([feats.shape[0]], dtype=np.int64)
        start = time.perf_counter()
        logits = self._session.run(  # type: ignore[union-attr]
            None,
            {"feats": feats_batch, "feats_lens": feats_lens},
        )[0]
        raw_phones = self._greedy_ctc(logits[0])
        phones = tuple(prepare_phones_for_s5(tuple(raw_phones), model=self.name))
        return PhoneDecodeResult(
            phones=phones,
            audio_duration_s=duration,
            process_s=time.perf_counter() - start,
        )

    def close(self) -> None:
        self._session = None
        self._frontend = None
        self._id_to_phone = {}


def make_zipa_recognizer() -> PhoneRecognizer:
    return ZipaCrSmallPhoneRecognizer()


def make_powsm_recognizer() -> PhoneRecognizer:
    return PowsmCtcPhoneRecognizer()