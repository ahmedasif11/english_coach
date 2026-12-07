from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass
from typing import TYPE_CHECKING, Any

from fastapi.responses import JSONResponse

from backend.core.errors import CoachError, Conflict

if TYPE_CHECKING:
    from fastapi import Request

_STORE_ATTR = "idempotency_store"


class InvalidIdempotencyKey(CoachError):
    code = "BAD_REQUEST"
    http_status = 400


@dataclass(frozen=True, slots=True)
class IdempotencyRecord:
    status_code: int
    body: dict[str, Any]
    body_hash: str


def _visible_ascii_key(key: str) -> bool:
    if not (1 <= len(key) <= 64):
        return False
    return all(0x21 <= ord(c) <= 0x7E for c in key)


def _body_hash(raw: bytes) -> str:
    return hashlib.sha256(raw).hexdigest()


def _normalize_body(raw: bytes) -> bytes:
    if not raw:
        return b"{}"
    try:
        parsed = json.loads(raw)
    except json.JSONDecodeError:
        return raw
    if isinstance(parsed, dict):
        return json.dumps(parsed, separators=(",", ":"), sort_keys=True).encode()
    return raw


def idempotency_store(
    request: Request,
) -> dict[tuple[int, str, str, str], IdempotencyRecord]:
    store: dict[tuple[int, str, str, str], IdempotencyRecord] | None = getattr(
        request.app.state, _STORE_ATTR, None
    )
    if store is None:
        store = {}
        setattr(request.app.state, _STORE_ATTR, store)
    return store


def replay_idempotency(
    request: Request,
    *,
    user_id: int,
    body_bytes: bytes,
) -> JSONResponse | None:
    key = request.headers.get("Idempotency-Key")
    if not key:
        return None
    if not _visible_ascii_key(key):
        raise InvalidIdempotencyKey("invalid Idempotency-Key")

    digest = _body_hash(_normalize_body(body_bytes))
    cache_key = (user_id, key, request.method, request.url.path)
    existing = idempotency_store(request).get(cache_key)
    if existing is None:
        return None
    if existing.body_hash != digest:
        raise Conflict("idempotency key reused with different request body")
    return JSONResponse(status_code=existing.status_code, content=existing.body)


def remember_idempotency(
    request: Request,
    *,
    user_id: int,
    status_code: int,
    body: dict[str, Any],
    body_bytes: bytes,
) -> None:
    key = request.headers.get("Idempotency-Key")
    if not key:
        return
    digest = _body_hash(_normalize_body(body_bytes))
    cache_key = (user_id, key, request.method, request.url.path)
    idempotency_store(request)[cache_key] = IdempotencyRecord(
        status_code=status_code,
        body=body,
        body_hash=digest,
    )