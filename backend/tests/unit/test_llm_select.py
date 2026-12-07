from __future__ import annotations

import pytest

from backend.core.errors import ConfigError
from backend.providers.llm_ollama import OllamaLlmProvider
from backend.providers.llm_openai import OpenAICompatibleLlmProvider
from backend.providers.llm_select import (
    build_llm_provider,
    effective_llm_provider_name,
    llm_egress_hosts,
    llm_entry_key,
    llm_provider_name,
)
from backend.providers.models_config import ProviderRole
from backend.providers.provider_registry import provider_entry_key


def test_default_provider_is_ollama() -> None:
    assert llm_provider_name({}) == "ollama"
    assert llm_provider_name({"ENGLISH_COACH_LLM_PROVIDER": ""}) == "ollama"
    assert llm_provider_name({"ENGLISH_COACH_LLM_PROVIDER": "   "}) == "ollama"


def test_build_default_returns_ollama() -> None:
    provider = build_llm_provider(environ={})
    assert isinstance(provider, OllamaLlmProvider)


def test_openai_without_key_raises() -> None:
    with pytest.raises(ConfigError, match="OPENAI_API_KEY"):
        build_llm_provider(
            environ={"ENGLISH_COACH_LLM_PROVIDER": "openai"},
        )


def test_unknown_provider_raises() -> None:
    with pytest.raises(ConfigError, match="ollama or openai"):
        llm_provider_name({"ENGLISH_COACH_LLM_PROVIDER": "anthropic"})


def test_openai_build_with_key() -> None:
    provider = build_llm_provider(
        environ={
            "ENGLISH_COACH_LLM_PROVIDER": "openai",
            "OPENAI_API_KEY": "sk-test",
        },
    )
    assert isinstance(provider, OpenAICompatibleLlmProvider)


def test_llm_egress_hosts_ollama_empty() -> None:
    assert llm_egress_hosts({}) == ()


def test_llm_egress_hosts_openai_default() -> None:
    hosts = llm_egress_hosts(
        {
            "ENGLISH_COACH_LLM_PROVIDER": "openai",
            "OPENAI_API_KEY": "sk-test",
        }
    )
    assert hosts == ("api.openai.com",)


def test_provider_name_case_insensitive() -> None:
    assert llm_provider_name({"ENGLISH_COACH_LLM_PROVIDER": "OpenAI"}) == "openai"


def test_effective_provider_uses_yaml_when_env_unset() -> None:
    role = ProviderRole(
        provider="openai",
        model="gpt-4o-mini",
        endpoint="https://api.openai.com/v1",
        est_rss_mb=1,
        options={},
    )
    assert effective_llm_provider_name(role, environ={}) == "openai"


def test_llm_entry_key_openai_role_without_env_override() -> None:
    role = ProviderRole(
        provider="openai",
        model="gpt-4o-mini",
        endpoint="https://api.openai.com/v1",
        est_rss_mb=1,
        options={},
    )
    key = llm_entry_key(role, environ={})
    assert key == provider_entry_key("openai", "gpt-4o-mini", "https://api.openai.com/v1")


def test_build_openai_from_yaml_role_fields() -> None:
    role = ProviderRole(
        provider="openai",
        model="gpt-4o",
        endpoint="https://api.openai.com/v1",
        credentials_env="MY_OPENAI_KEY",
        est_rss_mb=1,
        options={},
    )
    provider = build_llm_provider(
        role_cfg=role,
        environ={"MY_OPENAI_KEY": "sk-yaml-role"},
    )
    assert isinstance(provider, OpenAICompatibleLlmProvider)
    assert provider._model == "gpt-4o"
    assert provider._base_url == "https://api.openai.com/v1"


def test_openai_yaml_role_empty_endpoint_raises() -> None:
    role = ProviderRole(
        provider="openai",
        model="gpt-4o-mini",
        endpoint=None,
        est_rss_mb=1,
        options={},
    )
    with pytest.raises(ConfigError, match="endpoint"):
        build_llm_provider(role_cfg=role, environ={"OPENAI_API_KEY": "sk"})