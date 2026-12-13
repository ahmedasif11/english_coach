from __future__ import annotations

import base64
import hashlib
import secrets

PBKDF2_ITERATIONS = 600_000
_SALT_BYTES = 16
_DKLEN = 32
_PREFIX = "pbkdf2_sha256"


def normalize_email(raw: str) -> str:
    return raw.strip().lower()


def auth_subject_for_email(email: str) -> str:
    return f"password:{normalize_email(email)}"


def hash_password(password: str) -> str:
    salt = secrets.token_bytes(_SALT_BYTES)
    digest = hashlib.pbkdf2_hmac(
        "sha256",
        password.encode("utf-8"),
        salt,
        PBKDF2_ITERATIONS,
        dklen=_DKLEN,
    )
    salt_b64 = base64.b64encode(salt).decode("ascii")
    hash_b64 = base64.b64encode(digest).decode("ascii")
    return f"{_PREFIX}${PBKDF2_ITERATIONS}${salt_b64}${hash_b64}"


def verify_password(password: str, stored: str) -> bool:
    try:
        prefix, iter_s, salt_b64, hash_b64 = stored.split("$", 3)
    except ValueError:
        return False
    if prefix != _PREFIX:
        return False
    try:
        iterations = int(iter_s)
        salt = base64.b64decode(salt_b64, validate=True)
        expected = base64.b64decode(hash_b64, validate=True)
    except (ValueError, TypeError):
        return False
    actual = hashlib.pbkdf2_hmac(
        "sha256",
        password.encode("utf-8"),
        salt,
        iterations,
        dklen=len(expected),
    )
    return secrets.compare_digest(actual, expected)