from __future__ import annotations

import textwrap
from pathlib import Path

import pytest

from backend.core.errors import ConfigError
from backend.models_mgr.registry import build_entry_keys, default_registry, load_manager_yaml
from backend.providers.llm_openai import OpenAICompatibleLlmProvider
from backend.providers.models_config import ProviderRole
from backend.providers.provider_registry import (
    PARAKEET_CAPABILITIES,
    ProviderRegistry,
    create_provider_registry,
    default_provider_registry,
    provider_entry_key,
    resolve_secrets,
)


def test_factory_openai_uses_role_model_endpoint_and_credentials_env() -> None:
    role = ProviderRole(
        provider="openai",
        model="gpt-4o",
        endpoint="https://api.openai.com/v1",
        credentials_env="CUSTOM_OPENAI_KEY",
        est_rss_mb=1,
        options={},
    )
    factory = default_provider_registry().get_factory("openai")
    secrets = resolve_secrets(role, environ={"CUSTOM_OPENAI_KEY": "sk-from-role"})
    provider = factory(role, secrets)
    assert isinstance(provider, OpenAICompatibleLlmProvider)
    assert provider._model == "gpt-4o"
    assert provider._base_url == "https://api.openai.com/v1"


def test_provider_entry_key_includes_provider_model_endpoint() -> None:
    a = provider_entry_key("ollama", "qwen3:4b-instruct", "http://127.0.0.1:11434")
    b = provider_entry_key("ollama", "qwen3:4b-instruct", "http://127.0.0.1:11434")
    c = provider_entry_key("openai", "gpt-4o-mini", "https://api.openai.com/v1")
    assert a == b
    assert a != c
    assert "parakeet" in provider_entry_key("parakeet", "m1", None)
    assert "kokoro" in provider_entry_key("kokoro", "m2", None)
    assert provider_entry_key("parakeet", "m1", None) != provider_entry_key(
        "kokoro", "m1", None
    )


def test_build_entry_keys_shares_llm_when_identical() -> None:
    from backend.providers.models_config import ProviderRole

    conv = ProviderRole(
        provider="ollama",
        model="qwen3:4b-instruct",
        endpoint="http://127.0.0.1:11434",
        est_rss_mb=1,
        options={"num_ctx": 4096},
    )
    ana_same = conv.model_copy()
    keys = build_entry_keys(
        {
            "conversation_llm": conv,
            "analysis_llm": ana_same,
            "asr_a": ProviderRole(
                provider="parakeet", model="p1", est_rss_mb=1, options={}
            ),
            "asr_b": ProviderRole(
                provider="wav2vec2_worker", model="w1", est_rss_mb=1, options={}
            ),
            "tts_coach": ProviderRole(
                provider="kokoro", model="k1", est_rss_mb=1, options={}
            ),
            "vad": ProviderRole(provider="silero", model="v1", est_rss_mb=1, options={}),
        }
    )
    assert keys["conversation_llm"] == keys["analysis_llm"]
    assert keys["conversation_llm"] == provider_entry_key(
        "ollama", "qwen3:4b-instruct", "http://127.0.0.1:11434"
    )
    assert keys["asr_a"] != keys["vad"]


def test_build_entry_keys_differs_when_analysis_model_differs() -> None:
    from backend.providers.models_config import ProviderRole

    conv = ProviderRole(
        provider="ollama",
        model="qwen3:4b-instruct",
        endpoint="http://127.0.0.1:11434",
        est_rss_mb=1,
        options={"num_ctx": 4096},
    )
    ana = ProviderRole(
        provider="ollama",
        model="other:7b",
        endpoint="http://127.0.0.1:11434",
        est_rss_mb=1,
        options={"num_ctx": 4096, "temperature": [0.0]},
    )
    keys = build_entry_keys(
        {
            "conversation_llm": conv,
            "analysis_llm": ana,
            "asr_a": ProviderRole(
                provider="parakeet", model="p1", est_rss_mb=1, options={}
            ),
            "asr_b": ProviderRole(
                provider="wav2vec2_worker", model="w1", est_rss_mb=1, options={}
            ),
            "tts_coach": ProviderRole(
                provider="kokoro", model="k1", est_rss_mb=1, options={}
            ),
            "vad": ProviderRole(provider="silero", model="v1", est_rss_mb=1, options={}),
        }
    )
    assert keys["conversation_llm"] != keys["analysis_llm"]


