from __future__ import annotations

import asyncio
import itertools
import time
from dataclasses import dataclass
from typing import Any

from backend.app.core.errors import ModelUnavailable
from backend.app.models_mgr.registry import (
    ALL_ROLES,
    ModelRegistry,
    RoleName,
    default_registry,
    load_manager_yaml,
)
from backend.app.providers.base import Transcript

_HANDLE_ID_GEN = itertools.count(1)
_HANDLE_OWNERS: dict[int, ModelManager] = {}


@dataclass(frozen=True)
class ModelHandle:
    role: RoleName
    handle_id: int

    @property
    def provider(self) -> Any:
        mgr = _HANDLE_OWNERS.get(self.handle_id)
        if mgr is None:
            raise ModelUnavailable("invalid or released model handle")
        return mgr._provider_for_handle(self)


@dataclass
class _EntryState:
    entry_key: str
    est_rss_mb: int
    provider: Any | None = None
    loaded: bool = False
    refcount: int = 0
    last_used: float = 0.0


async def transcribe(handle: ModelHandle, pcm16: bytes, sr: int = 16_000) -> Transcript:
    provider = handle.provider
    return await provider.transcribe(pcm16, sr)


class ModelManager:
    def __init__(
        self,
        *,
        registry: ModelRegistry | None = None,
        yaml_path: Any = None,
        initial_profile: str = "live",
    ) -> None:
        if registry is not None:
            self._registry = registry
            self._config = registry.config
        else:
            self._config = load_manager_yaml(yaml_path)
            self._registry = default_registry(yaml_path)
        if initial_profile not in self._config.profiles:
            msg = f"unknown profile {initial_profile!r}"
            raise ValueError(msg)
        self._profile = initial_profile
        self._lock = asyncio.Lock()
        self._handles: dict[int, tuple[RoleName, str]] = {}
        self._entries: dict[str, _EntryState] = {}
        self._role_refcount: dict[RoleName, int] = {r: 0 for r in ALL_ROLES}

    @property
    def profile(self) -> str:
        return self._profile

    def _budget_mb(self) -> int:
        return self._config.budgets_mb[self._profile]

    def _profile_roles(self) -> frozenset[RoleName]:
        return frozenset(self._config.profiles[self._profile])

    def _get_entry(self, entry_key: str) -> _EntryState:
        if entry_key not in self._entries:
            est = self._registry.entry_est_rss_mb(entry_key)
            self._entries[entry_key] = _EntryState(entry_key=entry_key, est_rss_mb=est)
        return self._entries[entry_key]

    def _charged_mb(self) -> int:
        return sum(e.est_rss_mb for e in self._entries.values() if e.loaded)

    def _lru_idle_entry(self) -> _EntryState | None:
        idle = [e for e in self._entries.values() if e.loaded and e.refcount == 0]
        if not idle:
            return None
        return min(idle, key=lambda e: e.last_used)

    async def _evict_entry(self, entry: _EntryState) -> None:
        if not entry.loaded or entry.refcount != 0:
            return
        if entry.provider is not None:
            await self._registry.unload(entry.provider, self._role_for_entry(entry.entry_key))
        entry.loaded = False
        entry.provider = None

    def _role_for_entry(self, entry_key: str) -> RoleName:
        for role in ALL_ROLES:
            if self._registry.entry_key(role) == entry_key:
                return role
        return "vad"

    async def _ensure_room_for(self, entry: _EntryState) -> None:
        if entry.loaded:
            return
        needed = entry.est_rss_mb
        charged = self._charged_mb()
        while charged + needed > self._budget_mb():
            victim = self._lru_idle_entry()
            if victim is None:
                raise ModelUnavailable(
                    "cannot load model: RAM budget exceeded after evicting idle models"
                )
            await self._evict_entry(victim)
            charged = self._charged_mb()

    async def acquire(self, role: RoleName) -> ModelHandle:
        entry_key = self._registry.entry_key(role)
        async with self._lock:
            if role not in self._profile_roles():
                err = ModelUnavailable(
                    f"role {role!r} is not in active profile {self._profile!r}",
                )
                err.retryable = False
                raise err
            entry = self._get_entry(entry_key)
            if not entry.loaded:
                await self._ensure_room_for(entry)
                provider = self._registry.create(role)
                await asyncio.to_thread(self._registry.load, provider, role)
                entry.provider = provider
                entry.loaded = True
            entry.refcount += 1
            entry.last_used = time.monotonic()
            self._role_refcount[role] += 1
            handle_id = next(_HANDLE_ID_GEN)
            self._handles[handle_id] = (role, entry_key)
            _HANDLE_OWNERS[handle_id] = self
            return ModelHandle(role=role, handle_id=handle_id)

    def _provider_for_handle(self, handle: ModelHandle) -> Any:
        if handle.handle_id not in self._handles:
            msg = "invalid or released model handle"
            raise ModelUnavailable(msg)
        _role, entry_key = self._handles[handle.handle_id]
        entry = self._entries[entry_key]
        if entry.provider is None:
            raise ModelUnavailable("model entry not loaded")
        return entry.provider

    async def release(self, handle: ModelHandle) -> None:
        async with self._lock:
            if handle.handle_id not in self._handles:
                return
            role, entry_key = self._handles.pop(handle.handle_id)
            _HANDLE_OWNERS.pop(handle.handle_id, None)
            entry = self._get_entry(entry_key)
            entry.refcount = max(0, entry.refcount - 1)
            self._role_refcount[role] = max(0, self._role_refcount[role] - 1)
            entry.last_used = time.monotonic()

    async def use_profile(self, name: str) -> None:
        if name not in self._config.profiles:
            msg = f"unknown profile {name!r}"
            raise ValueError(msg)
        async with self._lock:
            self._profile = name
            allowed = self._profile_roles()
            for entry in list(self._entries.values()):
                if entry.refcount != 0 or not entry.loaded:
                    continue
                roles = self._registry.roles_for_entry(entry.entry_key)
                if roles.isdisjoint(allowed):
                    await self._evict_entry(entry)

    def health(self) -> dict[str, object]:
        roles_health: dict[str, object] = {}
        for role in ALL_ROLES:
            entry_key = self._registry.entry_key(role)
            entry = self._entries.get(entry_key)
            loaded = bool(entry and entry.loaded)
            roles_health[role] = {
                "loaded": loaded,
                "refcount": self._role_refcount[role],
                "est_rss_mb": self._registry.est_rss_mb(role),
                "last_used": entry.last_used if entry else 0.0,
            }
        return {
            "profile": self._profile,
            "budget_mb": self._budget_mb(),
            "charged_mb": self._charged_mb(),
            "roles": roles_health,
        }

    async def shutdown(self) -> None:
        async with self._lock:
            for entry in self._entries.values():
                entry.refcount = 0
            for entry in list(self._entries.values()):
                if entry.loaded:
                    await self._evict_entry(entry)
            for handle_id in list(self._handles):
                _HANDLE_OWNERS.pop(handle_id, None)
            self._handles.clear()
            for role in ALL_ROLES:
                self._role_refcount[role] = 0
