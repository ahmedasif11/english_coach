from __future__ import annotations

import struct

from backend.app.providers.base import VADEvent
from backend.app.voice.turn_policy import TurnPolicy, validate_frame


def _frame_20ms(*, loud: bool = False) -> bytes:
    n = 320
    value = 8000 if loud else 0
    return struct.pack(f"<{n}h", *([value] * n))


def _policy(**overrides: object) -> TurnPolicy:
    defaults = dict(
        default_handsfree=True,
        min_utterance_ms=400,
        max_utterance_ms=30_000,
        preroll_ms=300,
        vad_min_segment_ms=400,
    )
    defaults.update(overrides)
    return TurnPolicy(**defaults)  # type: ignore[arg-type]


def test_bad_frame_sizes() -> None:
    assert validate_frame(_frame_20ms()) is True
    assert validate_frame(b"") is False
    assert validate_frame(b"\x00") is False
    assert validate_frame(b"\x00" * 3201) is False
    policy = _policy()
    assert policy.on_frame(b"").bad_frame is True
    assert policy.on_frame(b"\x01").bad_frame is True
    assert policy.on_frame(b"\x00" * 3201).bad_frame is True


def test_handsfree_preroll_start_offset() -> None:
    policy = _policy(preroll_ms=300, vad_min_segment_ms=400, min_utterance_ms=100)
    for _ in range(5):
        policy.on_frame(_frame_20ms(), vad_event=None)
    assert policy.stream_ms == 100
    policy.on_frame(
        _frame_20ms(loud=True),
        vad_event=VADEvent(kind="speech_start", offset_ms=40),
    )
    for _ in range(24):
        policy.on_frame(_frame_20ms(loud=True), vad_event=None)
    end = policy.on_frame(
        _frame_20ms(loud=True),
        vad_event=VADEvent(kind="speech_end", offset_ms=policy.stream_ms),
    )
    assert end.utterance is not None
    assert end.utterance.started_ms == 40
    assert len(end.utterance.pcm) > 0


def test_short_utterance_discarded() -> None:
    policy = _policy(min_utterance_ms=400)
    policy.on_frame(_frame_20ms(loud=True), vad_event=VADEvent(kind="speech_start", offset_ms=0))
    policy.on_frame(_frame_20ms(loud=True), vad_event=None)
    end = policy.on_frame(
        _frame_20ms(),
        vad_event=VADEvent(kind="speech_end", offset_ms=100),
    )
    assert end.utterance is None


def test_max_utterance_force_end() -> None:
    policy = _policy(max_utterance_ms=500, min_utterance_ms=100)
    policy.set_handsfree(False)
    policy.on_ptt(True)
    utterance = None
    for _ in range(40):
        res = policy.on_frame(_frame_20ms(loud=True))
        if res.utterance is not None:
            utterance = res.utterance
            break
    assert utterance is not None
    assert utterance.ended_ms - utterance.started_ms >= 500


def test_ptt_on_off() -> None:
    policy = _policy()
    policy.set_handsfree(False)
    policy.on_ptt(True)
    for _ in range(25):
        policy.on_frame(_frame_20ms(loud=True))
    done = policy.on_ptt(False)
    assert done.utterance is not None
    assert done.utterance.ended_ms - done.utterance.started_ms >= 400


def test_mode_switch_discards_partial() -> None:
    policy = _policy()
    policy.set_handsfree(False)
    policy.on_ptt(True)
    policy.on_frame(_frame_20ms(loud=True))
    policy.set_handsfree(True)
    done = policy.on_ptt(False)
    assert done.utterance is None
