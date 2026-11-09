import time

from spikes.memory import RssSampler, system_memory_snapshot


def test_system_memory_snapshot_positive() -> None:
    snap = system_memory_snapshot()
    assert snap.total_mb > 0
    assert snap.available_mb >= 0
    assert snap.measurement_label == "measured"


def test_rss_sampler_collects_peak() -> None:
    with RssSampler(interval_s=0.05, include_self=True) as sampler:
        time.sleep(0.15)
    assert sampler.peak_mb > 0
    assert len(sampler.samples) >= 1
