from __future__ import annotations

import os
from collections.abc import Callable
from dataclasses import dataclass
from typing import Any

from backend.core.errors import ConfigError
from backend.providers.base import ProviderCapabilities
from backend.providers.fake_smoke import (
    SMOKE_LLM_CAPABILITIES,
    smoke_fake_provider,
    smoke_fakes_enabled,
    smoke_stub_asr,
    smoke_stub_vad,
)
from backend.providers.models_config import ProviderRole, parse_ollama_model

ProviderFactoryFn = Callable[[ProviderRole, dict[str, str]], Any]


def provider_entry_key(provider: str, model: str, endpoint: str | None) -> str:
    """Stable ModelManager pool key from (provider, model, endpoint)."""
    ep = endpoint or ""
    return f"{provider}:{model}@{ep}"

OLLAMA_CAPABILITIES = ProviderCapabilities(
    streaming=True,
    structured_output=True,
    seed=True,
    prewarm=True,
)

OPENAI_CAPABILITIES = ProviderCapabilities(
    streaming=True,
    structured_output=True,
    seed=True,
    prewarm=True,
)

PARAKEET_CAPABILITIES = ProviderCapabilities(
    word_timestamps=True,
    word_confidence=True,
    verbatim=False,
    audio_in=True,
)

WAV2VEC2_CAPABILITIES = ProviderCapabilities(
    word_timestamps=True,
    word_confidence=True,
    verbatim=True,
    audio_in=True,
)


def asr_capability_fallbacks(caps: ProviderCapabilities) -> list[str]:
    fallbacks: list[str] = []
    if not caps.verbatim:
        fallbacks.append("verbatim")
    if not caps.word_confidence:
        fallbacks.append("word_confidence")
    return fallbacks

KOKORO_CAPABILITIES = ProviderCapabilities(
    audio_out=True,
    voices=True,
)

SILERO_CAPABILITIES = ProviderCapabilities(
    audio_in=True,
)


@dataclass
class _RegistryEntry:
    factory: ProviderFactoryFn
    capabilities: ProviderCapabilities


class ProviderRegistry:
    def __init__(self) -> None:
        self._entries: dict[str, _RegistryEntry] = {}

    def register(
        self,
        name: str,
        factory: ProviderFactoryFn,
        capabilities: ProviderCapabilities,
    ) -> None:
        key = name.strip().lower()
        if not key:
            raise ConfigError("provider name must be non-empty")
        if key in self._entries:
            raise ConfigError(f"provider {name!r} already registered")
        self._entries[key] = _RegistryEntry(factory=factory, capabilities=capabilities)

    def get_factory(self, name: str) -> ProviderFactoryFn:
        key = name.strip().lower()
        try:
            return self._entries[key].factory
        except KeyError as exc:
            raise ConfigError(f"unknown provider {name!r}") from exc

    def get_capabilities(self, name: str) -> ProviderCapabilities:
        key = name.strip().lower()
        try:
            return self._entries[key].capabilities
        except KeyError as exc:
            raise ConfigError(f"unknown provider {name!r}") from exc

    def known_names(self) -> frozenset[str]:
        return frozenset(self._entries)


_DEFAULT_REGISTRY: ProviderRegistry | None = None


def _secrets_for_role(role_cfg: ProviderRole, environ: dict[str, str]) -> dict[str, str]:
    out: dict[str, str] = {}
    if role_cfg.credentials_env:
        val = environ.get(role_cfg.credentials_env, "").strip()
        if val:
            out[role_cfg.credentials_env] = val
    return out


def _environ_snapshot() -> dict[str, str]:
    return dict(os.environ)


def _factory_fake(role_cfg: ProviderRole, secrets: dict[str, str]) -> Any:
    return smoke_fake_provider(role_cfg, secrets, environ=_environ_snapshot())


def _factory_ollama(role_cfg: ProviderRole, secrets: dict[str, str]) -> Any:
    _ = secrets
    from backend.providers.llm_ollama import OllamaLlmProvider

    base_url = role_cfg.endpoint or "http://127.0.0.1:11434"
    model = parse_ollama_model(role_cfg.model)
    return OllamaLlmProvider(base_url=base_url, model=model)


