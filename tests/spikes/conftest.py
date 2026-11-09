from __future__ import annotations

from pathlib import Path

import pytest


@pytest.fixture(autouse=True)
def _isolated_spike_report_dir(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """Keep pytest from writing spike JSON into the repo spikes/reports/."""
    report_root = tmp_path / "spike_reports"
    report_root.mkdir(parents=True, exist_ok=True)
    monkeypatch.setattr("spikes.report.DEFAULT_REPORT_DIR", report_root)
