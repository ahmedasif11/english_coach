"""Monotonic stage timers and percentile helpers."""

from __future__ import annotations

import math
import time
from collections.abc import Generator
from contextlib import contextmanager
from typing import Self

from pydantic import BaseModel, Field


class StageTimings(BaseModel):
    """Per-stage durations in seconds (monotonic / perf_counter)."""

    stages: dict[str, float] = Field(default_factory=dict)

    def add(self, name: str, seconds: float) -> None:
        self.stages[name] = seconds

    def total_seconds(self) -> float:
        return sum(self.stages.values())


class Stopwatch:
    """Accumulates named stage timings via context manager or explicit marks."""

    def __init__(self) -> None:
        self._timings = StageTimings()

    @property
    def timings(self) -> StageTimings:
        return self._timings

    @contextmanager
    def timed(self, stage: str) -> Generator[None, None, None]:
        start = time.perf_counter()
        try:
            yield
        finally:
            self._timings.add(stage, time.perf_counter() - start)

    def merge(self, other: StageTimings) -> Self:
        for name, sec in other.stages.items():
            self._timings.add(name, sec)
        return self


@contextmanager
def timed(stage: str, timings: StageTimings) -> Generator[None, None, None]:
    """Record one stage duration into an existing StageTimings model."""
    start = time.perf_counter()
    try:
        yield
    finally:
        timings.add(stage, time.perf_counter() - start)


def percentile_nearest_rank(values: list[float], p: float) -> float:
    """
    Nearest-rank percentile on a sorted sample (no interpolation).

    Sort values ascending. With n = len(values), rank k = ceil(p/100 * n) (1-based),
    result = values[k - 1]. Ties are preserved by sorting only; equal values share ranks.
    """
    if not values:
        msg = "percentile_nearest_rank requires at least one value"
        raise ValueError(msg)
    if not 0 < p <= 100:
        msg = "p must be in (0, 100]"
        raise ValueError(msg)
    sorted_vals = sorted(values)
    n = len(sorted_vals)
    rank = math.ceil(p / 100.0 * n)
    if rank < 1:
        rank = 1
    return sorted_vals[rank - 1]
