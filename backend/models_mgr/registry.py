from __future__ import annotations

import os
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Literal

from backend.core.errors import ConfigError
from backend.providers.fake_smoke import validate_smoke_fake_configuration
from backend.providers.llm_select import (
    effective_llm_provider_name,
    llm_entry_key,
)
from backend.providers.models_config import ProviderRole, load_models_yaml, parse_ollama_model
from backend.providers.provider_registry import (
    ProviderRegistry,
    default_provider_registry,
    provider_entry_key,
    resolve_secrets,
)
from backend.providers.util import models_yaml_path

RoleName = Literal[
    "conversation_llm",
    "analysis_llm",
    "asr_a",
    "asr_b",
    "tts_coach",
    "vad",
]

ALL_ROLES: tuple[RoleName, ...] = (
    "conversation_llm",
    "analysis_llm",
    "asr_a",
    "asr_b",
    "tts_coach",
    "vad",
)

LLM_ROLES: frozenset[RoleName] = frozenset({"conversation_llm", "analysis_llm"})


def build_entry_keys(
    role_configs: dict[RoleName, ProviderRole],
    *,
    environ: dict[str, str] | None = None,
) -> dict[RoleName, str]:
    keys: dict[RoleName, str] = {}
    for role in ALL_ROLES:
        role_cfg = role_configs[role]
        if role in LLM_ROLES:
            keys[role] = llm_entry_key(role_cfg, environ=environ)
        else:
            keys[role] = provider_entry_key(role_cfg.provider, role_cfg.model, role_cfg.endpoint)
    return keys


def _role_configs_from_doc(doc: Any) -> dict[RoleName, ProviderRole]:
    return {role: doc.provider_role(role) for role in ALL_ROLES}  # type: ignore[arg-type]


def _effective_provider_name(
    role: RoleName,
    role_cfg: ProviderRole,
    *,
    environ: dict[str, str] | None,
) -> str:
    if role in LLM_ROLES:
        return effective_llm_provider_name(role_cfg, environ=environ)
    return role_cfg.provider


def _validate_provider_names(
    role_configs: dict[RoleName, ProviderRole],
    provider_registry: ProviderRegistry,
    *,
    environ: dict[str, str] | None,
) -> None:
    known = provider_registry.known_names()
    for role in ALL_ROLES:
        role_cfg = role_configs[role]
        yaml_name = role_cfg.provider.strip().lower()
        if yaml_name not in known:
            raise ConfigError(
                f"unknown provider {role_cfg.provider!r} for role {role!r} (not in registry)"
            )
        if role in LLM_ROLES:
            env_name = _effective_provider_name(role, role_cfg, environ=environ)
            if env_name not in known:
                raise ConfigError(
                    f"unknown provider {env_name!r} for role {role!r} (not in registry)"
                )


@dataclass(frozen=True)
class ManagerYamlConfig:
    profiles: dict[str, tuple[RoleName, ...]]
    budgets_mb: dict[str, int]
    est_rss_mb: dict[RoleName, int]
    llm_model: str
    entry_keys: dict[RoleName, str]
    role_configs: dict[RoleName, ProviderRole]


