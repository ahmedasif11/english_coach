from __future__ import annotations

import time
from collections import defaultdict
from dataclasses import dataclass, field

SIGN_IN_PER_MINUTE = 10  # [E]
USER_CALLS_PER_MINUTE = 60  # [E]


@dataclass
class RateLimiter:
    sign_in_limit: int = SIGN_IN_PER_MINUTE
    user_limit: int = USER_CALLS_PER_MINUTE
    _sign_in: dict[str, list[float]] = field(default_factory=lambda: defaultdict(list))
    _user: dict[int, list[float]] = field(default_factory=lambda: defaultdict(list))

    def _prune(self, bucket: list[float], now: float) -> None:
        cutoff = now - 60.0
        while bucket and bucket[0] <= cutoff:
            bucket.pop(0)

    def allow_sign_in(self, client_ip: str, *, now: float | None = None) -> bool:
        ts = time.monotonic() if now is None else now
        bucket = self._sign_in[client_ip]
        self._prune(bucket, ts)
        if len(bucket) >= self.sign_in_limit:
            return False
        bucket.append(ts)
        return True

    def allow_user(self, user_id: int, *, now: float | None = None) -> bool:
        ts = time.monotonic() if now is None else now
        bucket = self._user[user_id]
        self._prune(bucket, ts)
        if len(bucket) >= self.user_limit:
            return False
        bucket.append(ts)
        return True