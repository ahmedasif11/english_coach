import wave
from pathlib import Path

import spikes.fixtures as fixtures


def test_prompt_sets_sizes() -> None:
    short = fixtures.prompts_for_set("short")
    medium = fixtures.prompts_for_set("medium")
    long = fixtures.prompts_for_set("long")
    assert len(short) == 3
    assert len(medium) == 2
    assert len(long) == 2
    assert len(fixtures.prompts_for_set("all")) == 7
    assert len(medium[0]) > len(short[0])
    assert len(long[0]) > len(medium[0])


def test_sine_wav_written(tmp_path: Path) -> None:
    path = fixtures.write_sine_wav(tmp_path / "t.wav")
    with wave.open(str(path), "r") as wf:
        assert wf.getnchannels() == 1
        assert wf.getsampwidth() == 2
        assert wf.getnframes() > 0
