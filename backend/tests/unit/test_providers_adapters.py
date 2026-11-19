from __future__ import annotations

import asyncio
import json
import struct
from pathlib import Path

import httpx
import pytest

from backend.app.core.errors import ProviderTimeout, ProviderUnavailable
from backend.app.providers.asr_parakeet import ParakeetAsrProvider
from backend.app.providers.asr_wav2vec2 import Wav2Vec2AsrProvider
from backend.app.providers.base import ASRProvider, LLMOptions, Msg, TTSProvider, VADProvider
from backend.app.providers.llm_ollama import OllamaLlmProvider, validate_ollama_base_url
from backend.app.providers.models_config import load_models_roles, parse_ollama_model
from backend.app.providers.tts_kokoro import KokoroTtsProvider
from backend.app.providers.util import pcm16_to_float32
from backend.app.providers.vad_silero import SileroVadProvider, VadConfig


def test_protocol_instance_without_loading_models() -> None:
    assert isinstance(ParakeetAsrProvider(model_dir=Path("/nonexistent")), ASRProvider)
    assert isinstance(Wav2Vec2AsrProvider(model_dir=Path("/nonexistent")), ASRProvider)
    assert isinstance(KokoroTtsProvider(models_root=Path("/tmp")), TTSProvider)
    assert isinstance(SileroVadProvider(models_root=Path("/tmp")), VADProvider)


def test_models_config_parses_ollama_ref() -> None:
    roles = load_models_roles()
    assert roles.conversation_llm == "qwen3:4b-instruct"
    assert roles.tts_default_voice == "af_sarah"
    assert parse_ollama_model("ollama:qwen3:4b-instruct") == "qwen3:4b-instruct"
    assert roles.vad.hangover_ms == 2000
    assert roles.vad.min_segment_ms == 400
    assert roles.vad.threshold == 0.5


