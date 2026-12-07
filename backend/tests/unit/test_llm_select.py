from __future__ import annotations

import pytest

from backend.core.errors import ConfigError
from backend.providers.llm_ollama import OllamaLlmProvider
from backend.providers.llm_openai import OpenAICompatibleLlmProvider
from backend.providers.llm_select import (
    build_llm_provider,
    llm_egress_hosts,
    llm_provider_name,
)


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