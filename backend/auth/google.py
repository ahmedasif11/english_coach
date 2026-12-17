from __future__ import annotations

import json
import logging
import time
from collections.abc import Callable
from dataclasses import dataclass
from typing import Any

import httpx
from cryptography.exceptions import InvalidSignature
from cryptography.hazmat.primitives import hashes
from cryptography.hazmat.primitives.asymmetric import padding
from cryptography.x509 import load_pem_x509_certificate

from backend.auth.tokens import _b64url_decode, _b64url_encode, _decode_jwt, _sign
from backend.core.clock import Clock

_LOG = logging.getLogger(__name__)

_VALID_ISS = frozenset({"accounts.google.com", "https://accounts.google.com"})
_GOOGLE_JWKS_URL = "https://www.googleapis.com/oauth2/v1/certs"

_jwks_cache: dict[str, str] | None = None


def fetch_google_jwks_certs() -> dict[str, str]:
    """Production JWKS fetch; caches in process."""
    global _jwks_cache
    if _jwks_cache is not None:
        return _jwks_cache
    with httpx.Client(timeout=5.0) as client:
        response = client.get(_GOOGLE_JWKS_URL)
        response.raise_for_status()
        data = response.json()
    if not isinstance(data, dict):
        msg = "invalid Google JWKS response"
        raise ValueError(msg)
    _jwks_cache = {kid: pem for kid, pem in data.items() if isinstance(pem, str)}
    return _jwks_cache


@dataclass(frozen=True)
class GoogleClaims:
    sub: str
    email: str | None


class GoogleIdTokenVerifier:
    """Verify Google ID tokens: HMAC test seam first, then RS256 via JWKS."""

    def __init__(
        self,
        *,
        client_id: str,
        hmac_key: bytes,
        clock: Clock,
        jwks_get: Callable[[], dict[str, str]] | None = None,
    ) -> None:
        self._client_id = client_id
        self._hmac_key = hmac_key
        self._clock = clock
        self._jwks_get = jwks_get

    def verify(self, id_token: str) -> GoogleClaims | None:
        payload = _decode_jwt(self._hmac_key, id_token, expected_typ="id")
        if payload is not None:
            return self._claims_from_payload(payload)
        if self._jwks_get is None or not self._client_id:
            return None
        return self._verify_jwks(id_token)

    def _claims_from_payload(self, payload: dict[str, Any]) -> GoogleClaims | None:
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

    def _verify_jwks(self, id_token: str) -> GoogleClaims | None:
        parts = id_token.split(".")
        if len(parts) != 3:
            return None
        header_b64, payload_b64, sig_b64 = parts
        try:
            header = json.loads(_b64url_decode(header_b64))
            payload = json.loads(_b64url_decode(payload_b64))
            signature = _b64url_decode(sig_b64)
        except (json.JSONDecodeError, ValueError):
            return None
        if header.get("alg") != "RS256":
            return None
        kid = header.get("kid")
        if not isinstance(kid, str) or not kid:
            return None
        try:
            certs = self._jwks_get()
        except Exception:
            _LOG.warning("Google JWKS fetch failed", exc_info=True)
            return None
        pem = certs.get(kid)
        if pem is None:
            return None
        signing_input = f"{header_b64}.{payload_b64}".encode("ascii")
        if not _verify_rs256(pem, signing_input, signature):
            return None
        return self._claims_from_payload(payload)


def _verify_rs256(pem: str, signing_input: bytes, signature: bytes) -> bool:
    try:
        cert = load_pem_x509_certificate(pem.encode())
        public_key = cert.public_key()
        public_key.verify(
            signature,
            signing_input,
            padding.PKCS1v15(),
            hashes.SHA256(),
        )
        return True
    except (InvalidSignature, ValueError, TypeError):
        return False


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