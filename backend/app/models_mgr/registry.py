from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Literal

import yaml

from backend.app.core.errors import ConfigError
from backend.app.providers.models_config import load_models_roles, parse_ollama_model
from backend.app.providers.util import models_yaml_path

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


@dataclass(frozen=True)
class ManagerYamlConfig:
    profiles: dict[str, tuple[RoleName, ...]]
    budgets_mb: dict[str, int]
    est_rss_mb: dict[RoleName, int]
    llm_model: str
    entry_keys: dict[RoleName, str]


def load_manager_yaml(path: Path | None = None) -> ManagerYamlConfig:
    cfg_path = path or models_yaml_path()
    if not cfg_path.is_file():
        raise ConfigError(f"models config not found: {cfg_path}")
    with cfg_path.open(encoding="utf-8") as fh:
        data = yaml.safe_load(fh) or {}
    roles = data.get("roles") or {}
    budgets = data.get("budgets_mb") or {}
    profiles_raw = data.get("profiles") or {}

    est: dict[RoleName, int] = {}
    for role in ALL_ROLES:
        block = roles.get(role) or {}
        if "est_rss_mb" not in block:
            raise ConfigError(f"roles.{role}.est_rss_mb missing in models.yaml")
        est[role] = int(block["est_rss_mb"])

    roles_cfg = load_models_roles(cfg_path)
    llm_model = roles_cfg.conversation_llm
    llm_entry = f"llm:{llm_model}"

    entry_keys: dict[RoleName, str] = {
        "conversation_llm": llm_entry,
        "analysis_llm": llm_entry,
        "asr_a": "asr_a",
        "asr_b": "asr_b",
        "tts_coach": "tts_coach",
        "vad": "vad",
    }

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

    _ = parse_ollama_model(f"ollama:{llm_model}")
    return ManagerYamlConfig(
        profiles=profiles,
        budgets_mb=budget_map,
        est_rss_mb=est,
        llm_model=llm_model,
        entry_keys=entry_keys,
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


def _default_create(role: RoleName) -> Any:
    from backend.app.providers.asr_parakeet import ParakeetAsrProvider
    from backend.app.providers.asr_wav2vec2 import Wav2Vec2AsrProvider
    from backend.app.providers.llm_ollama import OllamaLlmProvider
    from backend.app.providers.tts_kokoro import KokoroTtsProvider
    from backend.app.providers.vad_silero import SileroVadProvider

    if role == "conversation_llm" or role == "analysis_llm":
        return OllamaLlmProvider()
    if role == "asr_a":
        return ParakeetAsrProvider()
    if role == "asr_b":
        return Wav2Vec2AsrProvider()
    if role == "tts_coach":
        return KokoroTtsProvider()
    if role == "vad":
        return SileroVadProvider()
    raise ConfigError(f"no factory for role {role!r}")


def _default_load(provider: Any, role: RoleName) -> None:
    load = getattr(provider, "load", None)
    if callable(load):
        load()
    elif role in ("conversation_llm", "analysis_llm"):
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


def default_registry(yaml_path: Path | None = None) -> ModelRegistry:
    cfg = load_manager_yaml(yaml_path)
    return ModelRegistry(
        config=cfg,
        create=_default_create,
        load=_default_load,
        unload=_default_unload,
    )
