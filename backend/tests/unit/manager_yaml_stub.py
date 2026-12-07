from __future__ import annotations

from backend.models_mgr.registry import ALL_ROLES, ManagerYamlConfig, RoleName
from backend.providers.models_config import ProviderRole
from backend.providers.provider_registry import provider_entry_key


def stub_role_configs(*, est_rss_mb: int = 100) -> dict[RoleName, ProviderRole]:
    return {
        r: ProviderRole(provider="stub", model=r, est_rss_mb=est_rss_mb) for r in ALL_ROLES
    }


def stub_manager_yaml_config(
    *,
    profiles: dict[str, tuple[RoleName, ...]] | None = None,
    budgets_mb: dict[str, int] | None = None,
    est_rss_mb: dict[RoleName, int] | None = None,
    llm_shared_model: str = "q",
) -> ManagerYamlConfig:
    role_configs = stub_role_configs()
    if est_rss_mb is None:
        est_rss_mb = {r: 100 for r in ALL_ROLES}  # type: ignore[arg-type]
    shared_llm = provider_entry_key("ollama", llm_shared_model, "http://127.0.0.1:11434")
    entry_keys = {
        "conversation_llm": shared_llm,
        "analysis_llm": shared_llm,
        "asr_a": provider_entry_key("stub", "asr_a", None),
        "asr_b": provider_entry_key("stub", "asr_b", None),
        "tts_coach": provider_entry_key("stub", "tts_coach", None),
        "vad": provider_entry_key("stub", "vad", None),
    }
    return ManagerYamlConfig(
        profiles=profiles
        or {
            "live": ("asr_a", "conversation_llm", "tts_coach", "vad"),
            "analysis": ("asr_b", "analysis_llm"),
        },
        budgets_mb=budgets_mb or {"live": 6500, "analysis": 5000},
        est_rss_mb=est_rss_mb,  # type: ignore[arg-type]
        llm_model="qwen3:4b-instruct",
        entry_keys=entry_keys,  # type: ignore[arg-type]
        role_configs=role_configs,  # type: ignore[arg-type]
    )