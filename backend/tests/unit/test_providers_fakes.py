from __future__ import annotations

import asyncio
import struct
from collections.abc import AsyncIterator

from backend.app.providers.base import (
    ASRProvider,
    LLMOptions,
    LLMProvider,
    Msg,
    TTSProvider,
    VADProvider,
)
from backend.app.providers.fakes import FakeASR, FakeLLM, FakeTTS, FakeVAD


def test_fake_asr_protocol_and_hints() -> None:
    async def _run() -> None:
        fake = FakeASR(text="hello there", verbatim=True)
        assert isinstance(fake, ASRProvider)
        pcm = struct.pack("<" + "h" * 3200, *([0] * 3200))
        tr = await fake.transcribe(pcm, hints=["hmm"])
        assert tr.text == "hello there"
        assert tr.verbatim is True
        assert tr.words[0].text == "hello"
        assert fake.last_hints == ["hmm"]

    asyncio.run(_run())


def test_fake_tts_yields_pcm16_chunks() -> None:
    async def _run() -> None:
        fake = FakeTTS()
        assert isinstance(fake, TTSProvider)
        stream = fake.synthesize("One. Two!", voice="af_sarah", speed=1.0)
        chunks: list[bytes] = []
        async for chunk in stream:
            assert isinstance(chunk, bytes)
            assert len(chunk) % 2 == 0
            chunks.append(chunk)
        assert len(chunks) >= 2

    asyncio.run(_run())


def test_fake_llm_stream_and_schema() -> None:
    async def _run() -> None:
        fake = FakeLLM()
        assert isinstance(fake, LLMProvider)
        opts = LLMOptions(temperature=0.1, num_predict=8)
        out = await fake.chat(
            [Msg(role="user", content="ping")],
            schema={"type": "object"},
            stream=False,
            options=opts,
        )
        assert out == '{"ok":true}'
        stream = await fake.chat([Msg(role="user", content="a b")], stream=True, options=opts)
        assert isinstance(stream, AsyncIterator)
        parts = [p async for p in stream]
        assert "".join(parts).strip() == "a b"
        await fake.prewarm([Msg(role="system", content="warm")])

    asyncio.run(_run())


def test_fake_vad_energy_and_script() -> None:
    fake = FakeVAD(energy_threshold=100, min_segment_ms=40, hangover_ms=30)
    assert isinstance(fake, VADProvider)
    quiet = struct.pack("<" + "h" * 320, *([0] * 320))
    loud = struct.pack("<" + "h" * 320, *([5000] * 320))
    assert fake.feed(quiet) is None
    assert fake.feed(loud) is None
    evt = fake.feed(loud)
    assert evt is not None and evt.kind == "speech_start"
    fake.feed(loud)
    assert fake.feed(quiet) is None
    end = fake.feed(quiet)
    assert end is not None and end.kind == "speech_end"


def test_fake_vad_short_segment_filtered() -> None:
    fake = FakeVAD(energy_threshold=50, min_segment_ms=400, hangover_ms=30)
    loud = struct.pack("<" + "h" * 160, *([3000] * 160))  # 10 ms
    quiet = struct.pack("<" + "h" * 160, *([0] * 160))
    assert fake.feed(loud) is None
    assert fake.feed(quiet) is None
