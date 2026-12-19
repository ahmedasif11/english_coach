from __future__ import annotations

import asyncio
import json
from dataclasses import dataclass, field
from typing import Any

import httpx
import pytest
from fastapi.testclient import TestClient

from backend.core.config import load_settings
from backend.core.errors import ModelUnavailable
from backend.main import create_app
from backend.models_mgr.manager import ModelManager
from backend.models_mgr.registry import (
    ALL_ROLES,
    ManagerYamlConfig,
    ModelRegistry,
    RoleName,
)
from backend.providers.llm_ollama import OllamaLlmProvider
from backend.providers.models_config import ProviderRole
from backend.providers.provider_registry import provider_entry_key


@dataclass
class FakeProvider:
    role: RoleName
    load_calls: int = 0
    unload_calls: int = 0
    loaded: bool = False

    def load(self) -> None:
        self.load_calls += 1
        self.loaded = True

    def unload(self) -> None:
        self.unload_calls += 1
        self.loaded = False


@dataclass
class FakePool:
    providers: dict[RoleName, FakeProvider] = field(default_factory=dict)
    vad_instances: list[FakeProvider] = field(default_factory=list)
    create_counts: dict[RoleName, int] = field(default_factory=dict)

    def create_for(self, role: RoleName) -> FakeProvider:
        self.create_counts[role] = self.create_counts.get(role, 0) + 1
        if role == "vad":
            inst = FakeProvider(role=role)
            self.vad_instances.append(inst)
            return inst
        if role not in self.providers:
            self.providers[role] = FakeProvider(role=role)
        return self.providers[role]

    def get(self, role: RoleName) -> FakeProvider:
        if role == "vad" and self.vad_instances:
            return self.vad_instances[-1]
        return self.providers[role]


def _test_role_configs() -> dict[RoleName, ProviderRole]:
    return {
        "conversation_llm": ProviderRole(
            provider="ollama",
            model="qwen3:4b-instruct",
            endpoint="http://127.0.0.1:11434",
            est_rss_mb=3860,
            options={"num_ctx": 4096},
        ),
        "analysis_llm": ProviderRole(
            provider="ollama",
            model="qwen3:4b-instruct",
            endpoint="http://127.0.0.1:11434",
            est_rss_mb=3860,
            options={"temperature": [0.0, 0.5, 0.5]},
        ),
        "asr_a": ProviderRole(
            provider="parakeet",
            model="sherpa-parakeet-tdt-0.6b-v2-int8",
            est_rss_mb=1240,
        ),
        "asr_b": ProviderRole(
            provider="wav2vec2_worker",
            model="wav2vec2-base-960h",
            est_rss_mb=1300,
        ),
        "tts_coach": ProviderRole(
            provider="kokoro",
            model="kokoro-82m-onnx",
            est_rss_mb=600,
            options={"voice": "af_sarah"},
        ),
        "vad": ProviderRole(provider="silero", model="silero-vad-onnx", est_rss_mb=50),
    }


def _test_config(*, live_budget: int = 6500, analysis_budget: int = 5000) -> ManagerYamlConfig:
    est = {
        "conversation_llm": 3860,
        "analysis_llm": 3860,
        "asr_a": 1240,
        "asr_b": 1300,
        "tts_coach": 600,
        "vad": 50,
    }
    llm = "qwen3:4b-instruct"
    shared_llm = provider_entry_key("ollama", llm, "http://127.0.0.1:11434")
    role_configs = _test_role_configs()
    entry_keys = {
        "conversation_llm": shared_llm,
        "analysis_llm": shared_llm,
        "asr_a": provider_entry_key("parakeet", role_configs["asr_a"].model, None),
        "asr_b": provider_entry_key("wav2vec2_worker", role_configs["asr_b"].model, None),
        "tts_coach": provider_entry_key("kokoro", role_configs["tts_coach"].model, None),
        "vad": provider_entry_key("silero", role_configs["vad"].model, None),
    }
    return ManagerYamlConfig(
        profiles={
            "live": ("asr_a", "conversation_llm", "tts_coach", "vad"),
            "analysis": ("asr_b", "analysis_llm"),
        },
        budgets_mb={"live": live_budget, "analysis": analysis_budget},
        est_rss_mb=est,  # type: ignore[arg-type]
        llm_model=llm,
        entry_keys=entry_keys,  # type: ignore[arg-type]
        role_configs=role_configs,  # type: ignore[arg-type]
    )


