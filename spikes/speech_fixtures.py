"""ASR speech fixtures: Kokoro TTS sentences resampled to 16 kHz mono 16-bit WAV."""

from __future__ import annotations

import json
import wave
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Protocol

import numpy as np

from spikes.asr_engines import wav_duration_s
from spikes.fixtures import ASR_CLIP_DURATIONS_S, OUT_DIR
from spikes.tts_engines import TtsEngine

SPEECH_CLIP_DIR = OUT_DIR / "asr_clips" / "speech"
LOOP_SPEECH_CLIP_DIR = OUT_DIR / "asr_clips" / "speech_loop"
MANIFEST_NAME = "manifest.json"
LOOP_MANIFEST_NAME = "manifest_loop.json"
LOOP_PROBE_DURATIONS_S: tuple[float, ...] = (3.0, 5.0, 6.0, 8.0, 10.0, 12.0, 15.0)
TARGET_SAMPLE_RATE = 16_000
SILENCE_BETWEEN_S = 0.15

_ASR_SENTENCES: tuple[str, ...] = (
    "Hi, my name is Sam and I moved here recently.",
    "I would like to practise small talk with my neighbours.",
    "Yesterday I joined an English conversation club downtown.",
    "Could you recommend a friendly way to start a chat?",
    "I feel nervous before meetings but I want to improve.",
    "Please tell me how to ask follow up questions politely.",
    "I enjoy cooking and walking in the park on weekends.",
    "Last week I missed a deadline and explained it honestly.",
    "I need to describe my project role in simple English.",
    "What opening line sounds natural when you meet someone new?",
    "I waved at a neighbour but they looked away quickly.",
    "Sometimes I drop articles when I speak too fast.",
    "We discussed linking words like however and therefore.",
    "I want to sound confident when I disagree without being rude.",
    "My goal is to speak clearly in short complete sentences.",
)


@dataclass(frozen=True)
class AsrSpeechClip:
    path: Path
    reference_text: str
    target_duration_s: float
    fixture_kind: str = "kokoro_tts_speech"
    measurement_label: str = "tts_synthesised_speech_indicative"

    @property
    def audio_duration_s(self) -> float:
        return wav_duration_s(self.path)


class SpeechFixtureSynth(Protocol):
    def synth_to_float32(self, text: str, *, sample_rate: int) -> tuple[np.ndarray, int]: ...


class _TtsEngineAdapter:
    def __init__(self, engine: TtsEngine) -> None:
        self._engine = engine

    def synth_to_float32(self, text: str, *, sample_rate: int) -> tuple[np.ndarray, int]:
        result = self._engine.synth(text)
        import soundfile as sf

        audio, sr = sf.read(str(result.wav_path), dtype="float32", always_2d=False)
        if audio.ndim > 1:
            audio = audio.mean(axis=1)
        if sr != sample_rate:
            audio = _resample(audio, sr, sample_rate)
        return np.asarray(audio, dtype=np.float32), sample_rate


def _resample(audio: np.ndarray, src_hz: int, dst_hz: int) -> np.ndarray:
    if src_hz == dst_hz:
        return audio
    ratio = dst_hz / float(src_hz)
    new_len = max(1, int(len(audio) * ratio))
    x_old = np.arange(len(audio), dtype=np.float64)
    x_new = np.linspace(0, len(audio) - 1, new_len)
    return np.interp(x_new, x_old, audio).astype(np.float32)


def _silence(sample_rate: int, duration_s: float) -> np.ndarray:
    n = max(0, int(sample_rate * duration_s))
    return np.zeros(n, dtype=np.float32)


def _float32_to_int16_wav(path: Path, audio: np.ndarray, sample_rate: int) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    clipped = np.clip(audio, -1.0, 1.0)
    pcm = (clipped * 32767.0).astype(np.int16)
    with wave.open(str(path), "w") as wf:
        wf.setnchannels(1)
        wf.setsampwidth(2)
        wf.setframerate(sample_rate)
        wf.writeframes(pcm.tobytes())


def _duration_s(samples: np.ndarray, sample_rate: int) -> float:
    return len(samples) / float(sample_rate)


