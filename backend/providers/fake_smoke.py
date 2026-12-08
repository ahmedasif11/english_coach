from __future__ import annotations

import os
import struct
from collections.abc import AsyncIterator
from typing import Any

from backend.core.errors import ConfigError
from backend.providers.base import LLMOptions, Msg, ProviderCapabilities
from backend.providers.fakes import FakeASR, FakeVAD
from backend.providers.models_config import ProviderRole

SMOKE_FAKES_ENV = "ENGLISH_COACH_SMOKE_FAKES"
PROFILE_ENV = "ENGLISH_COACH_PROFILE"
SMOKE_LLM_REPLY = "Smoke coach reply."
SMOKE_TTS_SAMPLE_RATE = 24_000
SMOKE_PCM_CHUNK_SAMPLES = 480  # 20 ms at 24 kHz (pcm16_24k)

SMOKE_LLM_CAPABILITIES = ProviderCapabilities(
    streaming=True,
    structured_output=False,
    seed=False,
    prewarm=False,
)

SMOKE_TTS_CAPABILITIES = ProviderCapabilities(
    audio_out=True,
    voices=True,
)

_FORBIDDEN_FAKE_ROLES = frozenset({"analysis_llm", "asr_b"})


def smoke_fakes_enabled(environ: dict[str, str] | None = None) -> bool:
    env = dict(os.environ) if environ is None else dict(environ)
    return env.get(SMOKE_FAKES_ENV, "").strip() in ("1", "true", "yes", "TRUE", "YES")


def _profile_from_environ(environ: dict[str, str]) -> str:
    raw = environ.get(PROFILE_ENV, "local-offline").strip()
    return raw or "local-offline"


def validate_smoke_fake_configuration(
    role_configs: dict[str, ProviderRole],
    *,
    environ: dict[str, str] | None = None,
) -> None:
    """ADR-020: gate fake provider names and ENGLISH_COACH_SMOKE_FAKES."""
    env = dict(os.environ) if environ is None else dict(environ)
    profile = _profile_from_environ(env)
    enabled = smoke_fakes_enabled(env)

    if profile == "local-offline" and enabled:
        raise ConfigError(
            f"{SMOKE_FAKES_ENV} is not allowed when profile is local-offline"
        )

    uses_fake = False
    for role, role_cfg in role_configs.items():
        yaml_provider = role_cfg.provider.strip().lower()
        if yaml_provider == "fake":
            uses_fake = True
        if role in _FORBIDDEN_FAKE_ROLES and yaml_provider == "fake":
            raise ConfigError(f"provider fake is not allowed for role {role!r}")

    if uses_fake:
        if profile != "hosted":
            raise ConfigError("provider fake requires profile hosted")
        if not enabled:
            raise ConfigError(
                f"provider fake requires {SMOKE_FAKES_ENV}=1 when profile is hosted"
            )


def assert_smoke_fake_runtime(environ: dict[str, str] | None = None) -> None:
    env = dict(os.environ) if environ is None else dict(environ)
    profile = _profile_from_environ(env)
    if profile != "hosted" or not smoke_fakes_enabled(env):
        raise ConfigError(
            f"provider fake is only available when profile is hosted and "
            f"{SMOKE_FAKES_ENV}=1"
        )


class SmokeFakeLlm:
    """Fixed coach sentence; no sockets."""

    async def chat(
        self,
        messages: list[Msg],
        *,
        schema: dict | None = None,
        stream: bool = False,
        options: LLMOptions,
    ) -> str | AsyncIterator[str]:
        _ = messages, schema, options
        if schema is not None:
            raise ConfigError("fake conversation LLM does not support structured output")
        if stream:

            async def _gen() -> AsyncIterator[str]:
                yield SMOKE_LLM_REPLY

            return _gen()
        return SMOKE_LLM_REPLY

    async def prewarm(
        self,
        messages: list[Msg],
        *,
        options: LLMOptions | None = None,
    ) -> None:
        _ = messages, options


class SmokeFakeTts:
    sample_rate: int = SMOKE_TTS_SAMPLE_RATE

    def load(self) -> None:
        return None

    def unload(self) -> None:
        return None

    async def synthesize(
        self,
        text: str,
        *,
        voice: str,
        speed: float = 1.0,
    ) -> AsyncIterator[bytes]:
        _ = text, voice, speed
        n = SMOKE_PCM_CHUNK_SAMPLES
        yield struct.pack("<" + "h" * n, *([0] * n))


class SmokeStubVad(FakeVAD):
    def load(self) -> None:
        return None

    def unload(self) -> None:
        return None


class SmokeStubAsr(FakeASR):
    def load(self) -> None:
        return None

    def unload(self) -> None:
        return None


def smoke_stub_vad(role_cfg: ProviderRole) -> SmokeStubVad:
    opts = role_cfg.options
    return SmokeStubVad(
        min_segment_ms=int(opts.get("min_segment_ms") or 400),
        hangover_ms=int(opts.get("hangover_ms") or 2000),
    )


def smoke_stub_asr(role_cfg: ProviderRole) -> SmokeStubAsr:
    return SmokeStubAsr(text="hello", verbatim=False)


def smoke_fake_provider(
    role_cfg: ProviderRole,
    secrets: dict[str, str],
    *,
    environ: dict[str, str] | None = None,
) -> Any:
    assert_smoke_fake_runtime(environ)
    _ = secrets
    if role_cfg.provider.strip().lower() != "fake":
        raise ConfigError("smoke_fake_provider called for non-fake role config")
    model = role_cfg.model.strip().lower()
    if model.startswith("smoke-tts"):
        return SmokeFakeTts()
    return SmokeFakeLlm()