def load_manager_yaml(
    path: Path | None = None,
    *,
    provider_registry: ProviderRegistry | None = None,
    environ: dict[str, str] | None = None,
) -> ManagerYamlConfig:
    cfg_path = path or models_yaml_path()
    doc = load_models_yaml(cfg_path)
    budgets = doc.budgets_mb
    profiles_raw = doc.profiles

    role_configs = _role_configs_from_doc(doc)
    preg = provider_registry or default_provider_registry()
    validate_smoke_fake_configuration(role_configs, environ=environ)
    _validate_provider_names(role_configs, preg, environ=environ)

    est: dict[RoleName, int] = {}
    for role in ALL_ROLES:
        est[role] = int(role_configs[role].est_rss_mb or 0)

    conv = role_configs["conversation_llm"]
    llm_model = parse_ollama_model(conv.model)
    entry_keys = build_entry_keys(role_configs, environ=environ)

    if profiles_raw:
        profiles: dict[str, tuple[RoleName, ...]] = {}
        for name, body in profiles_raw.items():
            roles_list = tuple(str(r) for r in (body.get("roles") or []))  # type: ignore[misc]
            for r in roles_list:
                if r not in ALL_ROLES:
                    raise ConfigError(f"unknown role {r!r} in profiles.{name}")
            profiles[name] = roles_list  # type: ignore[assignment]
    else:
        profiles = {
            "live": ("asr_a", "conversation_llm", "tts_coach", "vad"),
            "analysis": ("asr_b", "analysis_llm"),
        }

    live_budget = int(budgets.get("live_stack_target") or 6500)
    analysis_budget = int(budgets.get("analysis_sequential_max") or 5000)
    budget_map = {
        "live": live_budget,
        "analysis": analysis_budget,
    }
    for pname in profiles:
        if pname not in budget_map:
            budget_map[pname] = live_budget

    return ManagerYamlConfig(
        profiles=profiles,
        budgets_mb=budget_map,
        est_rss_mb=est,
        llm_model=llm_model,
        entry_keys=entry_keys,
        role_configs=role_configs,
    )


ProviderFactory = Callable[[RoleName], Any]
LoadFn = Callable[[Any, RoleName], None]
UnloadFn = Callable[[Any, RoleName], Any]


@dataclass
class ModelRegistry:
    """Maps roles to provider factories and load/unload hooks (injectable for tests)."""

    config: ManagerYamlConfig
    create: ProviderFactory
    load: LoadFn
    unload: UnloadFn

    def entry_key(self, role: RoleName) -> str:
        return self.config.entry_keys[role]

    def est_rss_mb(self, role: RoleName) -> int:
        return self.config.est_rss_mb[role]

    def entry_est_rss_mb(self, entry_key: str) -> int:
        for role in ALL_ROLES:
            if self.entry_key(role) == entry_key:
                return self.est_rss_mb(role)
        return 0

    def roles_for_entry(self, entry_key: str) -> frozenset[RoleName]:
        return frozenset(r for r in ALL_ROLES if self.entry_key(r) == entry_key)


def _default_create_for_registry(
    role_configs: dict[RoleName, ProviderRole],
    provider_registry: ProviderRegistry,
    *,
    environ: dict[str, str] | None,
) -> ProviderFactory:
    from backend.providers.llm_select import build_llm_provider

    env = dict(os.environ) if environ is None else dict(environ)

    def create(role: RoleName) -> Any:
        role_cfg = role_configs[role]
        if role in LLM_ROLES:
            provider_name = _effective_provider_name(role, role_cfg, environ=env)
            if provider_name == "fake":
                factory = provider_registry.get_factory("fake")
                secrets = resolve_secrets(role_cfg, env)
                return factory(role_cfg, secrets)
            return build_llm_provider(role_cfg=role_cfg, environ=env)
        provider_name = _effective_provider_name(role, role_cfg, environ=env)
        factory = provider_registry.get_factory(provider_name)
        secrets = resolve_secrets(role_cfg, env)
        return factory(role_cfg, secrets)

    return create


def _default_load(provider: Any, role: RoleName) -> None:
    load = getattr(provider, "load", None)
    if callable(load):
        load()
    elif role in LLM_ROLES:
        pass
    else:
        raise ConfigError(f"provider for {role!r} has no load()")


async def _default_unload(provider: Any, _role: RoleName) -> None:
    unload = getattr(provider, "unload", None)
    if not callable(unload):
        return
    import asyncio

    if asyncio.iscoroutinefunction(unload):
        await unload()
    else:
        await asyncio.to_thread(unload)


def default_registry(
    yaml_path: Path | None = None,
    *,
    provider_registry: ProviderRegistry | None = None,
    environ: dict[str, str] | None = None,
) -> ModelRegistry:
    preg = provider_registry or default_provider_registry()
    cfg = load_manager_yaml(yaml_path, provider_registry=preg, environ=environ)
    create = _default_create_for_registry(cfg.role_configs, preg, environ=environ)
    return ModelRegistry(
        config=cfg,
        create=create,
        load=_default_load,
        unload=_default_unload,
    )