def build_speech_clips_with_synth(
    synth: SpeechFixtureSynth,
    out_dir: Path,
    *,
    targets_s: tuple[float, ...] = ASR_CLIP_DURATIONS_S,
    sentences: tuple[str, ...] = _ASR_SENTENCES,
) -> list[AsrSpeechClip]:
    """Concatenate TTS sentences until each clip is ~target duration (spoken speech)."""
    clips: list[AsrSpeechClip] = []
    cursor = 0
    for target in targets_s:
        spoken: list[str] = []
        parts: list[np.ndarray] = []
        min_s = target * 0.92
        max_s = target * 1.08

        current_dur = 0.0
        while current_dur < min_s and cursor < len(sentences):
            sentence = sentences[cursor]
            cursor = (cursor + 1) % len(sentences)
            seg, _ = synth.synth_to_float32(sentence, sample_rate=TARGET_SAMPLE_RATE)
            if parts:
                parts.append(_silence(TARGET_SAMPLE_RATE, SILENCE_BETWEEN_S))
            parts.append(seg)
            spoken.append(sentence)
            current_dur = _duration_s(np.concatenate(parts), TARGET_SAMPLE_RATE)

        if not parts:
            msg = "no audio synthesized for speech fixture"
            raise RuntimeError(msg)

        audio = np.concatenate(parts)
        max_samples = int(TARGET_SAMPLE_RATE * max_s)
        if len(audio) > max_samples:
            audio = audio[:max_samples]

        path = out_dir / f"asr_speech_{int(target)}s.wav"
        _float32_to_int16_wav(path, audio, TARGET_SAMPLE_RATE)
        reference = " ".join(spoken)
        clips.append(
            AsrSpeechClip(
                path=path,
                reference_text=reference,
                target_duration_s=target,
            )
        )
    return clips


def build_speech_clips_with_tts(
    engine: TtsEngine,
    out_dir: Path,
    *,
    targets_s: tuple[float, ...] = ASR_CLIP_DURATIONS_S,
) -> list[AsrSpeechClip]:
    return build_speech_clips_with_synth(_TtsEngineAdapter(engine), out_dir, targets_s=targets_s)


def write_manifest(clips: list[AsrSpeechClip], path: Path) -> None:
    payload = {
        "fixture_kind": "kokoro_tts_speech",
        "measurement_label": "tts_synthesised_speech_indicative",
        "sample_rate_hz": TARGET_SAMPLE_RATE,
        "clips": [
            {
                **asdict(c),
                "path": str(c.path),
                "audio_duration_s": c.audio_duration_s,
            }
            for c in clips
        ],
    }
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(payload, indent=2, sort_keys=True) + "\n", encoding="utf-8")


def load_manifest(path: Path) -> list[AsrSpeechClip]:
    data = json.loads(path.read_text(encoding="utf-8"))
    return [
        AsrSpeechClip(
            path=Path(item["path"]),
            reference_text=item["reference_text"],
            target_duration_s=float(item["target_duration_s"]),
            fixture_kind=str(item.get("fixture_kind", "kokoro_tts_speech")),
        )
        for item in data["clips"]
    ]


def ensure_loop_asr_speech_clips(
    *,
    out_dir: Path | None = None,
    voice: str = "af_sarah",
    force: bool = False,
) -> list[AsrSpeechClip]:
    """>=6 distinct Kokoro speech clips (3-15 s) for T-009 loop latency/soak."""
    base = out_dir or LOOP_SPEECH_CLIP_DIR
    manifest = base / LOOP_MANIFEST_NAME
    if manifest.is_file() and not force:
        clips = load_manifest(manifest)
        if len(clips) >= 6 and all(c.path.is_file() for c in clips):
            return clips
    from spikes.tts_engines import KokoroTtsEngine

    engine = KokoroTtsEngine(voice=voice)
    engine.load()
    try:
        clips = build_speech_clips_with_tts(engine, base, targets_s=LOOP_PROBE_DURATIONS_S)
        write_manifest(clips, manifest)
        return clips
    finally:
        engine.close()


def ensure_asr_speech_clips(
    *,
    out_dir: Path | None = None,
    voice: str = "af_sarah",
    force: bool = False,
) -> list[AsrSpeechClip]:
    """Cache Kokoro speech clips + manifest under spikes/out (requires speech deps + models)."""
    base = out_dir or SPEECH_CLIP_DIR
    manifest = base / MANIFEST_NAME
    if manifest.is_file() and not force:
        clips = load_manifest(manifest)
        if all(c.path.is_file() for c in clips):
            return clips
    from spikes.tts_engines import KokoroTtsEngine

    engine = KokoroTtsEngine(voice=voice)
    engine.load()
    try:
        clips = build_speech_clips_with_tts(engine, base)
        write_manifest(clips, manifest)
        return clips
    finally:
        engine.close()
