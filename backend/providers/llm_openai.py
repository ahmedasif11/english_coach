from __future__ import annotations

import json
from collections.abc import AsyncIterator
from typing import Any

import httpx

from backend.core.errors import ProviderTimeout, ProviderUnavailable
from backend.providers.base import LLMOptions, Msg, Usage
from backend.providers.util import run_with_timeout


def _messages_payload(messages: list[Msg]) -> list[dict[str, str]]:
    return [{"role": m.role, "content": m.content} for m in messages]


def _chat_body(
    model: str,
    messages: list[Msg],
    *,
    schema: dict | None,
    stream: bool,
    options: LLMOptions,
) -> dict[str, Any]:
    body: dict[str, Any] = {
        "model": model,
        "messages": _messages_payload(messages),
        "temperature": options.temperature,
        "stream": stream,
    }
    if options.max_tokens is not None:
        body["max_tokens"] = options.max_tokens
    if options.stop:
        body["stop"] = list(options.stop)
    if options.seed is not None:
        body["seed"] = options.seed
    if schema is not None:
        body["response_format"] = {
            "type": "json_schema",
            "json_schema": {"name": "response", "schema": schema},
        }
    return body


class OpenAICompatibleLlmProvider:
    def __init__(
        self,
        *,
        base_url: str,
        api_key: str,
        model: str,
        timeout_s: float = 120.0,
        client: httpx.AsyncClient | None = None,
    ) -> None:
        self._base_url = base_url.rstrip("/")
        self._api_key = api_key
        self._model = model
        self._timeout_s = timeout_s
        self._owns_client = client is None
        self._client = client or httpx.AsyncClient(
            base_url=self._base_url,
            timeout=httpx.Timeout(self._timeout_s),
        )
        self.last_usage: Usage | None = None

    def _headers(self) -> dict[str, str]:
        return {"Authorization": f"Bearer {self._api_key}"}

    async def aclose(self) -> None:
        if self._owns_client:
            await self._client.aclose()

    def load(self) -> None:
        """Cloud model; no local load step."""

    async def unload(self) -> None:
        await self.aclose()

    async def chat(
        self,
        messages: list[Msg],
        *,
        schema: dict | None = None,
        stream: bool = False,
        options: LLMOptions,
    ) -> str | AsyncIterator[str]:
        body = _chat_body(
            self._model, messages, schema=schema, stream=stream, options=options
        )
        if stream:

            async def _stream() -> AsyncIterator[str]:
                try:
                    async with self._client.stream(
                        "POST",
                        "/chat/completions",
                        json=body,
                        headers=self._headers(),
                    ) as resp:
                        resp.raise_for_status()
                        async for line in resp.aiter_lines():
                            if not line or not line.startswith("data: "):
                                continue
                            payload = line.removeprefix("data: ").strip()
                            if payload == "[DONE]":
                                break
                            chunk = json.loads(payload)
                            choices = chunk.get("choices") or []
                            if not choices:
                                continue
                            delta = choices[0].get("delta", {}).get("content") or ""
                            if delta:
                                yield delta
                except httpx.TimeoutException as exc:
                    raise ProviderTimeout("OpenAI-compatible chat stream timed out") from exc
                except httpx.HTTPError as exc:
                    raise ProviderUnavailable(
                        "OpenAI-compatible chat stream failed"
                    ) from exc

            return _stream()

        try:
            resp = await run_with_timeout(
                self._client.post(
                    "/chat/completions",
                    json=body,
                    headers=self._headers(),
                ),
                self._timeout_s,
                label="OpenAI-compatible chat",
            )
            resp.raise_for_status()
        except httpx.TimeoutException as exc:
            raise ProviderTimeout("OpenAI-compatible chat timed out") from exc
        except httpx.HTTPError as exc:
            raise ProviderUnavailable("OpenAI-compatible chat failed") from exc
        data = resp.json()
        usage_raw = data.get("usage") or {}
        self.last_usage = Usage(
            input_tokens=int(usage_raw.get("prompt_tokens") or 0),
            output_tokens=int(usage_raw.get("completion_tokens") or 0),
            cached_tokens=int(usage_raw.get("cached_tokens") or 0),
        )
        choices = data.get("choices") or []
        if not choices:
            return ""
        return str(choices[0].get("message", {}).get("content") or "")

    async def prewarm(
        self,
        messages: list[Msg],
        *,
        options: LLMOptions | None = None,
    ) -> None:
        base = options or LLMOptions(temperature=0.0)
        opts = LLMOptions(
            temperature=base.temperature,
            max_tokens=1,
            seed=base.seed,
            stop=base.stop,
            extra=base.extra,
        )
        await self.chat(messages, stream=False, options=opts)