from __future__ import annotations

import asyncio
import time
from collections.abc import Callable
from dataclasses import dataclass, field
from typing import Any, Literal

from backend.core.errors import ProviderTimeout, ProviderUnavailable

BreakerPhase = Literal["closed", "open", "half_open"]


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
    _clock: Callable[[], float] = field(default=time.monotonic, repr=False)
    _breaker: _BreakerState = field(default_factory=_BreakerState)
    _sem: asyncio.Semaphore | None = field(default=None, init=False, repr=False)
    _half_open_lock: asyncio.Lock | None = field(default=None, init=False, repr=False)
    _half_open_busy: bool = field(default=False, init=False, repr=False)

    def __post_init__(self) -> None:
        self._sem = asyncio.Semaphore(self.policy.max_in_flight)
        self._half_open_lock = asyncio.Lock()

    def _phase(self, now: float) -> BreakerPhase:
        opened = self._breaker.opened_at
        if opened is None:
            return "closed"
        if now - opened < self.policy.breaker_reset_s:
            return "open"
        return "half_open"

    def _breaker_unavailable(self) -> ProviderUnavailable:
        return ProviderUnavailable(
            f"remote circuit breaker open for entry {self.entry_key!r}",
        )

    async def _claim_half_open_trial(self) -> bool:
        """Return True when this caller owns the single half-open trial."""
        assert self._half_open_lock is not None
        async with self._half_open_lock:
            if self._half_open_busy:
                raise self._breaker_unavailable()
            self._half_open_busy = True
            return True

    def _release_half_open_trial(self) -> None:
        self._half_open_busy = False

    async def invoke(self, coro_factory: Any) -> Any:
        now = self._clock()
        phase = self._phase(now)
        if phase == "open":
            raise self._breaker_unavailable()

        claimed_half_open = False
        if phase == "half_open":
            await self._claim_half_open_trial()
            claimed_half_open = True

        assert self._sem is not None
        try:
            async with self._sem:
                now = self._clock()
                if self._phase(now) == "open":
                    raise self._breaker_unavailable()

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
                        if (
                            claimed_half_open
                            or self._breaker.consecutive_failures >= self.policy.breaker_failures
                        ):
                            self._breaker.opened_at = self._clock()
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
        finally:
            if claimed_half_open:
                self._release_half_open_trial()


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