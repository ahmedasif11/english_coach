from pathlib import Path

from spikes.fixtures import texts_for_tts_set
from spikes.tts_engines import FakeTtsEngine, make_tts_engine, wav_duration_s


def test_fake_tts_writes_wav(tmp_path: Path, monkeypatch) -> None:
    monkeypatch.setattr("spikes.tts_engines.OUT_DIR", tmp_path)
    engine = FakeTtsEngine(rtf=0.2, load_s=0.0)
    engine.load()
    result = engine.synth("Hello there friend")
    assert result.wav_path.is_file()
    assert result.audio_duration_s > 0
    assert result.time_to_first_audio_s is not None
    engine.close()


def test_tts_text_sets() -> None:
    one = texts_for_tts_set("one")[0]
    three = texts_for_tts_set("three")[0]
    assert len(one.split()) < len(three.split())


def test_make_fake_tts() -> None:
    eng = make_tts_engine("fake")
    assert eng.name == "fake"


def test_wav_duration_from_fake_output(tmp_path: Path, monkeypatch) -> None:
    monkeypatch.setattr("spikes.tts_engines.OUT_DIR", tmp_path)
    engine = FakeTtsEngine(rtf=0.01, load_s=0.0)
    engine.load()
    result = engine.synth("word " * 5)
    assert abs(wav_duration_s(result.wav_path) - result.audio_duration_s) < 0.1
    engine.close()
