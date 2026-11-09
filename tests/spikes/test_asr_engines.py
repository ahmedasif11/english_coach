from pathlib import Path

from spikes.asr_engines import FakeAsrEngine, TranscribeResult, make_asr_engine, wav_duration_s
from spikes.fixtures import ensure_asr_clips, write_sine_wav


def test_fake_asr_engine_rtf(tmp_path: Path) -> None:
    wav = write_sine_wav(tmp_path / "clip.wav", duration_s=1.0)
    engine = FakeAsrEngine(rtf=0.1, load_s=0.0)
    engine.load()
    result = engine.transcribe(wav)
    assert result.text == "synthetic transcript"
    assert abs(result.rtf - 0.1) < 0.02
    engine.close()


def test_wav_duration_matches_fixture(tmp_path: Path) -> None:
    wav = write_sine_wav(tmp_path / "d.wav", duration_s=2.5)
    assert abs(wav_duration_s(wav) - 2.5) < 0.01


def test_ensure_asr_clip_lengths(tmp_path: Path, monkeypatch) -> None:
    monkeypatch.setattr("spikes.fixtures.OUT_DIR", tmp_path)
    paths = ensure_asr_clips()
    assert len(paths) == 3
    for path, expected in zip(paths, (3.0, 8.0, 15.0), strict=True):
        assert abs(wav_duration_s(path) - expected) < 0.05


def test_transcribe_result_rtf_zero_duration() -> None:
    tr = TranscribeResult(text="", audio_duration_s=0.0, process_s=1.0)
    assert tr.rtf == 0.0


def test_make_fake_engine() -> None:
    eng = make_asr_engine("fake")
    assert eng.name == "fake"
