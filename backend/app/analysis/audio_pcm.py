"""Read learner turn audio as 16 kHz mono PCM16 (stdlib only)."""

from __future__ import annotations

import wave
from pathlib import Path

_EXPECTED_SR = 16_000


def _path_under_data_dir(path: Path, data_dir: Path) -> bool:
    try:
        path.resolve().relative_to(data_dir.resolve())
    except ValueError:
        return False
    return True


def load_pcm16_mono(path: Path, *, data_dir: Path) -> tuple[bytes, int] | tuple[None, str]:
    """
    Load audio bytes for ASR. Returns (pcm16, sample_rate) or (None, skip_reason).
    """
    if not _path_under_data_dir(path, data_dir):
        return None, "audio_path_invalid"
    if not path.is_file():
        return None, "audio_missing"

    suffix = path.suffix.lower()
    if suffix == ".pcm":
        pcm = path.read_bytes()
        if len(pcm) % 2 != 0:
            return None, "audio_codec_unsupported"
        return pcm, _EXPECTED_SR

    if suffix == ".wav":
        try:
            with wave.open(str(path), "rb") as wf:
                if wf.getnchannels() != 1:
                    return None, "audio_codec_unsupported"
                if wf.getsampwidth() != 2:
                    return None, "audio_codec_unsupported"
                sr = wf.getframerate()
                if sr != _EXPECTED_SR:
                    return None, "sample_rate_unsupported"
                pcm = wf.readframes(wf.getnframes())
        except wave.Error:
            return None, "audio_codec_unsupported"
        return pcm, sr

    return None, "audio_codec_unsupported"