def _fake_registry(
    config: ManagerYamlConfig | None = None,
) -> tuple[ModelRegistry, FakePool]:
    cfg = config or _test_config()
    pool = FakePool()

    def create(role: RoleName) -> FakeProvider:
        return pool.create_for(role)

    def load(provider: Any, _role: RoleName) -> None:
        provider.load()

    async def unload(provider: Any, _role: RoleName) -> None:
        provider.unload()

    reg = ModelRegistry(config=cfg, create=create, load=load, unload=unload)
    return reg, pool


def _manager(
    config: ManagerYamlConfig | None = None,
    profile: str = "live",
) -> tuple[ModelManager, FakePool]:
    reg, pool = _fake_registry(config)
    return ModelManager(registry=reg, initial_profile=profile), pool


def test_lazy_load_vad_instance_per_acquire() -> None:
    async def _run() -> None:
        mgr, pool = _manager()
        h1 = await mgr.acquire("vad")
        h2 = await mgr.acquire("vad")
        assert pool.create_counts.get("vad", 0) == 2
        assert h1.provider is not h2.provider
        assert mgr.health()["roles"]["vad"]["refcount"] == 2
        await mgr.release(h1)
        await mgr.release(h2)
        assert mgr.health()["roles"]["vad"]["refcount"] == 0

    asyncio.run(_run())


def test_lru_evicts_oldest_idle_spares_newer_and_in_use() -> None:
    async def _run() -> None:
        base = _test_config(live_budget=250)
        est = dict(base.est_rss_mb)
        est["asr_a"] = 100
        est["vad"] = 50
        est["tts_coach"] = 50
        est["conversation_llm"] = 80
        cfg = ManagerYamlConfig(
            profiles={
                "live": ("asr_a", "vad", "tts_coach", "conversation_llm"),
                "analysis": base.profiles["analysis"],
            },
            budgets_mb={**base.budgets_mb, "live": 250},
            est_rss_mb=est,  # type: ignore[arg-type]
            llm_model=base.llm_model,
            entry_keys=base.entry_keys,
            role_configs=base.role_configs,
        )
        mgr, pool = _manager(cfg)
        h_asr = await mgr.acquire("asr_a")
        h_vad = await mgr.acquire("vad")
        await mgr.release(h_vad)
        await asyncio.sleep(0.05)
        h_tts = await mgr.acquire("tts_coach")
        await mgr.release(h_tts)
        assert pool.vad_instances[-1].loaded and pool.get("tts_coach").loaded
        h_llm = await mgr.acquire("conversation_llm")
        assert not pool.vad_instances[-1].loaded
        assert pool.get("tts_coach").loaded
        assert pool.get("asr_a").loaded
        assert pool.vad_instances[-1].unload_calls >= 1
        assert pool.get("tts_coach").unload_calls == 0
        await mgr.release(h_asr)
        await mgr.release(h_llm)

    asyncio.run(_run())


def test_handle_ids_unique_across_managers() -> None:
    async def _run() -> None:
        mgr1, pool1 = _manager()
        mgr2, pool2 = _manager()
        h1 = await mgr1.acquire("vad")
        h2 = await mgr2.acquire("vad")
        assert h1.handle_id != h2.handle_id
        assert h1.provider is pool1.vad_instances[0]
        assert h2.provider is pool2.vad_instances[0]
        await mgr1.release(h1)
        await mgr2.release(h2)

    asyncio.run(_run())


def test_shutdown_invalidates_handle_provider() -> None:
    async def _run() -> None:
        mgr, _pool = _manager()
        handle = await mgr.acquire("vad")
        assert handle.provider is not None
        await mgr.shutdown()
        with pytest.raises(ModelUnavailable, match="invalid or released"):
            _ = handle.provider

    asyncio.run(_run())


def test_in_use_never_evicted_raises_when_no_room() -> None:
    async def _run() -> None:
        cfg = _test_config(live_budget=200)
        est = dict(cfg.est_rss_mb)
        est["asr_a"] = 150
        est["conversation_llm"] = 150
        cfg2 = ManagerYamlConfig(
            profiles=cfg.profiles,
            budgets_mb={"live": 200, "analysis": cfg.budgets_mb["analysis"]},
            est_rss_mb=est,  # type: ignore[arg-type]
            llm_model=cfg.llm_model,
            entry_keys=cfg.entry_keys,
            role_configs=cfg.role_configs,
        )
        mgr, _pool = _manager(cfg2)
        h1 = await mgr.acquire("asr_a")
        with pytest.raises(ModelUnavailable, match="RAM budget") as raised:
            await mgr.acquire("conversation_llm")
        assert raised.value.retryable is True
        await mgr.release(h1)

    asyncio.run(_run())


def test_over_budget_raises_retryable() -> None:
    async def _run() -> None:
        cfg = _test_config(live_budget=100)
        mgr, _pool = _manager(cfg)
        with pytest.raises(ModelUnavailable, match="RAM budget") as raised:
            await mgr.acquire("asr_a")
        assert raised.value.retryable is True

    asyncio.run(_run())


