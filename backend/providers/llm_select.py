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


def _env_llm_provider_override(environ: dict[str, str]) -> str | None:
    raw = environ.get("ENGLISH_COACH_LLM_PROVIDER", "").strip()
    if not raw:
        return None
    return llm_provider_name(environ)


def _openai_api_key_for_role(
    role_cfg: ProviderRole,
    env: dict[str, str],
) -> str:
    if role_cfg.credentials_env:
        key = env.get(role_cfg.credentials_env, "").strip()
        if key:
            return key
    key = env.get("OPENAI_API_KEY", "").strip()
    if not key:
        raise ConfigError("OPENAI_API_KEY is required for openai provider")
    return key


def _openai_role_endpoint(role_cfg: ProviderRole) -> str:
    endpoint = role_cfg.endpoint
    if not endpoint or not str(endpoint).strip():
        raise ConfigError("openai provider requires a non-empty endpoint in role config")
    return str(endpoint).rstrip("/")


def effective_llm_provider_name(
    role_cfg: ProviderRole,
    *,
    environ: dict[str, str] | None = None,
) -> str:
    """Env override for the two LLM roles; otherwise YAML provider."""
    env = _environ_dict(environ)
    override = _env_llm_provider_override(env)
    if override is not None:
        return override
    return role_cfg.provider.strip().lower()


def llm_entry_key(
    role_cfg: ProviderRole,
    *,
    environ: dict[str, str] | None = None,
) -> str:
    env = _environ_dict(environ)
    override = _env_llm_provider_override(env)
    if override == "openai":
        return provider_entry_key(
            "openai",
            openai_model_name(environ),
            openai_base_url(environ),
        )
    if override is None and role_cfg.provider.strip().lower() == "openai":
        endpoint = _openai_role_endpoint(role_cfg)
        return provider_entry_key("openai", role_cfg.model, endpoint)
    if override is None and role_cfg.provider.strip().lower() == "fake":
        ep = role_cfg.endpoint or ""
        return provider_entry_key("fake", role_cfg.model, ep or None)
    endpoint = role_cfg.endpoint or "http://127.0.0.1:11434"
    model = parse_ollama_model(role_cfg.model)
    return provider_entry_key("ollama", model, endpoint)


def build_llm_provider(
    *,
    role_cfg: ProviderRole | None = None,
    environ: dict[str, str] | None = None,
    client: Any = None,
) -> LLMProvider:
    env = _environ_dict(environ)
    override = _env_llm_provider_override(env)
    if override is not None:
        name = override
    elif role_cfg is not None:
        name = role_cfg.provider.strip().lower()
    else:
        name = "ollama"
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
    if name != "openai":
        raise ConfigError(f"unsupported LLM provider {name!r}")
    if override == "openai":
        api_key = env.get("OPENAI_API_KEY", "").strip()
        if not api_key:
            raise ConfigError("OPENAI_API_KEY is required when ENGLISH_COACH_LLM_PROVIDER=openai")
        base_url = openai_base_url(environ)
        model = openai_model_name(environ)
    else:
        if role_cfg is None:
            raise ConfigError("role_cfg is required for YAML openai provider")
        base_url = _openai_role_endpoint(role_cfg)
        model = role_cfg.model
        api_key = _openai_api_key_for_role(role_cfg, env)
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