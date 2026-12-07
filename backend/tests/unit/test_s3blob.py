from __future__ import annotations

import httpx
import pytest

from backend.core.config import Settings, load_settings
from backend.core.errors import CoachError, ConfigError
from backend.core.offline import resolve_egress_extra_hosts
from backend.storage.s3blob import S3BlobStore


def _min_app_yaml(tmp_path, profile: str = "local-offline") -> object:
    cfg = tmp_path / "app.yaml"
    cfg.write_text(f"host: 127.0.0.1\nport: 8765\nprofile: {profile}\n", encoding="utf-8")
    return cfg


def test_local_offline_non_loopback_blob_endpoint_raises(tmp_path) -> None:
    cfg = _min_app_yaml(tmp_path)
    env = {
        "ENGLISH_COACH_BLOB_ENDPOINT": "https://blob.example.com",
    }
    with pytest.raises(ConfigError, match="local-offline"):
        load_settings(cfg, env=env)


def test_hosted_blob_endpoint_missing_credentials_raises(tmp_path) -> None:
    cfg = _min_app_yaml(tmp_path, profile="hosted")
    env = {
        "ENGLISH_COACH_AUTH_SECRET": "secret-at-least-sixteen",
        "ENGLISH_COACH_GOOGLE_CLIENT_ID": "client-id",
        "ENGLISH_COACH_BLOB_ENDPOINT": "https://blob.example.com",
    }
    with pytest.raises(ConfigError, match="ENGLISH_COACH_BLOB_BUCKET"):
        load_settings(cfg, env=env)


def test_resolve_egress_includes_blob_host_for_hosted() -> None:
    extras = resolve_egress_extra_hosts(
        profile="hosted",
        endpoints=(),
        environ={},
        blob_endpoint="https://blob.example.com",
    )
    assert extras == ("blob.example.com",)


def test_resolve_local_offline_non_loopback_blob_raises() -> None:
    with pytest.raises(ConfigError, match="local-offline"):
        resolve_egress_extra_hosts(
            profile="local-offline",
            endpoints=(),
            environ={},
            blob_endpoint="https://blob.example.com",
        )


def test_s3_put_get_delete_path_style_and_auth() -> None:
    calls: list[tuple[str, str, dict[str, str]]] = []
    storage: dict[str, bytes] = {}

    def handler(request: httpx.Request) -> httpx.Response:
        auth = request.headers.get("Authorization", "")
        calls.append((request.method, str(request.url), {"Authorization": auth}))
        path = request.url.path
        key = path.removeprefix("/test-bucket/")
        if request.method == "PUT":
            storage[key] = request.content
            return httpx.Response(200)
        if request.method == "GET":
            if key not in storage:
                return httpx.Response(404)
            return httpx.Response(200, content=storage[key])
        if request.method == "DELETE":
            if key not in storage:
                return httpx.Response(404)
            del storage[key]
            return httpx.Response(204)
        return httpx.Response(405)

    transport = httpx.MockTransport(handler)
    client = httpx.Client(transport=transport, follow_redirects=False)
    store = S3BlobStore(
        "https://s3.example.com",
        "test-bucket",
        "us-east-1",
        "AKIA_TEST",
        "secret-key-value",
        client=client,
    )
    key = "audio/1/2/0.wav"
    payload = b"wav-bytes"
    store.put(key, payload)
    assert store.get(key) == payload
    assert store.delete(key) is True
    assert store.delete(key) is False

    assert len(calls) >= 3
    for _method, url, headers in calls:
        assert url.startswith("https://s3.example.com/test-bucket/")
        assert headers["Authorization"].startswith("AWS4-HMAC-SHA256")
        assert "secret-key-value" not in headers["Authorization"]
    assert calls[0][0] == "PUT"
    assert "/test-bucket/audio/1/2/0.wav" in calls[0][1]


def test_signed_url_contains_key_and_expiry_not_secret() -> None:
    store = S3BlobStore(
        "https://s3.example.com",
        "buck",
        "eu-west-1",
        "AKID",
        "super-secret",
    )
    key = "audio/9/3/1.wav"
    url = store.signed_url(key, expires_in=120)
    assert key in url
    assert "X-Amz-Expires=120" in url
    assert "super-secret" not in url
    assert "X-Amz-Signature=" in url


def test_invalid_key_not_sent() -> None:
    store = S3BlobStore(
        "https://s3.example.com",
        "buck",
        "us-east-1",
        "AKID",
        "secret",
        client=httpx.Client(transport=httpx.MockTransport(lambda r: httpx.Response(500))),
    )
    with pytest.raises(CoachError, match="invalid blob key"):
        store.put("../escape.wav", b"x")


def test_hosted_blob_storage_enabled() -> None:
    settings = Settings(
        profile="hosted",
        host="127.0.0.1",
        auth_secret="x" * 16,
        google_client_id="gid",
        blob_endpoint="https://s3.example.com",
        blob_bucket="b",
        blob_access_key_id="k",
        blob_secret_access_key="s",
    )
    assert settings.hosted_blob_storage_enabled() is True