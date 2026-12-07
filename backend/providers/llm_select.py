from __future__ import annotations

import os
from typing import Any
from urllib.parse import urlparse

from backend.core.errors import ConfigError
from backend.providers.base import LLMProvider
from backend.providers.llm_ollama import OllamaLlmProvider
from backend.providers.llm_openai import OpenAICompatibleLlmProvider
from backend.providers.models_config import ProviderRole, parse_ollama_model
from backend.providers.provider_registry import provider_entry_key

_VALID_PROVIDERS = frozenset({"ollama", "openai"})
_DEFAULT_OPENAI_BASE = "https://api.openai.com/v1"
_DEFAULT_OPENAI_MODEL = "gpt-4o-mini"


def _environ_dict(environ: dict[str, str] | None) -> dict[str, str]:
    return dict(os.environ) if environ is None else environ


def llm_provider_name(environ: dict[str, str] | None = None) -> str:
    env = _environ_dict(environ)
    raw = env.get("ENGLISH_COACH_LLM_PROVIDER", "").strip()
    if not raw:
        return "ollama"
    name = raw.lower()
    if name not in _VALID_PROVIDERS:
        raise ConfigError(
            f"ENGLISH_COACH_LLM_PROVIDER must be ollama or openai; got {raw!r}"
        )
    return name


def openai_model_name(environ: dict[str, str] | None = None) -> str:
    env = _environ_dict(environ)
    for key in ("ENGLISH_COACH_LLM_MODEL", "OPENAI_MODEL"):
        val = env.get(key, "").strip()
        if val:
            return val
    return _DEFAULT_OPENAI_MODEL


def openai_base_url(environ: dict[str, str] | None = None) -> str:
    env = _environ_dict(environ)
    raw = env.get("OPENAI_BASE_URL", "").strip()
    if not raw:
        return _DEFAULT_OPENAI_BASE
    return raw.rstrip("/")


def llm_egress_hosts(environ: dict[str, str] | None = None) -> tuple[str, ...]:
    if llm_provider_name(environ) != "openai":
        return ()
    parsed = urlparse(openai_base_url(environ))
    host = parsed.hostname
    if not host:
        raise ConfigError("OPENAI_BASE_URL must include a hostname")
    return (host,)


def effective_llm_provider_name(
    role_cfg: ProviderRole,
    *,
    environ: dict[str, str] | None = None,
) -> str:
    """Env override for the two LLM roles; otherwise YAML provider."""
    _ = role_cfg
    return llm_provider_name(environ)


def llm_entry_key(
    role_cfg: ProviderRole,
    *,
    environ: dict[str, str] | None = None,
) -> str:
    if llm_provider_name(environ) == "openai":
        return provider_entry_key(
            "openai",
            openai_model_name(environ),
            openai_base_url(environ),
        )
    endpoint = role_cfg.endpoint or "http://127.0.0.1:11434"
    model = parse_ollama_model(role_cfg.model)
    return provider_entry_key("ollama", model, endpoint)


def build_llm_provider(
    *,
    role_cfg: ProviderRole | None = None,
    environ: dict[str, str] | None = None,
    client: Any = None,
) -> LLMProvider:
    name = llm_provider_name(environ)
    env = _environ_dict(environ)
    if name == "ollama":
        if role_cfg is not None:
            base_url = role_cfg.endpoint or "http://127.0.0.1:11434"
            model = parse_ollama_model(role_cfg.model)
            if client is not None:
                return OllamaLlmProvider(client=client, base_url=base_url, model=model)
            return OllamaLlmProvider(base_url=base_url, model=model)
        from backend.providers.llm_ollama import ollama_model_from_config

        model = ollama_model_from_config()
        if client is not None:
            return OllamaLlmProvider(client=client, model=model)
        return OllamaLlmProvider(model=model)
    api_key = env.get("OPENAI_API_KEY", "").strip()
    if not api_key:
        raise ConfigError("OPENAI_API_KEY is required when ENGLISH_COACH_LLM_PROVIDER=openai")
    base_url = openai_base_url(environ)
    model = openai_model_name(environ)
    if client is not None:
        return OpenAICompatibleLlmProvider(
            base_url=base_url,
            api_key=api_key,
            model=model,
            client=client,
        )
    return OpenAICompatibleLlmProvider(
        base_url=base_url,
        api_key=api_key,
        model=model,
    )