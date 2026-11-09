import time

import pytest

from spikes.timing import (
    StageTimings,
    Stopwatch,
    percentile_nearest_rank,
    timed,
)


def test_stopwatch_records_stage() -> None:
    sw = Stopwatch()
    with sw.timed("a"):
        time.sleep(0.01)
    assert sw.timings.stages["a"] >= 0.01


def test_timed_context_adds_to_model() -> None:
    timings = StageTimings()
    with timed("x", timings):
        time.sleep(0.005)
    assert timings.stages["x"] >= 0.005


def test_percentile_nearest_rank_documented_example() -> None:
    # n=4, p=50 -> rank ceil(2)=2 -> second smallest
    assert percentile_nearest_rank([10.0, 20.0, 30.0, 40.0], 50) == 20.0
    assert percentile_nearest_rank([10.0, 20.0, 30.0, 40.0], 95) == 40.0


def test_percentile_empty_raises() -> None:
    with pytest.raises(ValueError):
        percentile_nearest_rank([], 50)
