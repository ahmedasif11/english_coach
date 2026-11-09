from pathlib import Path

from spikes.recording_io import (
    count_existing_s2,
    list_pending_s2,
    list_pending_s5,
    s2_wav_path,
    s5_wav_path,
)


def test_paths_and_resume(tmp_path: Path) -> None:
    base = tmp_path / "rec"
    ids = ["s2_01", "s2_02"]
    assert list_pending_s2(ids, base=base / "s2") == ids
    s2_wav_path("s2_01", base=base / "s2").parent.mkdir(parents=True)
    s2_wav_path("s2_01", base=base / "s2").write_bytes(b"RIFF")
    assert count_existing_s2(ids, base=base / "s2") == 1
    assert list_pending_s2(ids, base=base / "s2") == ["s2_02"]


def test_s5_pending_both_takes(tmp_path: Path) -> None:
    base = tmp_path / "s5"
    pending = list_pending_s5(["s5_01"], base=base)
    assert pending == [("s5_01", "careful"), ("s5_01", "planted")]
    s5_wav_path("s5_01", "careful", base=base).parent.mkdir(parents=True)
    s5_wav_path("s5_01", "careful", base=base).write_bytes(b"x")
    pending = list_pending_s5(["s5_01"], base=base)
    assert pending == [("s5_01", "planted")]
