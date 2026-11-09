import struct
import wave
from pathlib import Path

from spikes.record_qa import qa_wav


def _write_tone(path: Path, *, duration_s: float = 1.0, amp: int = 8000) -> None:
    sr = 16_000
    n = int(sr * duration_s)
    with wave.open(str(path), "w") as wf:
        wf.setnchannels(1)
        wf.setsampwidth(2)
        wf.setframerate(sr)
        frames = struct.pack(f"<{n}h", *([amp] * n))
        wf.writeframes(frames)


def test_qa_ok_for_reasonable_clip(tmp_path: Path) -> None:
    wav = tmp_path / "ok.wav"
    _write_tone(wav, duration_s=2.0, amp=5000)
    qa = qa_wav(wav)
    assert qa.duration_s == 2.0
    assert qa.ok


def test_qa_warns_short_clip(tmp_path: Path) -> None:
    wav = tmp_path / "short.wav"
    _write_tone(wav, duration_s=0.2, amp=5000)
    qa = qa_wav(wav)
    assert not qa.ok
    assert any("duration" in w for w in qa.warnings)
