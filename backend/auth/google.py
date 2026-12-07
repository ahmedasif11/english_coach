from __future__ import annotations

import json
import time
from dataclasses import dataclass
from typing import Any

from backend.auth.tokens import _b64url_encode, _decode_jwt, _sign
from backend.core.clock import Clock

_VALID_ISS = frozenset({"accounts.google.com", "https://accounts.google.com"})


@dataclass(frozen=True)
class GoogleClaims:
    sub: str
    email: str | None


class GoogleIdTokenVerifier:
    """Stdlib verifier; shipped build checks HMAC with an injected key (tests / seam)."""

    def __init__(
        self,
        *,
        client_id: str,
        hmac_key: bytes,
        clock: Clock,
    ) -> None:
        self._client_id = client_id
        self._hmac_key = hmac_key
        self._clock = clock

    def verify(self, id_token: str) -> GoogleClaims | None:
        payload = _decode_jwt(self._hmac_key, id_token, expected_typ="id")
        if payload is None:
            return None
        iss = payload.get("iss")
        aud = payload.get("aud")
        exp = payload.get("exp")
        sub = payload.get("sub")
        if iss not in _VALID_ISS:
            return None
        if aud != self._client_id:
            return None
        if not isinstance(exp, int) or exp <= int(self._clock.now().timestamp()):
            return None
        if not isinstance(sub, str) or not sub:
            return None
        email = payload.get("email")
        if email is not None and not isinstance(email, str):
            email = None
        return GoogleClaims(sub=sub, email=email)


def sign_test_google_id_token(
    *,
    hmac_key: bytes,
    client_id: str,
    sub: str,
    exp: int | None = None,
    email: str | None = None,
    iss: str = "accounts.google.com",
    bad_signature: bool = False,
) -> str:
    """Build a test ID token signed with ``hmac_key`` (stdlib JWT subset)."""
    if exp is None:
        exp = int(time.time()) + 3600
    payload: dict[str, Any] = {
        "typ": "id",
        "iss": iss,
        "aud": client_id,
        "exp": exp,
        "sub": sub,
    }
    if email is not None:
        payload["email"] = email
    header = {"alg": "HS256", "typ": "JWT"}
    header_b64 = _b64url_encode(json.dumps(header, separators=(",", ":")).encode())
    payload_b64 = _b64url_encode(json.dumps(payload, separators=(",", ":")).encode())
    sig = _sign(hmac_key, header_b64, payload_b64)
    if bad_signature:
        sig = _b64url_encode(b"bad")
    return f"{header_b64}.{payload_b64}.{sig}"