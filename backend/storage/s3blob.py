from __future__ import annotations

import hashlib
import hmac
import logging
from collections.abc import Callable
from datetime import UTC, datetime
from urllib.parse import quote, urlencode, urlparse

import httpx

from backend.core.errors import CoachError
from backend.storage.blobs import _validate_key

_LOG = logging.getLogger(__name__)
_SERVICE = "s3"
_DEFAULT_TIMEOUT_S = 30.0
def _percent_encode(value: str, *, encode_slash: bool = True) -> str:
    return quote(value, safe="-_.~" if encode_slash else "/-_.~")


def _canonical_uri(bucket: str, key: str) -> str:
    bucket_part = _percent_encode(bucket, encode_slash=True)
    key_part = _percent_encode(key, encode_slash=False)
    return f"/{bucket_part}/{key_part}"


def _signing_key(secret_key: str, date_stamp: str, region: str, service: str) -> bytes:
    key = hmac.new(
        f"AWS4{secret_key}".encode(),
        date_stamp.encode("utf-8"),
        hashlib.sha256,
    ).digest()
    key = hmac.new(key, region.encode("utf-8"), hashlib.sha256).digest()
    key = hmac.new(key, service.encode("utf-8"), hashlib.sha256).digest()
    return hmac.new(key, b"aws4_request", hashlib.sha256).digest()


def _signed_headers(host: str, amz_date: str, payload_hash: str) -> dict[str, str]:
    return {
        "host": host,
        "x-amz-content-sha256": payload_hash,
        "x-amz-date": amz_date,
    }


def _canonical_headers(headers: dict[str, str]) -> str:
    items = sorted((k.lower(), v.strip()) for k, v in headers.items())
    return "".join(f"{k}:{v}\n" for k, v in items)


def _signed_headers_list(headers: dict[str, str]) -> str:
    return ";".join(sorted(k.lower() for k in headers))


def _canonical_request(
    *,
    method: str,
    canonical_uri: str,
    canonical_querystring: str,
    headers: dict[str, str],
    payload_hash: str,
) -> str:
    hdrs = dict(headers)
    hdrs.setdefault("x-amz-content-sha256", payload_hash)
    parts = [
        method,
        canonical_uri,
        canonical_querystring,
        _canonical_headers(hdrs),
        _signed_headers_list(hdrs),
        payload_hash,
    ]
    return "\n".join(parts)


def _string_to_sign(amz_date: str, credential_scope: str, canonical_request: str) -> str:
    cr_hash = hashlib.sha256(canonical_request.encode("utf-8")).hexdigest()
    return "\n".join(["AWS4-HMAC-SHA256", amz_date, credential_scope, cr_hash])


def _signature(secret_key: str, string_to_sign: str, *, date_stamp: str, region: str) -> str:
    key = _signing_key(secret_key, date_stamp, region, _SERVICE)
    return hmac.new(key, string_to_sign.encode("utf-8"), hashlib.sha256).hexdigest()


def _authorization_header(
    access_key_id: str,
    credential_scope: str,
    signed_headers: str,
    signature: str,
) -> str:
    return (
        f"AWS4-HMAC-SHA256 Credential={access_key_id}/{credential_scope}, "
        f"SignedHeaders={signed_headers}, Signature={signature}"
    )


def _object_url(endpoint: str, bucket: str, key: str) -> str:
    base = endpoint.rstrip("/")
    return f"{base}/{bucket}/{key}"


