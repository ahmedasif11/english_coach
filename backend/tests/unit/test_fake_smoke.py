from __future__ import annotations

import asyncio
import json
import time
from datetime import UTC, datetime, timedelta
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from backend.auth.google import GoogleIdTokenVerifier, sign_test_google_id_token
from backend.auth.tokens import TokenService
from backend.core.clock import FixedClock
from backend.core.config import Settings, TurnPolicySettings, load_settings
from backend.core.errors import ConfigError
from backend.main import create_app
from backend.models_mgr.registry import load_manager_yaml
from backend.providers.base import LLMOptions, Msg
from backend.providers.fake_smoke import (
    SMOKE_FAKES_ENV,
    SMOKE_LLM_REPLY,
    validate_smoke_fake_configuration,
)
from backend.providers.models_config import ProviderRole
from backend.providers.provider_registry import default_provider_registry
from backend.storage.db import run_migrations
from backend.tests.conftest import schema_database_url
from backend.tests.unit.test_api_rest import _API_BASE, _ORIGIN_OK
from backend.tests.unit.test_api_v1 import _hello_json, _ws_headers

_REPO_ROOT = Path(__file__).resolve().parents[3]
_SMOKE_YAML = _REPO_ROOT / "deploy" / "models.smoke.yaml"
_AUTH_SECRET = "hosted-auth-secret-at-least-16"
_CLIENT_ID = "smoke-google-client-id.apps.googleusercontent.com"
_TEST_HMAC = _AUTH_SECRET.encode("utf-8")
_HOSTED_ENV = {"ENGLISH_COACH_PROFILE": "hosted", SMOKE_FAKES_ENV: "1"}


def _smoke_role_configs() -> dict[str, ProviderRole]:
    doc = load_manager_yaml(_SMOKE_YAML, environ=_HOSTED_ENV)
    return dict(doc.role_configs.items())


def test_local_offline_rejects_smoke_fakes_env(monkeypatch: pytest.MonkeyPatch) -> None:
    with pytest.raises(ConfigError, match="local-offline"):
        validate_smoke_fake_configuration(
            _smoke_role_configs(),
            environ={"ENGLISH_COACH_PROFILE": "local-offline", SMOKE_FAKES_ENV: "1"},
        )


def test_hosted_without_env_rejects_fake_yaml() -> None:
    with pytest.raises(ConfigError, match=SMOKE_FAKES_ENV):
        validate_smoke_fake_configuration(
            _smoke_role_configs(),
            environ={"ENGLISH_COACH_PROFILE": "hosted"},
        )


def test_hosted_with_env_returns_fixed_sentence(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("ENGLISH_COACH_PROFILE", "hosted")
    monkeypatch.setenv(SMOKE_FAKES_ENV, "1")
    load_manager_yaml(_SMOKE_YAML)
    registry = default_provider_registry()
    role = _smoke_role_configs()["conversation_llm"]

    async def _run() -> str:
        provider = registry.get_factory("fake")(role, {})
        out = await provider.chat(
            [Msg(role="user", content="hello")],
            stream=False,
            options=LLMOptions(),
        )
        assert isinstance(out, str)
        return out

    assert asyncio.run(_run()) == SMOKE_LLM_REPLY


def _hosted_smoke_settings(tmp_path: Path) -> Settings:
    local = load_settings(env={"ENGLISH_COACH_PROFILE": "local-offline"})
    return Settings(
        profile="hosted",
        host="127.0.0.1",
        port=local.port,
        data_dir=tmp_path,
        offline_guard=False,
        database_url=local.database_url,
        auth_secret=_AUTH_SECRET,
        google_client_id=_CLIENT_ID,
        cors_origins=(_ORIGIN_OK,),
        embed_worker=False,
        turn_policy=TurnPolicySettings(
            default_handsfree=False,
            min_utterance_ms=400,
            max_utterance_ms=30_000,
            preroll_ms=300,
        ),
    )


def test_ws_text_turn_with_smoke_fakes(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    _isolated_postgres_schema: str,
) -> None:
    monkeypatch.setenv("ENGLISH_COACH_PROFILE", "hosted")
    monkeypatch.setenv(SMOKE_FAKES_ENV, "1")
    monkeypatch.setenv("ENGLISH_COACH_MODELS_CONFIG", str(_SMOKE_YAML))
    monkeypatch.setenv("ENGLISH_COACH_AUTH_SECRET", _AUTH_SECRET)
    monkeypatch.setenv("ENGLISH_COACH_GOOGLE_CLIENT_ID", _CLIENT_ID)

    clock = FixedClock(datetime(2026, 6, 1, 12, 0, 0, tzinfo=UTC))
    settings = _hosted_smoke_settings(tmp_path).model_copy(
        update={"database_url": schema_database_url(_isolated_postgres_schema)}
    )
    run_migrations(settings)
    app = create_app(settings)
    app.state.clock = clock
    app.state.token_service = TokenService(_AUTH_SECRET, clock)
    app.state.google_id_token_verifier = GoogleIdTokenVerifier(
        client_id=_CLIENT_ID,
        hmac_key=_TEST_HMAC,
        clock=clock,
    )

    with TestClient(app, base_url=_API_BASE) as client:
        exp = int((clock.now() + timedelta(hours=1)).timestamp())
        id_token = sign_test_google_id_token(
            hmac_key=_TEST_HMAC,
            client_id=_CLIENT_ID,
            sub="compose-smoke-user",
            exp=exp,
        )
        tokens = client.post(
            "/api/auth/google",
            json={"id_token": id_token},
            headers={"Origin": _ORIGIN_OK},
        )
        assert tokens.status_code == 200
        access = tokens.json()["access_token"]
        bearer = {"Authorization": f"Bearer {access}", "Origin": _ORIGIN_OK}

        sid = int(
            client.post(
                "/api/v1/sessions",
                headers=bearer,
                json={"mode": "conversation", "scenario": "cafe"},
            ).json()["id"]
        )
        ticket = client.post("/api/auth/ws-ticket", headers=bearer).json()["ticket"]
        subs = ["coach.v1", f"coach.token.{ticket}"]

        saw_smoke_text = False
        saw_audio = False
        deadline = time.monotonic() + 30.0

        with client.websocket_connect(
            f"/ws/v1/session/{sid}",
            headers=_ws_headers(),
            subprotocols=subs,
        ) as ws:
            ws.send_json(_hello_json())
            while time.monotonic() < deadline:
                raw = ws.receive()
                if raw.get("type") == "websocket.disconnect":
                    break
                if raw.get("bytes") is not None:
                    saw_audio = True
                    continue
                text = raw.get("text")
                if text is None:
                    continue
                payload = json.loads(text)
                if payload.get("t") == "hello_ok":
                    ws.send_json({"t": "mode", "handsfree": False})
                    ws.send_json({"t": "text", "text": "hello"})
                    continue
                if payload.get("t") == "coach" and SMOKE_LLM_REPLY in str(
                    payload.get("delta", "")
                ):
                    saw_smoke_text = True
                if saw_smoke_text and saw_audio:
                    break

        assert saw_smoke_text, "expected coach text containing smoke reply"
        assert saw_audio, "expected at least one binary audio frame"