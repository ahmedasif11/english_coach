"""Synthetic fixtures for spikes (audio WAV, LLM prompt sets)."""

from __future__ import annotations

import math
import struct
import wave
from pathlib import Path
from typing import Literal

PromptSetName = Literal["short", "medium", "long"]

OUT_DIR = Path("spikes/out")

_SHORT_PROMPTS: tuple[str, ...] = (
    "Hi! How are you today?",
    "What's your favourite hobby?",
    "Tell me one fun fact about English.",
)

_MEDIUM_CONTEXT = (
    "You are helping a B1 learner practise small talk. Stay concise and friendly. "
    "Context: The learner just moved to a new city and wants to meet neighbours. "
    "They feel shy about starting conversations. "
) + ("They enjoy cooking and walking in the park. " * 18)

_LONG_CONTEXT = (
    "You are an English conversation coach. The learner is preparing for a job interview. "
    "Keep answers under three sentences unless asked for detail. "
) + (
    "Previous lesson summary: We practised past tense for project updates, "
    "linking words (however, therefore), and polite disagreeing. "
    "The learner often drops articles and mixes up prepositions. "
) * 55

_MEDIUM_PROMPTS: tuple[str, ...] = (
    _MEDIUM_CONTEXT + "\n\nLearner: Could you suggest an opening line for a neighbour?",
    _MEDIUM_CONTEXT + "\n\nLearner: I waved but they looked away. What should I do?",
)

_LONG_PROMPTS: tuple[str, ...] = (
    _LONG_CONTEXT + "\n\nLearner: How do I describe a deadline I missed honestly?",
    _LONG_CONTEXT + "\n\nLearner: Give me a follow-up question an interviewer might ask.",
)

ALL_PROMPTS: tuple[str, ...] = _SHORT_PROMPTS + _MEDIUM_PROMPTS + _LONG_PROMPTS


def prompts_for_set(name: PromptSetName | Literal["all"]) -> list[str]:
    if name == "short":
        return list(_SHORT_PROMPTS)
    if name == "medium":
        return list(_MEDIUM_PROMPTS)
    if name == "long":
        return list(_LONG_PROMPTS)
    if name == "all":
        return list(ALL_PROMPTS)
    msg = f"Unknown prompt set: {name!r}"
    raise ValueError(msg)


def write_sine_wav(
    path: Path,
    *,
    frequency_hz: float = 440.0,
    duration_s: float = 0.25,
    sample_rate: int = 16_000,
    amplitude: float = 0.2,
) -> Path:
    """Write a mono 16-bit PCM sine tone WAV (synthetic fixture)."""
    path.parent.mkdir(parents=True, exist_ok=True)
    n_frames = int(sample_rate * duration_s)
    with wave.open(str(path), "w") as wf:
        wf.setnchannels(1)
        wf.setsampwidth(2)
        wf.setframerate(sample_rate)
        for i in range(n_frames):
            t = i / sample_rate
            sample = amplitude * math.sin(2 * math.pi * frequency_hz * t)
            wf.writeframes(struct.pack("<h", int(sample * 32767)))
    return path


def default_sine_fixture() -> Path:
    return write_sine_wav(OUT_DIR / "sine_440hz_0.25s.wav")


ASR_CLIP_DURATIONS_S: tuple[float, ...] = (3.0, 8.0, 15.0)

_TTS_ONE: tuple[str, ...] = ("Hi, how are you today?",)
_TTS_TWO: tuple[str, ...] = (
    "I moved here last month.",
    "Could we meet for coffee sometime?",
)
_TTS_THREE: tuple[str, ...] = (
    "I want to practise small talk.",
    "English meetings still make me nervous.",
    "What opening line would sound natural?",
)

TtsTextSetName = Literal["one", "two", "three"]


def texts_for_tts_set(name: TtsTextSetName) -> list[str]:
    if name == "one":
        return ["".join(_TTS_ONE)]
    if name == "two":
        return [" ".join(_TTS_TWO)]
    if name == "three":
        return [" ".join(_TTS_THREE)]
    msg = f"Unknown TTS text set: {name!r}"
    raise ValueError(msg)


def ensure_asr_clips(
    out_dir: Path | None = None,
    *,
    durations_s: tuple[float, ...] = ASR_CLIP_DURATIONS_S,
) -> list[Path]:
    """Mono sine WAV clips (unit tests only — not valid for ASR latency measurements)."""
    base = out_dir or (OUT_DIR / "asr_clips")
    paths: list[Path] = []
    freqs = (440.0, 523.25, 659.25)
    for idx, duration in enumerate(durations_s):
        label = f"asr_synthetic_{int(duration)}s.wav"
        path = base / label
        if not path.is_file():
            write_sine_wav(path, frequency_hz=freqs[idx % len(freqs)], duration_s=duration)
        paths.append(path)
    return paths
