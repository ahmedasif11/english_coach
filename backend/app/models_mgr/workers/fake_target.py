"""Deterministic ASR worker targets for unit tests (no torch)."""

from __future__ import annotations

import time

from backend.app.providers.base import Transcript, Word
from backend.app.providers.util import pcm16_duration_ms


class FakeWorkerAsr:
    name = "fake-worker-asr"

    def __init__(self, *, transcribe_delay_s: float = 0.0) -> None:
        self._delay = transcribe_delay_s
        self.load_calls = 0
        self.unload_calls = 0

    def load(self) -> None:
        self.load_calls += 1

    def unload(self) -> None:
        self.unload_calls += 1

    def transcribe_pcm(self, pcm16: bytes, sr: int) -> Transcript:
        if self._delay > 0:
            time.sleep(self._delay)
        duration_ms = pcm16_duration_ms(pcm16, sr)
        text = f"pcm_{len(pcm16)}"
        words = [
            Word(text=text, start_ms=0, end_ms=max(1, duration_ms), conf=0.9),
        ]
        return Transcript(
            text=text,
            words=words,
            avg_conf=0.9,
            model=self.name,
            verbatim=True,
        )


def factory() -> FakeWorkerAsr:
    return FakeWorkerAsr()


def slow_factory() -> FakeWorkerAsr:
    return FakeWorkerAsr(transcribe_delay_s=3.0)
