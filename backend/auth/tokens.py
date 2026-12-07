from __future__ import annotations

import base64
import hashlib
import hmac
import json
import secrets
from dataclasses import dataclass
from datetime import timedelta
from typing import Any

from backend.core.clock import Clock

ACCESS_LIFETIME_S = 15 * 60  # [E]
REFRESH_LIFETIME_S = 30 * 24 * 60 * 60  # [E]
WS_TICKET_LIFETIME_S = 60  # doc 11 §6


def refresh_token_hash(raw: str) -> str:
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()


def _b64url_encode(data: bytes) -> str:
    return base64.urlsafe_b64encode(data).rstrip(b"=").decode("ascii")


def _b64url_decode(segment: str) -> bytes:
    pad = "=" * (-len(segment) % 4)
    return base64.urlsafe_b64decode(segment + pad)


def _sign(secret: bytes, header_b64: str, payload_b64: str) -> str:
    msg = f"{header_b64}.{payload_b64}".encode("ascii")
    sig = hmac.new(secret, msg, hashlib.sha256).digest()
    return _b64url_encode(sig)


def _encode_jwt(secret: bytes, payload: dict[str, Any]) -> str:
    header = {"alg": "HS256", "typ": "JWT"}
    header_b64 = _b64url_encode(json.dumps(header, separators=(",", ":")).encode())
    payload_b64 = _b64url_encode(json.dumps(payload, separators=(",", ":")).encode())
    sig = _sign(secret, header_b64, payload_b64)
    return f"{header_b64}.{payload_b64}.{sig}"


def _decode_jwt(secret: bytes, token: str, *, expected_typ: str) -> dict[str, Any] | None:
    parts = token.split(".")
    if len(parts) != 3:
        return None
    header_b64, payload_b64, sig_b64 = parts
    try:
        header = json.loads(_b64url_decode(header_b64))
        payload = json.loads(_b64url_decode(payload_b64))
    except (json.JSONDecodeError, ValueError):
        return None
    if header.get("alg") != "HS256":
        return None
    if payload.get("typ") != expected_typ:
        return None
    expected_sig = _sign(secret, header_b64, payload_b64)
    if not hmac.compare_digest(expected_sig, sig_b64):
        return None
    return payload


@dataclass(frozen=True)
class IssuedTokens:
    access_token: str
    refresh_token: str
    access_expires_in: int


class TokenService:
    def __init__(self, secret: str, clock: Clock) -> None:
        self._key = secret.encode("utf-8")
        self._clock = clock

    def issue_access(self, user_id: int) -> tuple[str, int]:
        now = int(self._clock.now().timestamp())
        exp = now + ACCESS_LIFETIME_S
        token = _encode_jwt(
            self._key,
            {"typ": "access", "sub": str(user_id), "exp": exp},
        )
        return token, ACCESS_LIFETIME_S

    def verify_access(self, token: str) -> int | None:
        payload = _decode_jwt(self._key, token, expected_typ="access")
        if payload is None:
            return None
        exp = payload.get("exp")
        sub = payload.get("sub")
        if not isinstance(exp, int) or not isinstance(sub, str):
            return None
        if exp <= int(self._clock.now().timestamp()):
            return None
        try:
            return int(sub)
        except ValueError:
            return None

    def issue_ws_ticket(self, user_id: int) -> tuple[str, int]:
        now = int(self._clock.now().timestamp())
        exp = now + WS_TICKET_LIFETIME_S
        ticket = _encode_jwt(
            self._key,
            {"typ": "ws", "sub": str(user_id), "exp": exp},
        )
        return ticket, WS_TICKET_LIFETIME_S

    def verify_ws_ticket(self, ticket: str) -> int | None:
        payload = _decode_jwt(self._key, ticket, expected_typ="ws")
        if payload is None:
            return None
        exp = payload.get("exp")
        sub = payload.get("sub")
        if not isinstance(exp, int) or not isinstance(sub, str):
            return None
        if exp <= int(self._clock.now().timestamp()):
            return None
        try:
            return int(sub)
        except ValueError:
            return None

    def new_refresh_raw(self) -> str:
        return secrets.token_urlsafe(32)

    def refresh_expires_at(self) -> str:
        exp = self._clock.now() + timedelta(seconds=REFRESH_LIFETIME_S)
        return exp.isoformat().replace("+00:00", "Z")