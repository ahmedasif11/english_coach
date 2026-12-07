from __future__ import annotations

import asyncio
import itertools
import time
from dataclasses import dataclass
from typing import Any, Literal

from backend.core.errors import ConfigError, ModelUnavailable
from backend.core.offline import endpoint_is_non_loopback
from backend.models_mgr.registry import (
    ALL_ROLES,
    ModelRegistry,
    RoleName,
    default_registry,
    load_manager_yaml,
)
from backend.models_mgr.remote import RemotePolicy, RemoteProviderWrapper, wrap_remote_provider
from backend.providers.base import Transcript

_HANDLE_ID_GEN = itertools.count(1)
_HANDLE_OWNERS: dict[int, ModelManager] = {}

Placement = Literal["local", "remote"]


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
    placement: Placement = "local"
    charges_budget: bool = True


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
        remote_policy: RemotePolicy | None = None,
    ) -> None:
        _ = initial_profile
        if registry is not None:
            self._registry = registry
            self._config = registry.config
        else:
            self._config = load_manager_yaml(yaml_path)
            self._registry = default_registry(yaml_path)
        self._remote_policy = remote_policy or RemotePolicy()
        self._remote_gates: dict[str, Any] = {}
        self._lock = asyncio.Lock()
        self._handles: dict[int, tuple[RoleName, _EntryState]] = {}
        self._entries: dict[str, _EntryState] = {}
        self._vad_slots: list[_EntryState] = []
        self._role_refcount: dict[RoleName, int] = {r: 0 for r in ALL_ROLES}
        self._role_placement: dict[RoleName, Placement] = {}
        for role in ALL_ROLES:
            placement = self._compute_placement(role)
            if placement == "remote" and role == "vad":
                endpoint = self._config.role_configs[role].endpoint
                raise ConfigError(
                    f"role {role!r} must not use a non-loopback endpoint ({endpoint!r})",
                )
            self._role_placement[role] = placement

    def _compute_placement(self, role: RoleName) -> Placement:
        role_cfg = self._config.role_configs[role]
        if endpoint_is_non_loopback(role_cfg.endpoint):
            return "remote"
        return "local"

    def _budget_mb(self) -> int:
        return int(self._config.budgets_mb["live"])

    def _get_shared_entry(self, entry_key: str, *, placement: Placement) -> _EntryState:
        if entry_key not in self._entries:
            est = self._registry.entry_est_rss_mb(entry_key)
            charges = placement == "local"
            self._entries[entry_key] = _EntryState(
                entry_key=entry_key,
                est_rss_mb=est if charges else 0,
                placement=placement,
                charges_budget=charges,
            )
        return self._entries[entry_key]

    def _local_slots(self) -> list[_EntryState]:
        shared = [e for e in self._entries.values() if e.placement == "local" and e.charges_budget]
        vad = [e for e in self._vad_slots if e.charges_budget]
        return shared + vad

    def _charged_mb(self) -> int:
        total = 0
        for entry in self._entries.values():
            if entry.loaded and entry.charges_budget:
                total += entry.est_rss_mb
        for slot in self._vad_slots:
            if slot.loaded and slot.charges_budget:
                total += slot.est_rss_mb
        return total

    def _lru_idle_local_slot(self) -> _EntryState | None:
        idle = [e for e in self._local_slots() if e.loaded and e.refcount == 0]
        if not idle:
            return None
        return min(idle, key=lambda e: e.last_used)

    async def _evict_slot(self, entry: _EntryState) -> None:
        if not entry.loaded or entry.refcount != 0:
            return
        if entry.provider is not None:
            await self._registry.unload(entry.provider, self._role_for_entry(entry.entry_key))
        entry.loaded = False
        entry.provider = None
        if entry in self._vad_slots:
            self._vad_slots.remove(entry)

    def _role_for_entry(self, entry_key: str) -> RoleName:
        for role in ALL_ROLES:
            if self._registry.entry_key(role) == entry_key:
                return role
        return "vad"

    async def _ensure_room_for(self, needed: int) -> None:
        if needed <= 0:
            return
        charged = self._charged_mb()
        while charged + needed > self._budget_mb():
            victim = self._lru_idle_local_slot()
            if victim is None:
                err = ModelUnavailable(
                    "cannot load model: RAM budget exceeded after evicting idle models",
                )
                err.retryable = True
                raise err
            await self._evict_slot(victim)
            charged = self._charged_mb()

    async def _load_shared(self, role: RoleName, entry: _EntryState) -> None:
        if entry.loaded:
            return
        est = self._registry.est_rss_mb(role)
        if entry.charges_budget:
            await self._ensure_room_for(est)
        provider = self._registry.create(role)
        if entry.placement == "remote":
            provider = wrap_remote_provider(
                provider,
                entry_key=entry.entry_key,
                policy=self._remote_policy,
                gates=self._remote_gates,
            )
        await asyncio.to_thread(self._registry.load, provider, role)
        entry.provider = provider
        entry.loaded = True

    async def _load_vad(self, entry: _EntryState, role: RoleName) -> None:
        est = self._registry.est_rss_mb(role)
        await self._ensure_room_for(est)
        provider = self._registry.create(role)
        await asyncio.to_thread(self._registry.load, provider, role)
        entry.provider = provider
        entry.loaded = True
        self._vad_slots.append(entry)

    async def acquire(self, role: RoleName) -> ModelHandle:
        entry_key = self._registry.entry_key(role)
        placement = self._role_placement[role]
        async with self._lock:
            if role == "vad" and placement == "local":
                est = self._registry.est_rss_mb(role)
                slot = _EntryState(
                    entry_key=entry_key,
                    est_rss_mb=est,
                    placement="local",
                    charges_budget=True,
                )
                await self._load_vad(slot, role)
                slot.refcount = 1
                slot.last_used = time.monotonic()
                self._role_refcount[role] += 1
                handle_id = next(_HANDLE_ID_GEN)
                self._handles[handle_id] = (role, slot)
                _HANDLE_OWNERS[handle_id] = self
                return ModelHandle(role=role, handle_id=handle_id)

            entry = self._get_shared_entry(entry_key, placement=placement)
            if not entry.loaded:
                await self._load_shared(role, entry)
            entry.refcount += 1
            entry.last_used = time.monotonic()
            self._role_refcount[role] += 1
            handle_id = next(_HANDLE_ID_GEN)
            self._handles[handle_id] = (role, entry)
            _HANDLE_OWNERS[handle_id] = self
            return ModelHandle(role=role, handle_id=handle_id)

    def _provider_for_handle(self, handle: ModelHandle) -> Any:
        if handle.handle_id not in self._handles:
            msg = "invalid or released model handle"
            raise ModelUnavailable(msg)
        _role, entry = self._handles[handle.handle_id]
        if entry.provider is None:
            raise ModelUnavailable("model entry not loaded")
        inner = entry.provider
        if isinstance(inner, RemoteProviderWrapper):
            return inner
        return inner

    async def release(self, handle: ModelHandle) -> None:
        async with self._lock:
            if handle.handle_id not in self._handles:
                return
            role, entry = self._handles.pop(handle.handle_id)
            _HANDLE_OWNERS.pop(handle.handle_id, None)
            entry.refcount = max(0, entry.refcount - 1)
            self._role_refcount[role] = max(0, self._role_refcount[role] - 1)
            entry.last_used = time.monotonic()

    def health(self) -> dict[str, object]:
        roles_health: dict[str, object] = {}
        for role in ALL_ROLES:
            entry_key = self._registry.entry_key(role)
            placement = self._role_placement[role]
            if role == "vad":
                loaded = any(s.loaded for s in self._vad_slots)
                last_used = max((s.last_used for s in self._vad_slots), default=0.0)
            else:
                entry = self._entries.get(entry_key)
                loaded = bool(entry and entry.loaded)
                last_used = entry.last_used if entry else 0.0
            roles_health[role] = {
                "loaded": loaded,
                "refcount": self._role_refcount[role],
                "est_rss_mb": self._registry.est_rss_mb(role),
                "last_used": last_used,
                "placement": placement,
            }
        return {
            "profile": "unscoped",
            "budget_mb": self._budget_mb(),
            "charged_mb": self._charged_mb(),
            "roles": roles_health,
        }

    async def shutdown(self) -> None:
        async with self._lock:
            for entry in self._entries.values():
                entry.refcount = 0
            for slot in self._vad_slots:
                slot.refcount = 0
            for entry in list(self._entries.values()):
                if entry.loaded:
                    await self._evict_slot(entry)
            for slot in list(self._vad_slots):
                if slot.loaded:
                    await self._evict_slot(slot)
            for handle_id in list(self._handles):
                _HANDLE_OWNERS.pop(handle_id, None)
            self._handles.clear()
            for role in ALL_ROLES:
                self._role_refcount[role] = 0