def test_shared_llm_entry_while_holding_other_roles() -> None:
    async def _run() -> None:
        mgr, pool = _manager()
        h_asr = await mgr.acquire("asr_a")
        h_ana = await mgr.acquire("analysis_llm")
        assert pool.create_counts.get("analysis_llm", 0) == 1
        h_live = await mgr.acquire("conversation_llm")
        assert pool.create_counts.get("conversation_llm", 0) == 0
        assert h_live.provider is h_ana.provider
        assert mgr.health()["charged_mb"] == 3860 + 1240
        await mgr.release(h_asr)
        await mgr.release(h_ana)
        await mgr.release(h_live)

    asyncio.run(_run())


def test_analysis_llm_evicts_idle_asr_b() -> None:
    async def _run() -> None:
        mgr, pool = _manager(_test_config(live_budget=5000))
        h_b = await mgr.acquire("asr_b")
        await mgr.release(h_b)
        assert pool.get("asr_b").loaded
        h_llm = await mgr.acquire("analysis_llm")
        assert not pool.get("asr_b").loaded
        assert pool.get("analysis_llm").loaded or h_llm.provider.loaded
        await mgr.release(h_llm)

    asyncio.run(_run())


def test_concurrent_acquire_loads_shared_once() -> None:
    async def _run() -> None:
        mgr, pool = _manager()

        async def one() -> None:
            h = await mgr.acquire("tts_coach")
            await asyncio.sleep(0.05)
            await mgr.release(h)

        await asyncio.gather(one(), one())
        assert pool.get("tts_coach").load_calls == 1

    asyncio.run(_run())


def test_shutdown_unloads_all() -> None:
    async def _run() -> None:
        mgr, pool = _manager()
        h1 = await mgr.acquire("vad")
        h2 = await mgr.acquire("tts_coach")
        _ = h1, h2
        await mgr.shutdown()
        assert pool.vad_instances[-1].unload_calls >= 1
        assert pool.get("tts_coach").unload_calls >= 1
        assert mgr.health()["charged_mb"] == 0

    asyncio.run(_run())


def test_health_profile_unscoped_and_placement() -> None:
    async def _run() -> None:
        mgr, _pool = _manager()
        health = mgr.health()
        assert health["profile"] == "unscoped"
        assert health["budget_mb"] == 6500
        for role in ALL_ROLES:
            assert health["roles"][role]["placement"] == "local"

    asyncio.run(_run())


def test_ollama_unload_keep_alive_zero() -> None:
    async def _run() -> None:
        captured: dict[str, object] = {}

        def handler(request: httpx.Request) -> httpx.Response:
            captured["url"] = str(request.url)
            captured["body"] = json.loads(request.content)
            return httpx.Response(200, json={"done": True})

        transport = httpx.MockTransport(handler)
        client = httpx.AsyncClient(transport=transport, base_url="http://127.0.0.1:11434")
        injected = OllamaLlmProvider(client=client, model="qwen3:4b-instruct", timeout_s=5.0)
        await injected.unload()
        assert not client.is_closed

        owned = OllamaLlmProvider(model="qwen3:4b-instruct", timeout_s=5.0)
        assert owned._owns_client
        owned._client = httpx.AsyncClient(
            transport=httpx.MockTransport(handler),
            base_url="http://127.0.0.1:11434",
        )
        await owned.unload()
        assert owned._client.is_closed
        await owned.unload()
        assert captured["body"]["keep_alive"] == 0
        assert "127.0.0.1" in str(captured["url"])
        await client.aclose()

    asyncio.run(_run())


def test_main_lifespan_wires_model_manager_without_loading() -> None:
    settings = load_settings().model_copy(update={"offline_guard": True})
    app = create_app(settings)
    with TestClient(app, base_url="http://127.0.0.1:8765") as client:
        assert client.app.state.model_manager is not None
        assert isinstance(client.app.state.model_manager, ModelManager)
        assert client.app.state.practice._practice_proposer is not None
        h = client.app.state.model_manager.health()
        assert h["charged_mb"] == 0
        assert h["profile"] == "unscoped"
        for role in ALL_ROLES:
            assert h["roles"][role]["loaded"] is False
        resp = client.get("/api/health")
        assert resp.status_code == 200


def test_offline_guard_stays_installed_with_model_manager() -> None:
    from backend.core.offline import offline_guard_active

    settings = load_settings().model_copy(update={"offline_guard": True})
    app = create_app(settings)
    with TestClient(app):
        assert offline_guard_active()
    assert not offline_guard_active()