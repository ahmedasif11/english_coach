from __future__ import annotations

import hashlib
import json
from typing import TYPE_CHECKING, Any

from fastapi.responses import JSONResponse
from sqlalchemy.orm import Session, sessionmaker

from backend.core.errors import CoachError, Conflict
from backend.storage.models import IdempotencyRecord

if TYPE_CHECKING:
    from fastapi import Request


class InvalidIdempotencyKey(CoachError):
    code = "BAD_REQUEST"
    http_status = 400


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


def _session_factory_for(request: Request) -> sessionmaker[Session]:
    return request.app.state.db


def _load_record(
    session_factory: sessionmaker[Session],
    *,
    user_id: int,
    idem_key: str,
    method: str,
    path: str,
) -> IdempotencyRecord | None:
    with session_factory() as db:
        return db.get(
            IdempotencyRecord,
            {
                "user_id": user_id,
                "idem_key": idem_key,
                "method": method,
                "path": path,
            },
        )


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
    factory = _session_factory_for(request)
    existing = _load_record(
        factory,
        user_id=user_id,
        idem_key=key,
        method=request.method,
        path=request.url.path,
    )
    if existing is None:
        return None
    if existing.body_hash != digest:
        raise Conflict("idempotency key reused with different request body")
    body = json.loads(existing.body_json)
    return JSONResponse(status_code=existing.status_code, content=body)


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
    created_at = request.app.state.clock.now().isoformat().replace("+00:00", "Z")
    factory = _session_factory_for(request)
    with factory() as db:
        db.merge(
            IdempotencyRecord(
                user_id=user_id,
                idem_key=key,
                method=request.method,
                path=request.url.path,
                body_hash=digest,
                status_code=status_code,
                body_json=json.dumps(body, separators=(",", ":")),
                created_at=created_at,
            )
        )
        db.commit()