class S3BlobStore:
    """Path-style S3-compatible blob store using httpx and AWS SigV4."""

    def __init__(
        self,
        endpoint: str,
        bucket: str,
        region: str,
        access_key_id: str,
        secret_access_key: str,
        *,
        client: httpx.Client | None = None,
        client_factory: Callable[[], httpx.Client] | None = None,
    ) -> None:
        self._endpoint = endpoint.rstrip("/")
        self._bucket = bucket
        self._region = region
        self._access_key_id = access_key_id
        self._secret_access_key = secret_access_key
        parsed = urlparse(self._endpoint)
        if not parsed.scheme or not parsed.netloc:
            msg = "invalid blob endpoint URL"
            raise CoachError(msg)
        self._host = parsed.netloc
        self._owns_client = client is None and client_factory is None
        if client is not None:
            self._client = client
        elif client_factory is not None:
            self._client = client_factory()
        else:
            self._client = httpx.Client(
                timeout=_DEFAULT_TIMEOUT_S,
                follow_redirects=False,
            )

    def close(self) -> None:
        if self._owns_client:
            self._client.close()

    def _timestamps(self) -> tuple[str, str]:
        now = datetime.now(tz=UTC)
        amz_date = now.strftime("%Y%m%dT%H%M%SZ")
        date_stamp = now.strftime("%Y%m%d")
        return amz_date, date_stamp

    def _credential_scope(self, date_stamp: str) -> str:
        return f"{date_stamp}/{self._region}/{_SERVICE}/aws4_request"

    def _sign_request(
        self,
        method: str,
        key: str,
        *,
        payload: bytes = b"",
        query_params: dict[str, str] | None = None,
    ) -> tuple[str, dict[str, str]]:
        _validate_key(key)
        amz_date, date_stamp = self._timestamps()
        payload_hash = hashlib.sha256(payload).hexdigest()
        headers = _signed_headers(self._host, amz_date, payload_hash)
        canonical_uri = _canonical_uri(self._bucket, key)
        canonical_qs = ""
        if query_params:
            canonical_qs = "&".join(
                f"{_percent_encode(k, encode_slash=True)}={_percent_encode(v, encode_slash=True)}"
                for k, v in sorted(query_params.items())
            )
        cred_scope = self._credential_scope(date_stamp)
        canonical = _canonical_request(
            method=method,
            canonical_uri=canonical_uri,
            canonical_querystring=canonical_qs,
            headers=headers,
            payload_hash=payload_hash,
        )
        sts = _string_to_sign(amz_date, cred_scope, canonical)
        sig = _signature(
            self._secret_access_key,
            sts,
            date_stamp=date_stamp,
            region=self._region,
        )
        signed_hdr_names = _signed_headers_list(headers)
        auth = _authorization_header(self._access_key_id, cred_scope, signed_hdr_names, sig)
        req_headers = {
            "Host": self._host,
            "x-amz-date": amz_date,
            "x-amz-content-sha256": payload_hash,
            "Authorization": auth,
        }
        if method == "PUT":
            req_headers["Content-Type"] = "audio/wav"
        url = _object_url(self._endpoint, self._bucket, key)
        if canonical_qs:
            url = f"{url}?{canonical_qs}"
        return url, req_headers

    def put(self, key: str, data: bytes) -> None:
        url, headers = self._sign_request("PUT", key, payload=data)
        response = self._client.put(url, headers=headers, content=data)
        if response.status_code >= 400:
            msg = f"S3 put failed for key {key!r}: HTTP {response.status_code}"
            _LOG.warning(msg)
            raise CoachError(msg)

    def get(self, key: str) -> bytes:
        url, headers = self._sign_request("GET", key)
        response = self._client.get(url, headers=headers)
        if response.status_code == 404:
            msg = f"blob not found: {key}"
            raise CoachError(msg)
        if response.status_code >= 400:
            msg = f"S3 get failed for key {key!r}: HTTP {response.status_code}"
            _LOG.warning(msg)
            raise CoachError(msg)
        return response.content

    def delete(self, key: str) -> bool:
        url, headers = self._sign_request("DELETE", key)
        response = self._client.delete(url, headers=headers)
        if response.status_code == 404:
            return False
        if response.status_code >= 400:
            msg = f"S3 delete failed for key {key!r}: HTTP {response.status_code}"
            _LOG.warning(msg)
            raise CoachError(msg)
        return True

    def signed_url(self, key: str, expires_in: int = 120) -> str:
        _validate_key(key)
        amz_date, date_stamp = self._timestamps()
        cred_scope = self._credential_scope(date_stamp)
        credential = f"{self._access_key_id}/{cred_scope}"
        query: dict[str, str] = {
            "X-Amz-Algorithm": "AWS4-HMAC-SHA256",
            "X-Amz-Credential": credential,
            "X-Amz-Date": amz_date,
            "X-Amz-Expires": str(expires_in),
            "X-Amz-SignedHeaders": "host",
        }
        canonical_uri = _canonical_uri(self._bucket, key)
        canonical_qs = "&".join(
            f"{quote(k, safe='')}={quote(v, safe='')}" for k, v in sorted(query.items())
        )
        headers = {"host": self._host}
        canonical = _canonical_request(
            method="GET",
            canonical_uri=canonical_uri,
            canonical_querystring=canonical_qs,
            headers=headers,
            payload_hash="UNSIGNED-PAYLOAD",
        )
        sts = _string_to_sign(amz_date, cred_scope, canonical)
        sig = _signature(
            self._secret_access_key,
            sts,
            date_stamp=date_stamp,
            region=self._region,
        )
        query["X-Amz-Signature"] = sig
        qs = urlencode(sorted(query.items()))
        return f"{_object_url(self._endpoint, self._bucket, key)}?{qs}"