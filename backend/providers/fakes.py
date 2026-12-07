from __future__ import annotations

import re
import struct
from collections.abc import AsyncIterator, Iterator

from backend.core.errors import ProviderUnavailable
from backend.providers.base import LLMOptions, Msg, Transcript, Usage, VADEvent, Word
from backend.providers.vad_segment import VadSegmentTracker


class FakeASR:
    name = "fake-asr"

    def __init__(self, *, text: str = "hello world", verbatim: bool = False) -> None:
        self._text = text
        self._verbatim = verbatim
        self.last_hints: list[str] | None = None

    async def transcribe(
        self,
        pcm16: bytes,
        sr: int = 16_000,
        *,
        hints: list[str] | None = None,
    ) -> Transcript:
        self.last_hints = hints
        duration_ms = max(1, (len(pcm16) // 2) * 1000 // sr)
        words = [
            Word(text=w, start_ms=0, end_ms=duration_ms, conf=0.95)
            for w in self._text.split()
        ]
        return Transcript(
            text=self._text,
            words=words,
            avg_conf=0.95,
            model=self.name,
            verbatim=self._verbatim,
        )


class FakeTTS:
    sample_rate: int = 24_000

    def __init__(self, *, fail: bool = False, runtime_fail: bool = False) -> None:
        self.fail = fail
        self.runtime_fail = runtime_fail

    async def synthesize(
        self,
        text: str,
        *,
        voice: str,
        speed: float = 1.0,
    ) -> AsyncIterator[bytes]:
        if self.runtime_fail:
            raise RuntimeError("tts runtime failure")
        if self.fail:
            raise ProviderUnavailable("tts failed")
        sentences = [s.strip() for s in re.split(r"[.!?]+", text) if s.strip()]
        if not sentences:
            sentences = [text or " "]
        for sentence in sentences:
            n = max(160, len(sentence) * 80)
            base = hash((voice, speed, sentence)) & 0xFFFF
            vals = [(base + i) % 997 - 498 for i in range(n)]
            yield struct.pack("<" + "h" * n, *vals)


class FakeLLM:
    def __init__(self) -> None:
        self.last_messages: list[Msg] | None = None
        self.last_schema: dict | None = None
        self.last_options: LLMOptions | None = None
        self.last_usage: Usage | None = None
        self.prewarm_calls: int = 0
        self.last_prewarm_options: LLMOptions | None = None

    async def chat(
        self,
        messages: list[Msg],
        *,
        schema: dict | None = None,
        stream: bool = False,
        options: LLMOptions,
    ) -> str | AsyncIterator[str]:
        self.last_messages = list(messages)
        self.last_schema = schema
        self.last_options = options
        content = " ".join(m.content for m in messages if m.role == "user") or "ok"
        if schema is not None:
            content = '{"ok":true}'
        if stream:

            async def _gen() -> AsyncIterator[str]:
                for part in content.split():
                    yield part + " "

            self.last_usage = Usage(
                input_tokens=1,
                output_tokens=len(content.split()),
                characters=len(content),
            )
            return _gen()
        return content

    async def prewarm(
        self,
        messages: list[Msg],
        *,
        options: LLMOptions | None = None,
    ) -> None:
        self.last_messages = list(messages)
        self.last_prewarm_options = options
        self.prewarm_calls += 1


class ScriptedFakeLLM(FakeLLM):
    """Deterministic streamed LLM for conversation unit tests."""

    def __init__(
        self,
        *,
        reply_text: str = "That sounds interesting. What happened next?",
        deltas: list[str] | None = None,
        stream_delays_s: list[float] | None = None,
        fail_calls_before_delta: int = 0,
        fail_after_partial: bool = False,
        fail_kind: str = "unavailable",
    ) -> None:
        super().__init__()
        self.reply_text = reply_text
        self._deltas = deltas
        self._delays = stream_delays_s or []
        self._fail_before = fail_calls_before_delta
        self._fail_after_partial = fail_after_partial
        self._fail_kind = fail_kind
        self._chat_calls = 0

    async def chat(
        self,
        messages: list[Msg],
        *,
        schema: dict | None = None,
        stream: bool = False,
        options: LLMOptions,
    ) -> str | AsyncIterator[str]:
        import asyncio

        from backend.core.errors import ProviderTimeout

        self._chat_calls += 1
        self.last_messages = list(messages)
        self.last_schema = schema
        self.last_options = options
        if self._chat_calls <= self._fail_before:
            if self._fail_kind == "timeout":
                raise ProviderTimeout("slow")
            raise ProviderUnavailable("down")

        if not stream:
            return self.reply_text

        parts = self._deltas
        if parts is None:
            parts = [w + " " for w in self.reply_text.split()]

        async def _gen() -> AsyncIterator[str]:
            emitted = 0
            for i, part in enumerate(parts):
                if i < len(self._delays):
                    await asyncio.sleep(self._delays[i])
                if self._fail_after_partial and emitted > 0:
                    raise ProviderUnavailable("mid stream")
                if part:
                    emitted += 1
                    yield part
            self.last_usage = Usage(
                input_tokens=12,
                output_tokens=max(1, emitted),
                characters=sum(len(p) for p in parts[:emitted]),
            )

        return _gen()

    async def prewarm(
        self,
        messages: list[Msg],
        *,
        options: LLMOptions | None = None,
    ) -> None:
        import asyncio

        await asyncio.sleep(0)
        await super().prewarm(messages, options=options)


class HangingStreamLLM(FakeLLM):
    """Stream that blocks until closed — for first-token timeout tests."""

    def __init__(self) -> None:
        super().__init__()
        self.chat_calls = 0

    async def chat(
        self,
        messages: list[Msg],
        *,
        schema: dict | None = None,
        stream: bool = False,
        options: LLMOptions,
    ) -> str | AsyncIterator[str]:
        import asyncio

        self.chat_calls += 1
        self.last_messages = list(messages)
        self.last_options = options
        if not stream:
            return "ok"

        async def _gen() -> AsyncIterator[str]:
            await asyncio.Event().wait()
            yield "never"  # pragma: no cover

        return _gen()


class FakeVAD:
    """Energy-based or scripted VAD for deterministic tests."""

    def __init__(
        self,
        *,
        energy_threshold: int = 500,
        script: Iterator[VADEvent] | None = None,
        min_segment_ms: int = 400,
        hangover_ms: int = 700,
    ) -> None:
        self._threshold = energy_threshold
        self._script_source = script
        self._script = script
        self._hangover_ms = hangover_ms
        self._min_segment_ms = min_segment_ms
        self.reset_calls = 0
        self._tracker = VadSegmentTracker(
            hangover_ms=hangover_ms,
            min_segment_ms=min_segment_ms,
        )

    def reset(self) -> None:
        self.reset_calls += 1
        self._script = self._script_source
        self._tracker = VadSegmentTracker(
            hangover_ms=self._hangover_ms,
            min_segment_ms=self._min_segment_ms,
        )

    def feed(self, frame: bytes) -> VADEvent | None:
        if self._script is not None:
            try:
                return next(self._script)
            except StopIteration:
                return None

        n = len(frame) // 2
        if n == 0:
            return None
        samples = struct.unpack("<" + "h" * n, frame)
        energy = sum(abs(s) for s in samples) // max(1, n)
        frame_ms = n * 1000 // 16_000
        speech = energy >= self._threshold
        return self._tracker.feed(speech=speech, frame_ms=frame_ms)
