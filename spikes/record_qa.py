"""Post-recording QA checks (pure)."""

from __future__ import annotations

import math
import struct
import wave
from dataclasses import dataclass
from pathlib import Path


@dataclass(frozen=True)
class QaResult:
    ok: bool
    duration_s: float
    peak_abs: float
    rms_dbfs: float
    warnings: tuple[str, ...]


def _read_pcm_mono16(path: Path) -> tuple[list[int], int]:
    with wave.open(str(path), "r") as wf:
        if wf.getnchannels() != 1 or wf.getsampwidth() != 2:
            msg = "expected mono 16-bit PCM WAV"
            raise ValueError(msg)
        rate = wf.getframerate()
        frames = wf.readframes(wf.getnframes())
    samples = struct.unpack(f"<{len(frames) // 2}h", frames)
    return list(samples), rate


def qa_wav(
    path: Path,
    *,
    min_dur_s: float = 0.8,
    max_dur_s: float = 15.0,
    clip_threshold: float = 0.99,
    clip_fraction: float = 0.001,
    quiet_dbfs: float = -40.0,
) -> QaResult:
    samples, rate = _read_pcm_mono16(path)
    duration_s = len(samples) / float(rate) if rate else 0.0
    warnings: list[str] = []
    if duration_s < min_dur_s or duration_s > max_dur_s:
        warnings.append(f"duration {duration_s:.2f}s outside {min_dur_s}-{max_dur_s}s")

    if not samples:
        return QaResult(
            ok=False,
            duration_s=duration_s,
            peak_abs=0.0,
            rms_dbfs=-120.0,
            warnings=tuple(warnings),
        )

    peak = max(abs(s) for s in samples) / 32768.0
    clipped = sum(1 for s in samples if abs(s) >= int(clip_threshold * 32767))
    if clipped / len(samples) > clip_fraction:
        warnings.append("possible clipping")

    mean_sq = sum((s / 32768.0) ** 2 for s in samples) / len(samples)
    rms = math.sqrt(mean_sq)
    rms_dbfs = 20.0 * math.log10(rms) if rms > 0 else -120.0
    if rms_dbfs < quiet_dbfs:
        warnings.append(f"quiet (RMS {rms_dbfs:.1f} dBFS)")

    ok = not warnings
    return QaResult(
        ok=ok,
        duration_s=duration_s,
        peak_abs=peak,
        rms_dbfs=rms_dbfs,
        warnings=tuple(warnings),
    )
