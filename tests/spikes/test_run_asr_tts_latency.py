import json
from pathlib import Path

from spikes.asr_engines import FakeAsrEngine
from spikes.report import write_report
from spikes.run_asr_latency import run_asr_probe
from spikes.run_tts_latency import run_tts_probe
from spikes.tts_engines import FakeTtsEngine


def test_run_asr_probe_fake(tmp_path: Path, monkeypatch) -> None:
    monkeypatch.setattr("spikes.tts_engines.OUT_DIR", tmp_path)
    from spikes.speech_fixtures import build_speech_clips_with_synth

    class _QuickSynth:
        def synth_to_float32(self, text: str, *, sample_rate: int = 16_000):
            import numpy as np

            n = int(sample_rate * max(0.5, len(text.split()) * 0.2))
            return np.zeros(n, dtype=np.float32), sample_rate

    clips = build_speech_clips_with_synth(_QuickSynth(), tmp_path / "clips", targets_s=(1.0, 2.0))
    engine = FakeAsrEngine(rtf=0.01, load_s=0.0)
    results, load_s, _notes = run_asr_probe(engine, runs=2, clips=clips)
    engine.close()
    assert load_s >= 0
    assert len(results) == 4
    assert "wer" in results[0]
    assert results[0]["rtf"]["measurement_label"] == "measured"
    assert results[0]["peak_rss_mb"]["value"] is not None


def test_run_tts_probe_fake(tmp_path: Path, monkeypatch) -> None:
    monkeypatch.setattr("spikes.tts_engines.OUT_DIR", tmp_path)
    engine = FakeTtsEngine(rtf=0.01, load_s=0.0)
    results, load_s, _notes = run_tts_probe(engine, runs=2, text_sets=["one", "two"])
    engine.close()
    assert load_s >= 0
    assert len(results) == 4
    assert results[0]["time_to_first_audio_s"]["measurement_label"] == "measured"


def test_asr_report_json_shape(tmp_path: Path) -> None:
    from spikes.report import SpikeReport, host_info

    report = SpikeReport(
        spike_id="S1-asr",
        created_at="2026-01-01T00:00:00+00:00",
        host=host_info(),
        results=[{"rtf": {"value": 0.2, "measurement_label": "measured"}}],
    )
    path = write_report(report, dir=tmp_path)
    data = json.loads(path.read_text(encoding="utf-8"))
    assert data["spike_id"] == "S1-asr"
    assert data["results"][0]["rtf"]["value"] == 0.2