def test_resolve_models_root_data_dir_beats_env(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    from backend.app.providers.util import resolve_models_root

    explicit = tmp_path / "data"
    monkeypatch.setenv("ENGLISH_COACH_MODELS_DIR", "/tmp/should-not-win")
    assert resolve_models_root(data_dir=explicit) == explicit / "models"


def test_pcm16_to_float32_roundtrip_shape() -> None:
    pcm = struct.pack("<hh", 16384, -16384)
    audio, n = pcm16_to_float32(pcm)
    assert n == 2
    assert float(audio[0]) == pytest.approx(0.5, abs=0.01)


def test_loopback_url_validation_rejects_remote() -> None:
    with pytest.raises(ValueError, match="loopback"):
        validate_ollama_base_url("http://example.com:11434")
    assert validate_ollama_base_url("http://127.0.0.1:11434") == "http://127.0.0.1:11434"


def test_ollama_think_false_and_non_stream() -> None:
    async def _run() -> None:
        captured: dict = {}

        def handler(request: httpx.Request) -> httpx.Response:
            captured["body"] = json.loads(request.content)
            return httpx.Response(
                200,
                json={"message": {"content": "hello"}, "done": True},
            )

        transport = httpx.MockTransport(handler)
        async with httpx.AsyncClient(
            transport=transport, base_url="http://127.0.0.1:11434"
        ) as client:
            llm = OllamaLlmProvider(client=client, model="qwen3:4b-instruct", timeout_s=5.0)
            out = await llm.chat(
                [Msg(role="user", content="Hi")],
                schema={"type": "object"},
                stream=False,
                options=LLMOptions(temperature=0.0, num_predict=4),
            )
        assert out == "hello"
        assert captured["body"]["think"] is False
        assert captured["body"]["format"] == {"type": "object"}

    asyncio.run(_run())


def test_ollama_stream_yields_tokens() -> None:
    async def _run() -> None:
        payload = (
            json.dumps({"message": {"content": "Hel"}, "done": False})
            + "\n"
            + json.dumps({"message": {"content": "lo"}, "done": True})
            + "\n"
        )

        def handler(request: httpx.Request) -> httpx.Response:
            body = json.loads(request.content)
            assert body["stream"] is True
            assert body["think"] is False
            return httpx.Response(200, content=payload.encode())

        transport = httpx.MockTransport(handler)
        base = "http://127.0.0.1:11434"
        async with httpx.AsyncClient(transport=transport, base_url=base) as client:
            llm = OllamaLlmProvider(client=client, model="m", timeout_s=5.0)
            stream = await llm.chat(
                [Msg(role="user", content="x")],
                stream=True,
                options=LLMOptions(),
            )
            parts = [p async for p in stream]  # type: ignore[union-attr]
        assert parts == ["Hel", "lo"]

    asyncio.run(_run())


def test_ollama_read_timeout_non_stream() -> None:
    async def _run() -> None:
        def handler(request: httpx.Request) -> httpx.Response:
            raise httpx.ReadTimeout("slow", request=request)

        transport = httpx.MockTransport(handler)
        base = "http://127.0.0.1:11434"
        async with httpx.AsyncClient(transport=transport, base_url=base) as client:
            llm = OllamaLlmProvider(client=client, model="m", timeout_s=5.0)
            with pytest.raises(ProviderTimeout):
                await llm.chat([Msg(role="user", content="x")], options=LLMOptions())

    asyncio.run(_run())


def test_ollama_read_timeout_stream() -> None:
    async def _run() -> None:
        def handler(request: httpx.Request) -> httpx.Response:
            raise httpx.ReadTimeout("slow", request=request)

        transport = httpx.MockTransport(handler)
        base = "http://127.0.0.1:11434"
        async with httpx.AsyncClient(transport=transport, base_url=base) as client:
            llm = OllamaLlmProvider(client=client, model="m", timeout_s=5.0)
            stream = await llm.chat(
                [Msg(role="user", content="x")],
                stream=True,
                options=LLMOptions(),
            )
            with pytest.raises(ProviderTimeout):
                async for _ in stream:  # type: ignore[union-attr]
                    pass

    asyncio.run(_run())


def test_ollama_stream_resets_stats_without_done_chunk() -> None:
    async def _run() -> None:
        payload = json.dumps({"message": {"content": "tok"}, "done": False}) + "\n"

        def handler(request: httpx.Request) -> httpx.Response:
            return httpx.Response(200, content=payload.encode())

        transport = httpx.MockTransport(handler)
        base = "http://127.0.0.1:11434"
        async with httpx.AsyncClient(transport=transport, base_url=base) as client:
            llm = OllamaLlmProvider(client=client, model="m", timeout_s=5.0)
            llm.last_stream_stats = {"prompt_eval_count": 99, "eval_count": 99}
            stream = await llm.chat(
                [Msg(role="user", content="x")],
                stream=True,
                options=LLMOptions(),
            )
            parts = [p async for p in stream]  # type: ignore[union-attr]
        assert parts == ["tok"]
        assert llm.last_stream_stats is None

    asyncio.run(_run())


def test_run_with_timeout_raises_provider_timeout() -> None:
    async def _run() -> None:
        from backend.app.providers.util import run_with_timeout

        with pytest.raises(ProviderTimeout):
            await run_with_timeout(asyncio.sleep(0.2), 0.05, label="sleep")

    asyncio.run(_run())


def test_provider_timeout_on_asr() -> None:
    class SlowAsr(ParakeetAsrProvider):
        def _transcribe_sync(self, pcm16: bytes, sr: int):  # type: ignore[override]
            import time

            time.sleep(0.2)
            return super()._transcribe_sync(pcm16, sr)

    async def _run() -> None:
        provider = SlowAsr(model_dir=Path("/missing"), timeout_s=0.05)
        pcm = struct.pack("<" + "h" * 160, *([0] * 160))
        with pytest.raises((ProviderTimeout, ProviderUnavailable)):
            await provider.transcribe(pcm)

    asyncio.run(_run())


def test_parakeet_missing_model_unavailable(tmp_path: Path) -> None:
    provider = ParakeetAsrProvider(model_dir=tmp_path / "parakeet", timeout_s=1.0)
    pcm = struct.pack("<" + "h" * 160, *([0] * 160))

    async def _run() -> None:
        with pytest.raises(ProviderUnavailable):
            await provider.transcribe(pcm)

    asyncio.run(_run())


def test_vad_min_segment_with_injected_backend() -> None:
    class FlakyVad:
        def __init__(self) -> None:
            self._speech = False
            self._ticks = 0

        def accept_waveform(self, samples: object) -> None:
            self._ticks += 1
            # two ticks speech, then silence
            self._speech = self._ticks <= 2

        def is_speech_detected(self) -> bool:
            return self._speech

    backend = FlakyVad()
    vad = SileroVadProvider(
        config=VadConfig(hangover_ms=10, min_segment_ms=400),
        backend=backend,
    )
    frame = struct.pack("<" + "h" * 320, *([1000] * 320))  # 20 ms
    assert vad.feed(frame) is None
    vad.feed(frame)
    assert vad.feed(frame) is None  # short blip → no start/end

    backend2 = FlakyVad()
    vad2 = SileroVadProvider(
        config=VadConfig(hangover_ms=10, min_segment_ms=20),
        backend=backend2,
    )
    start = vad2.feed(frame)
    assert start is not None and start.kind == "speech_start"
    vad2.feed(frame)
    end = vad2.feed(frame)
    assert end is not None and end.kind == "speech_end"


def test_silero_reset_keeps_injected_backend() -> None:
    class BackendWithReset:
        def __init__(self) -> None:
            self.reset_calls = 0
            self._speech = False

        def accept_waveform(self, samples: object) -> None:
            self._speech = True

        def is_speech_detected(self) -> bool:
            return self._speech

        def reset(self) -> None:
            self.reset_calls += 1
            self._speech = False

    backend = BackendWithReset()
    vad = SileroVadProvider(config=VadConfig(hangover_ms=10, min_segment_ms=20), backend=backend)
    assert vad._backend is backend
    vad.reset()
    assert backend.reset_calls == 1
    assert vad._backend is backend


def test_silero_missing_model_unavailable(tmp_path: Path) -> None:
    vad = SileroVadProvider(models_root=tmp_path)
    frame = struct.pack("<" + "h" * 320, *([0] * 320))
    with pytest.raises(ProviderUnavailable, match="Silero VAD model missing"):
        vad.feed(frame)
