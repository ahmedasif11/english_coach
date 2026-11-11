from __future__ import annotations

from pathlib import Path

import pytest


@pytest.fixture(autouse=True)
def _isolated_data_dir(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    data = tmp_path / "english_coach_data"
    data.mkdir()
    monkeypatch.setenv("ENGLISH_COACH_DATA_DIR", str(data))
