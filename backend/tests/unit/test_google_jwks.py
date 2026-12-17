from __future__ import annotations

import json
from datetime import UTC, datetime, timedelta

import pytest
from cryptography import x509
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import padding, rsa
from cryptography.x509.oid import NameOID
from fastapi.testclient import TestClient

from backend.auth.google import GoogleIdTokenVerifier
from backend.auth.tokens import TokenService, _b64url_encode
from backend.core.clock import FixedClock
from backend.main import create_app
from backend.storage.db import run_migrations
from backend.tests.unit.test_auth import (
    _API_BASE,
    _CLIENT_ID,
    _ORIGIN,
    _hosted_settings,
)

_TEST_KID = "unit-test-kid"
_AUTH_SECRET = "hosted-auth-secret-at-least-16"


def _rs256_fixture() -> tuple[rsa.RSAPrivateKey, str, dict[str, str]]:
    private_key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    subject = issuer = x509.Name([x509.NameAttribute(NameOID.COMMON_NAME, "test-google")])
    now = datetime.now(UTC)
    cert = (
        x509.CertificateBuilder()
        .subject_name(subject)
        .issuer_name(issuer)
        .public_key(private_key.public_key())
        .serial_number(x509.random_serial_number())
        .not_valid_before(now - timedelta(minutes=1))
        .not_valid_after(now + timedelta(days=1))
        .sign(private_key, hashes.SHA256())
    )
    pem = cert.public_bytes(serialization.Encoding.PEM).decode()
    return private_key, pem, {_TEST_KID: pem}


def _sign_rs256_id_token(
    private_key: rsa.RSAPrivateKey,
    *,
    clock: FixedClock,
    sub: str = "rs256-sub",
    aud: str = _CLIENT_ID,
    kid: str = _TEST_KID,
    bad_sig: bool = False,
) -> str:
    exp = int((clock.now() + timedelta(hours=1)).timestamp())
    header = {"alg": "RS256", "kid": kid, "typ": "JWT"}
    payload = {
        "iss": "accounts.google.com",
        "aud": aud,
        "exp": exp,
        "sub": sub,
        "email": "rs256@example.com",
    }
    header_b64 = _b64url_encode(json.dumps(header, separators=(",", ":")).encode())
    payload_b64 = _b64url_encode(json.dumps(payload, separators=(",", ":")).encode())
    signing_input = f"{header_b64}.{payload_b64}".encode("ascii")
    signature = private_key.sign(signing_input, padding.PKCS1v15(), hashes.SHA256())
    sig_b64 = _b64url_encode(signature)
    if bad_sig:
        sig_b64 = _b64url_encode(b"not-a-signature")
    return f"{header_b64}.{payload_b64}.{sig_b64}"


@pytest.fixture
def rs256_keys() -> tuple[rsa.RSAPrivateKey, dict[str, str]]:
    private_key, _, jwks = _rs256_fixture()
    return private_key, jwks


def test_rs256_jwks_verify_success(rs256_keys: tuple[rsa.RSAPrivateKey, dict[str, str]]) -> None:
    private_key, jwks = rs256_keys
    clock = FixedClock(datetime(2026, 6, 1, 12, 0, 0, tzinfo=UTC))
    settings = _hosted_settings()
    run_migrations(settings)
    app = create_app(settings)
    app.state.clock = clock
    app.state.token_service = TokenService(_AUTH_SECRET, clock)
    app.state.google_id_token_verifier = GoogleIdTokenVerifier(
        client_id=_CLIENT_ID,
        hmac_key=b"unused-hmac",
        clock=clock,
        jwks_get=lambda: jwks,
    )
    token = _sign_rs256_id_token(private_key, clock=clock)
    with TestClient(app, base_url=_API_BASE) as client:
        resp = client.post(
            "/api/auth/google",
            json={"id_token": token},
            headers={"Origin": _ORIGIN},
        )
        assert resp.status_code == 200
        assert "access_token" in resp.json()


def test_rs256_bad_kid_or_sig_401(rs256_keys: tuple[rsa.RSAPrivateKey, dict[str, str]]) -> None:
    private_key, jwks = rs256_keys
    clock = FixedClock(datetime(2026, 6, 1, 12, 0, 0, tzinfo=UTC))
    settings = _hosted_settings()
    run_migrations(settings)
    app = create_app(settings)
    app.state.clock = clock
    app.state.token_service = TokenService(_AUTH_SECRET, clock)
    app.state.google_id_token_verifier = GoogleIdTokenVerifier(
        client_id=_CLIENT_ID,
        hmac_key=b"unused-hmac",
        clock=clock,
        jwks_get=lambda: jwks,
    )
    bad_kid = _sign_rs256_id_token(private_key, clock=clock, kid="missing-kid")
    bad_sig = _sign_rs256_id_token(private_key, clock=clock, bad_sig=True)
    with TestClient(app, base_url=_API_BASE) as client:
        h = {"Origin": _ORIGIN}
        r1 = client.post("/api/auth/google", json={"id_token": bad_kid}, headers=h)
        r2 = client.post("/api/auth/google", json={"id_token": bad_sig}, headers=h)
        assert r1.status_code == 401
        assert r2.status_code == 401