def test_unknown_provider_fails_closed(tmp_path: Path) -> None:
    yaml_text = textwrap.dedent(
        """
        version: 2
        budgets_mb:
          live_stack_target: 6500
          analysis_sequential_max: 5000
        roles:
          conversation_llm:
            provider: not_a_real_provider
            model: x
            est_rss_mb: 1
            options: {num_ctx: 4096}
          analysis_llm:
            provider: ollama
            model: x
            endpoint: http://127.0.0.1:11434
            est_rss_mb: 1
            options: {temperature: [0.0]}
          asr_a: {provider: parakeet, model: p, est_rss_mb: 1}
          asr_b: {provider: wav2vec2_worker, model: w, est_rss_mb: 1}
          tts_coach: {provider: kokoro, model: k, est_rss_mb: 1, options: {voice: af_sarah}}
          vad: {provider: silero, model: v, est_rss_mb: 1}
        """
    )
    path = tmp_path / "models.yaml"
    path.write_text(yaml_text, encoding="utf-8")
    with pytest.raises(ConfigError, match="not_a_real_provider"):
        default_registry(path)


def test_fake_provider_via_registry_and_config(tmp_path: Path) -> None:
    created: list[object] = []

    def fake_factory(role_cfg, secrets):  # type: ignore[no-untyped-def]
        _ = secrets

        class Fake:
            name = role_cfg.model

            def load(self) -> None:
                pass

            def unload(self) -> None:
                pass

        inst = Fake()
        created.append(inst)
        return inst

    preg = create_provider_registry()
    preg.register("fake_asr", fake_factory, PARAKEET_CAPABILITIES)

    yaml_text = textwrap.dedent(
        """
        version: 2
        budgets_mb:
          live_stack_target: 6500
          analysis_sequential_max: 5000
        roles:
          conversation_llm:
            provider: ollama
            model: qwen3:4b-instruct
            endpoint: http://127.0.0.1:11434
            est_rss_mb: 1
            options: {num_ctx: 4096}
          analysis_llm:
            provider: ollama
            model: qwen3:4b-instruct
            endpoint: http://127.0.0.1:11434
            est_rss_mb: 1
            options: {temperature: [0.0]}
          asr_a: {provider: fake_asr, model: fake-model-id, est_rss_mb: 1}
          asr_b: {provider: wav2vec2_worker, model: w, est_rss_mb: 1}
          tts_coach: {provider: kokoro, model: k, est_rss_mb: 1, options: {voice: af_sarah}}
          vad: {provider: silero, model: v, est_rss_mb: 1}
        """
    )
    path = tmp_path / "models.yaml"
    path.write_text(yaml_text, encoding="utf-8")
    reg = default_registry(path, provider_registry=preg)
    provider = reg.create("asr_a")
    assert provider.name == "fake-model-id"
    assert len(created) == 1


def test_load_manager_yaml_entry_keys_match_shipped_config() -> None:
    cfg = load_manager_yaml()
    shared = provider_entry_key(
        "ollama", "qwen3:4b-instruct", "http://127.0.0.1:11434"
    )
    assert cfg.entry_keys["conversation_llm"] == shared
    assert cfg.entry_keys["analysis_llm"] == shared
    assert cfg.entry_keys["asr_a"] == provider_entry_key(
        "parakeet", "sherpa-parakeet-tdt-0.6b-v2-int8", None
    )


def test_register_duplicate_raises() -> None:
    reg = ProviderRegistry()

    def f(_role_cfg, _secrets):  # type: ignore[no-untyped-def]
        return object()

    from backend.providers.base import ProviderCapabilities

    caps = ProviderCapabilities()
    reg.register("once", f, caps)
    with pytest.raises(ConfigError, match="already registered"):
        reg.register("once", f, caps)