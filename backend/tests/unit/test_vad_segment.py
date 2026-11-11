from __future__ import annotations

import struct

from backend.app.providers.fakes import FakeVAD
from backend.app.providers.vad_segment import VadSegmentTracker


def _frame(ms: int = 20, *, loud: bool) -> bytes:
    n = ms * 16
    val = 5000 if loud else 0
    return struct.pack("<" + "h" * n, *([val] * n))


def test_short_blip_no_events() -> None:
    t = VadSegmentTracker(hangover_ms=50, min_segment_ms=40)
    assert t.feed(speech=True, frame_ms=10) is None
    assert t.feed(speech=False, frame_ms=10) is None


def test_long_segment_start_backdated_then_end() -> None:
    t = VadSegmentTracker(hangover_ms=30, min_segment_ms=40)
    assert t.feed(speech=True, frame_ms=20) is None
    evt = t.feed(speech=True, frame_ms=20)
    assert evt is not None and evt.kind == "speech_start" and evt.offset_ms == 0
    t.feed(speech=True, frame_ms=20)
    t.feed(speech=False, frame_ms=20)
    end = t.feed(speech=False, frame_ms=20)
    assert end is not None and end.kind == "speech_end"


def test_two_segments_in_a_row() -> None:
    fake = FakeVAD(energy_threshold=100, min_segment_ms=40, hangover_ms=30)
    loud = _frame(loud=True)
    quiet = _frame(loud=False)
    events: list[str] = []
    for _ in range(3):
        e = fake.feed(loud)
        if e:
            events.append(e.kind)
    for _ in range(4):
        e = fake.feed(quiet)
        if e:
            events.append(e.kind)
    for _ in range(3):
        e = fake.feed(loud)
        if e:
            events.append(e.kind)
    for _ in range(4):
        e = fake.feed(quiet)
        if e:
            events.append(e.kind)
    assert events == ["speech_start", "speech_end", "speech_start", "speech_end"]
