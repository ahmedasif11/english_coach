#!/usr/bin/env python3
"""One hosted smoke turn: sign-in, session, /ws/v1 hello → mode → text (ADR-020)."""
from __future__ import annotations

import asyncio
import json
import os
import sys
import time
from datetime import UTC, datetime, timedelta

import httpx
from websockets.asyncio.client import connect
from websockets.exceptions import ConnectionClosed

from backend.auth.google import sign_test_google_id_token

_API = "http://127.0.0.1:8765"
_ORIGIN = "http://127.0.0.1:8765"
_HOST_HDR = "127.0.0.1:8765"
_SMOKE_REPLY = "Smoke coach reply."


def _require_env(name: str) -> str:
    val = os.environ.get(name, "").strip()
    if not val:
        print(f"compose_smoke_ws: missing {name}", file=sys.stderr)
        sys.exit(1)
    return val


async def _run() -> None:
    auth_secret = _require_env("ENGLISH_COACH_AUTH_SECRET")
    client_id = _require_env("ENGLISH_COACH_GOOGLE_CLIENT_ID")
    hmac_key = auth_secret.encode("utf-8")
    exp = int((datetime.now(tz=UTC) + timedelta(hours=1)).timestamp())
    id_token = sign_test_google_id_token(
        hmac_key=hmac_key,
        client_id=client_id,
        sub="compose-smoke-script",
        exp=exp,
    )
    headers = {"Host": _HOST_HDR, "Origin": _ORIGIN}

    async with httpx.AsyncClient(timeout=30.0, verify=False) as client:
        tokens = (
            await client.post(
                f"{_API}/api/auth/google",
                json={"id_token": id_token},
                headers=headers,
            )
        ).raise_for_status().json()
        access = tokens["access_token"]
        bearer = {**headers, "Authorization": f"Bearer {access}"}

        sid = int(
            (
                await client.post(
                    f"{_API}/api/v1/sessions",
                    headers=bearer,
                    json={"mode": "conversation", "scenario": "cafe"},
                )
            ).raise_for_status().json()["id"]
        )
        ticket = (
            await client.post(f"{_API}/api/auth/ws-ticket", headers=bearer)
        ).raise_for_status().json()["ticket"]

    ws_url = f"ws://127.0.0.1:8765/ws/v1/session/{sid}"
    subprotocols = ["coach.v1", f"coach.token.{ticket}"]
    saw_smoke_text = False
    saw_audio = False
    deadline = time.monotonic() + 45.0

    async with connect(
        ws_url,
        additional_headers=headers,
        subprotocols=subprotocols,
        open_timeout=20,
    ) as ws:
        await ws.send(
            json.dumps(
                {
                    "t": "hello",
                    "v": 1,
                    "audio_in": "pcm16_16k",
                    "audio_out": ["pcm16_24k"],
                    "resume_after": None,
                }
            )
        )
        hello_ok = False
        while time.monotonic() < deadline:
            try:
                message = await asyncio.wait_for(ws.recv(), timeout=8.0)
            except TimeoutError:
                break
            except ConnectionClosed:
                break
            if isinstance(message, bytes):
                if message:
                    saw_audio = True
                continue
            payload = json.loads(message)
            if payload.get("t") == "hello_ok":
                hello_ok = True
                await ws.send(json.dumps({"t": "mode", "handsfree": False}))
                await ws.send(json.dumps({"t": "text", "text": "hello"}))
                continue
            if payload.get("t") == "coach" and _SMOKE_REPLY in str(payload.get("delta", "")):
                saw_smoke_text = True
            if hello_ok and saw_smoke_text and saw_audio:
                break

    if not saw_smoke_text:
        print("compose_smoke_ws: missing coach text with smoke reply", file=sys.stderr)
        sys.exit(1)
    if not saw_audio:
        print("compose_smoke_ws: missing binary audio frame", file=sys.stderr)
        sys.exit(1)
    print("compose_smoke_ws: ok")


def main() -> None:
    asyncio.run(_run())


if __name__ == "__main__":
    main()