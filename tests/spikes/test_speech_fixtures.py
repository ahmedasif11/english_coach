from pathlib import Path

import numpy as np

from spikes.asr_engines import wav_duration_s
from spikes.fixtures import write_sine_wav
from spikes.speech_fixtures import (
    AsrSpeechClip,
    _TtsEngineAdapter,
    build_speech_clips_with_synth,
    write_manifest,
)
from spikes.tts_engines import FakeTtsEngine


class _SegmentSynth:
    def synth_to_float32(self, text: str, *, sample_rate: int) -> tuple[np.ndarray, int]:
        words = max(1, len(text.split()))
        duration_s = words * 0.4
        n = int(sample_rate * duration_s)
        return np.zeros(n, dtype=np.float32), sample_rate


def test_build_speech_clips_targets(tmp_path: Path) -> None:
    clips = build_speech_clips_with_synth(_SegmentSynth(), tmp_path, targets_s=(1.0, 2.5))
    assert len(clips) == 2
    for clip in clips:
        assert clip.path.is_file()
        dur = wav_duration_s(clip.path)
        assert dur >= clip.target_duration_s * 0.85
        assert clip.reference_text


def test_fake_tts_adapter_produces_clips(tmp_path: Path, monkeypatch) -> None:
    monkeypatch.setattr("spikes.tts_engines.OUT_DIR", tmp_path)
    engine = FakeTtsEngine(rtf=0.01, load_s=0.0)
    engine.load()
    clips = build_speech_clips_with_synth(
        _TtsEngineAdapter(engine), tmp_path / "speech", targets_s=(1.0,)
    )
    engine.close()
    assert len(clips) == 1
    assert clips[0].path.stat().st_size > 44


def test_manifest_roundtrip(tmp_path: Path) -> None:
    clip = AsrSpeechClip(
        path=tmp_path / "a.wav",
        reference_text="hello",
        target_duration_s=3.0,
    )
    manifest = tmp_path / "manifest.json"
    write_sine_wav(clip.path, duration_s=0.5)
    write_manifest([clip], manifest)
    from spikes.speech_fixtures import load_manifest

    loaded = load_manifest(manifest)
    assert loaded[0].reference_text == "hello"