def _factory_openai(role_cfg: ProviderRole, secrets: dict[str, str]) -> Any:
    from backend.providers.llm_openai import OpenAICompatibleLlmProvider
    from backend.providers.llm_select import _openai_role_endpoint

    endpoint = _openai_role_endpoint(role_cfg)
    api_key = ""
    if role_cfg.credentials_env:
        api_key = secrets.get(role_cfg.credentials_env, "").strip()
    if not api_key:
        api_key = secrets.get("OPENAI_API_KEY", "").strip()
    if not api_key:
        raise ConfigError("OPENAI_API_KEY is required for openai provider")
    return OpenAICompatibleLlmProvider(
        base_url=endpoint,
        api_key=api_key,
        model=role_cfg.model,
    )


def _factory_parakeet(role_cfg: ProviderRole, secrets: dict[str, str]) -> Any:
    _ = secrets
    env = _environ_snapshot()
    if (
        env.get("ENGLISH_COACH_PROFILE", "").strip() == "hosted"
        and smoke_fakes_enabled(env)
    ):
        return smoke_stub_asr(role_cfg)
    from backend.providers.asr_parakeet import ParakeetAsrProvider

    return ParakeetAsrProvider(role_cfg=role_cfg)


def _factory_kokoro(role_cfg: ProviderRole, secrets: dict[str, str]) -> Any:
    _ = secrets
    from backend.providers.tts_kokoro import KokoroTtsProvider

    return KokoroTtsProvider(role_cfg=role_cfg)


def _factory_silero(role_cfg: ProviderRole, secrets: dict[str, str]) -> Any:
    _ = secrets
    env = _environ_snapshot()
    if (
        env.get("ENGLISH_COACH_PROFILE", "").strip() == "hosted"
        and smoke_fakes_enabled(env)
    ):
        return smoke_stub_vad(role_cfg)
    from backend.providers.vad_silero import SileroVadProvider, vad_config_from_role

    return SileroVadProvider(config=vad_config_from_role(role_cfg))


def _factory_wav2vec2_worker(role_cfg: ProviderRole, secrets: dict[str, str]) -> Any:
    _ = secrets
    from backend.models_mgr.workers.client import AsrWorkerClient

    return AsrWorkerClient(role_cfg=role_cfg)


def _build_default_registry() -> ProviderRegistry:
    reg = ProviderRegistry()
    reg.register("ollama", _factory_ollama, OLLAMA_CAPABILITIES)
    reg.register("openai", _factory_openai, OPENAI_CAPABILITIES)
    reg.register("fake", _factory_fake, SMOKE_LLM_CAPABILITIES)
    reg.register("parakeet", _factory_parakeet, PARAKEET_CAPABILITIES)
    reg.register("kokoro", _factory_kokoro, KOKORO_CAPABILITIES)
    reg.register("silero", _factory_silero, SILERO_CAPABILITIES)
    reg.register("wav2vec2_worker", _factory_wav2vec2_worker, WAV2VEC2_CAPABILITIES)
    return reg


def create_provider_registry() -> ProviderRegistry:
    """New registry with default local factories (for tests)."""
    return _build_default_registry()


def default_provider_registry() -> ProviderRegistry:
    global _DEFAULT_REGISTRY
    if _DEFAULT_REGISTRY is None:
        _DEFAULT_REGISTRY = _build_default_registry()
    return _DEFAULT_REGISTRY


def register(
    name: str,
    factory: ProviderFactoryFn,
    capabilities: ProviderCapabilities,
) -> None:
    default_provider_registry().register(name, factory, capabilities)


def resolve_secrets(
    role_cfg: ProviderRole,
    environ: dict[str, str] | None = None,
) -> dict[str, str]:
    env = dict(os.environ) if environ is None else dict(environ)
    secrets = _secrets_for_role(role_cfg, env)
    if env.get("OPENAI_API_KEY", "").strip():
        secrets["OPENAI_API_KEY"] = env["OPENAI_API_KEY"].strip()
    return secrets