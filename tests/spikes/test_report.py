import json
from pathlib import Path

from spikes.report import SpikeReport, host_info, write_report


def test_write_report_atomic(tmp_path: Path) -> None:
    report = SpikeReport(
        spike_id="test-spike",
        created_at="2026-01-01T00:00:00+00:00",
        host=host_info(),
        results=[{"metric": {"value": 1.0, "measurement_label": "measured"}}],
        notes="unit test",
    )
    path = write_report(report, dir=tmp_path)
    assert path.exists()
    assert not path.with_suffix(".json.tmp").exists()
    data = json.loads(path.read_text(encoding="utf-8"))
    assert data["spike_id"] == "test-spike"
    assert data["results"][0]["metric"]["measurement_label"] == "measured"
