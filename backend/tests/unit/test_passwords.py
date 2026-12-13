from __future__ import annotations

import pytest
from pydantic import ValidationError

from backend.auth.passwords import (
    auth_subject_for_email,
    hash_password,
    normalize_email,
    verify_password,
)
from backend.auth.schemas import EmailPasswordRequest


def test_normalize_email() -> None:
    assert normalize_email("  User@Example.COM ") == "user@example.com"


def test_hash_round_trip() -> None:
    stored = hash_password("correct-horse-battery")
    assert stored.startswith("pbkdf2_sha256$600000$")
    assert verify_password("correct-horse-battery", stored)
    assert not verify_password("wrong", stored)


def test_verify_rejects_tampered_hash() -> None:
    stored = hash_password("secret1234")
    assert not verify_password("secret1234", stored + "x")


def test_auth_subject_prefix() -> None:
    assert auth_subject_for_email("A@b.co") == "password:a@b.co"


def test_email_password_request_validation() -> None:
    EmailPasswordRequest(email="you@example.com", password="12345678")
    with pytest.raises(ValidationError):
        EmailPasswordRequest(email="bad", password="12345678")
    with pytest.raises(ValidationError):
        EmailPasswordRequest(email="you@example.com", password="short")