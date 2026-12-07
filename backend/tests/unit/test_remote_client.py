from __future__ import annotations

import asyncio

import pytest

from backend.core.errors import ProviderTimeout, ProviderUnavailable
from backend.models_mgr.manager import ModelManager
from backend.models_mgr.registry import ManagerYamlConfig, ModelRegistry, RoleName
from backend.models_mgr.remote import RemoteEntryGate, RemotePolicy, wrap_remote_provider
from backend.providers.models_config import ProviderRole
from backend.providers.provider_registry import provider_entry_key
from backend.tests.unit.test_model_manager import FakeProvider, _test_config


class FakeRemote:
    def __init__(self) -> None:
        self.calls = 0
        self.in_flight = 0
        self.max_in_flight = 0

    async def ping(self, *, fail: bool = False, timeout: bool = False) -> str:
        self.calls += 1
        self.in_flight += 1
        self.max_in_flight = max(self.max_in_flight, self.in_flight)
        try:
            await asyncio.sleep(0.02)
            if timeout:
                raise ProviderTimeout("slow")
            if fail:
                raise ProviderUnavailable("down")
            return "ok"
        finally:
            self.in_flight -= 1


def _remote_config() -> ManagerYamlConfig:
    base = _test_config()
    role_configs = dict(base.role_configs)
    role_configs["analysis_llm"] = ProviderRole(
        provider="openai",
        model="gpt-test",
        endpoint="https://api.example.com/v1",
        est_rss_mb=3860,
    )
    entry_keys = dict(base.entry_keys)
    entry_keys["analysis_llm"] = provider_entry_key(
        "openai",
        role_configs["analysis_llm"].model,
        role_configs["analysis_llm"].endpoint,
    )
    return ManagerYamlConfig(
        profiles=base.profiles,
        budgets_mb=base.budgets_mb,
        est_rss_mb=base.est_rss_mb,
        llm_model=base.llm_model,
        entry_keys=entry_keys,  # type: ignore[arg-type]
        role_configs=role_configs,  # type: ignore[arg-type]
    )


def test_remote_role_zero_charged_mb() -> None:
    cfg = _remote_config()
    created: list[FakeProvider] = []

    def create(role: RoleName) -> FakeProvider:
        p = FakeProvider(role=role)
        created.append(p)
        return p

    reg = ModelRegistry(
        config=cfg,
        create=create,
        load=lambda p, _r: p.load(),
        unload=lambda p, _r: p.unload(),
    )
    mgr = ModelManager(registry=reg, remote_policy=RemotePolicy())

    async def _run() -> None:
        h = await mgr.acquire("analysis_llm")
        health = mgr.health()
        assert health["roles"]["analysis_llm"]["placement"] == "remote"
        assert health["charged_mb"] == 0
        assert health["profile"] == "unscoped"
        await mgr.release(h)

    asyncio.run(_run())


def test_max_in_flight_waits() -> None:
    policy = RemotePolicy(max_in_flight=2, backoff_s=0.0)
    inner = FakeRemote()
    wrapped = wrap_remote_provider(inner, entry_key="k", policy=policy, gates={})

    async def _run() -> None:
        await asyncio.gather(
            wrapped.ping(),
            wrapped.ping(),
            wrapped.ping(),
        )
        assert inner.max_in_flight <= 2
        assert inner.calls == 3

    asyncio.run(_run())


def test_retry_once_on_timeout() -> None:
    policy = RemotePolicy(max_retries=1, backoff_s=0.0)
    gate = RemoteEntryGate(entry_key="k2", policy=policy)
    calls = {"n": 0}

    async def flaky() -> str:
        calls["n"] += 1
        if calls["n"] == 1:
            raise ProviderTimeout("t")
        return "ok"

    async def _run() -> None:
        result = await gate.invoke(flaky)
        assert result == "ok"
        assert calls["n"] == 2

    asyncio.run(_run())


def test_breaker_opens_after_failures() -> None:
    policy = RemotePolicy(max_retries=0, backoff_s=0.0, breaker_failures=3)
    gate = RemoteEntryGate(entry_key="k3", policy=policy)
    inner = FakeRemote()

    async def _run() -> None:
        for _ in range(3):
            with pytest.raises(ProviderUnavailable):
                await gate.invoke(lambda: inner.ping(fail=True))
        assert inner.calls == 3
        with pytest.raises(ProviderUnavailable, match="circuit breaker"):
            await gate.invoke(lambda: inner.ping())
        assert inner.calls == 3

    asyncio.run(_run())