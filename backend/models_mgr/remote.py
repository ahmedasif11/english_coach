from __future__ import annotations

import asyncio
import time
from dataclasses import dataclass, field
from typing import Any

from backend.core.errors import ProviderTimeout, ProviderUnavailable


@dataclass
class RemotePolicy:
    """[E] defaults for remote call limits (ADR-019)."""

    max_in_flight: int = 2
    max_retries: int = 1
    backoff_s: float = 0.5
    breaker_failures: int = 3
    breaker_reset_s: float = 30.0


@dataclass
class _BreakerState:
    consecutive_failures: int = 0
    opened_at: float | None = None


@dataclass
class RemoteEntryGate:
    """Per entry_key breaker and concurrency limit."""

    entry_key: str
    policy: RemotePolicy
    _breaker: _BreakerState = field(default_factory=_BreakerState)
    _sem: asyncio.Semaphore | None = field(default=None, init=False, repr=False)

    def __post_init__(self) -> None:
        self._sem = asyncio.Semaphore(self.policy.max_in_flight)

    def _breaker_blocks(self, now: float) -> bool:
        opened = self._breaker.opened_at
        if opened is None:
            return False
        return now - opened < self.policy.breaker_reset_s

    async def invoke(self, coro_factory: Any) -> Any:
        now = time.monotonic()
        if self._breaker_blocks(now):
            raise ProviderUnavailable(
                f"remote circuit breaker open for entry {self.entry_key!r}",
            )
        assert self._sem is not None
        async with self._sem:
            now = time.monotonic()
            if self._breaker_blocks(now):
                raise ProviderUnavailable(
                    f"remote circuit breaker open for entry {self.entry_key!r}",
                )
            last_err: ProviderTimeout | ProviderUnavailable | None = None
            attempts = self.policy.max_retries + 1
            for attempt in range(attempts):
                try:
                    result = await coro_factory()
                except (ProviderTimeout, ProviderUnavailable) as exc:
                    last_err = exc
                    if attempt + 1 < attempts:
                        await asyncio.sleep(self.policy.backoff_s)
                        continue
                    self._breaker.consecutive_failures += 1
                    if self._breaker.consecutive_failures >= self.policy.breaker_failures:
                        self._breaker.opened_at = time.monotonic()
                    raise
                except Exception:
                    raise
                else:
                    self._breaker.consecutive_failures = 0
                    self._breaker.opened_at = None
                    return result
            if last_err is not None:
                raise last_err
            raise ProviderUnavailable("remote call failed")


class RemoteProviderWrapper:
    """Proxies a provider; async methods go through RemoteEntryGate."""

    def __init__(self, inner: Any, gate: RemoteEntryGate) -> None:
        object.__setattr__(self, "_inner", inner)
        object.__setattr__(self, "_gate", gate)

    def __getattr__(self, name: str) -> Any:
        inner = object.__getattribute__(self, "_inner")
        gate = object.__getattribute__(self, "_gate")
        attr = getattr(inner, name)
        if callable(attr) and asyncio.iscoroutinefunction(attr):

            async def _wrapped(*args: Any, **kwargs: Any) -> Any:
                return await gate.invoke(lambda: attr(*args, **kwargs))

            return _wrapped
        return attr


def wrap_remote_provider(
    inner: Any,
    *,
    entry_key: str,
    policy: RemotePolicy,
    gates: dict[str, RemoteEntryGate],
) -> RemoteProviderWrapper:
    if entry_key not in gates:
        gates[entry_key] = RemoteEntryGate(entry_key=entry_key, policy=policy)
    return RemoteProviderWrapper(inner, gates[entry_key])