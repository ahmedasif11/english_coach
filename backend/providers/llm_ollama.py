from __future__ import annotations

import json
from collections.abc import AsyncIterator
from ipaddress import ip_address
from typing import Any
from urllib.parse import urlparse

import httpx

from backend.core.errors import ProviderTimeout, ProviderUnavailable
from backend.providers.base import LLMOptions, Msg, ProviderCapabilities, Usage
from backend.providers.models_config import load_models_roles, parse_ollama_model
from backend.providers.util import run_with_timeout

_ALLOWLIST_HOSTS = frozenset({"127.0.0.1", "localhost", "::1"})


def validate_ollama_base_url(base_url: str) -> str:
    parsed = urlparse(base_url)
    host = parsed.hostname
    if host is None:
        msg = f"Ollama base URL must use loopback host; got {base_url!r}"
        raise ValueError(msg)
    if host in _ALLOWLIST_HOSTS:
        pass
    else:
        try:
            if not ip_address(host).is_loopback:
                raise ValueError
        except ValueError as exc:
            msg = f"Ollama base URL must use loopback host (127.0.0.1); got {base_url!r}"
            raise ValueError(msg) from exc
    if parsed.scheme not in ("http", "https"):
        msg = f"Unsupported URL scheme: {parsed.scheme!r}"
        raise ValueError(msg)
    return base_url.rstrip("/")


def _messages_payload(messages: list[Msg]) -> list[dict[str, str]]:
    return [{"role": m.role, "content": m.content} for m in messages]


def _options_payload(options: LLMOptions) -> dict[str, Any]:
    payload: dict[str, Any] = {"temperature": options.temperature}
    if options.max_tokens is not None:
        payload["num_predict"] = options.max_tokens
    if options.seed is not None:
        payload["seed"] = options.seed
    if options.stop:
        payload["stop"] = list(options.stop)
    extra = dict(options.extra or {})
    if "num_ctx" in extra:
        payload["num_ctx"] = extra["num_ctx"]
    return payload


class OllamaLlmProvider:
    CAPABILITIES = ProviderCapabilities(
        streaming=True,
        structured_output=True,
        seed=True,
        prewarm=True,
    )

    def __init__(
        self,
        *,
        base_url: str = "http://127.0.0.1:11434",
        model: str,
        timeout_s: float = 120.0,
        client: httpx.AsyncClient | None = None,
    ) -> None:
        self._base_url = validate_ollama_base_url(base_url)
        self._model = model
        self._timeout_s = timeout_s
        self._owns_client = client is None
        self._client = client or httpx.AsyncClient(
            base_url=self._base_url,
            timeout=httpx.Timeout(self._timeout_s),
        )
        self.last_usage: Usage | None = None

    async def aclose(self) -> None:
        if self._owns_client:
            await self._client.aclose()

    def _chat_body(
        self,
        messages: list[Msg],
        *,
        schema: dict | None,
        stream: bool,
        options: LLMOptions,
    ) -> dict[str, Any]:
        extra = dict(options.extra or {})
        body: dict[str, Any] = {
            "model": self._model,
            "messages": _messages_payload(messages),
            "stream": stream,
            "think": bool(extra.get("think", False)),
            "options": _options_payload(options),
        }
        if schema is not None:
            body["format"] = schema
        keep_alive = extra.get("keep_alive")
        if keep_alive is not None:
            body["keep_alive"] = keep_alive
        return body

    async def chat(
        self,
        messages: list[Msg],
        *,
        schema: dict | None = None,
        stream: bool = False,
        options: LLMOptions,
    ) -> str | AsyncIterator[str]:
        body = self._chat_body(messages, schema=schema, stream=stream, options=options)
        if stream:

            async def _stream() -> AsyncIterator[str]:
                self.last_usage = None
                out_chars = 0
                try:
                    async with self._client.stream("POST", "/api/chat", json=body) as resp:
                        resp.raise_for_status()
                        async for line in resp.aiter_lines():
                            if not line:
                                continue
                            chunk = json.loads(line)
                            delta = chunk.get("message", {}).get("content") or ""
                            if delta:
                                out_chars += len(delta)
                                yield delta
                            if chunk.get("done"):
                                self.last_usage = Usage(
                                    input_tokens=int(chunk.get("prompt_eval_count") or 0),
                                    output_tokens=int(chunk.get("eval_count") or 0),
                                    characters=out_chars,
                                )
                                break
                except httpx.TimeoutException as exc:
                    raise ProviderTimeout("Ollama chat stream timed out") from exc
                except httpx.HTTPError as exc:
                    raise ProviderUnavailable(f"Ollama chat failed: {exc}") from exc

            return _stream()

        try:
            resp = await run_with_timeout(
                self._client.post("/api/chat", json=body),
                self._timeout_s,
                label="Ollama chat",
            )
            resp.raise_for_status()
        except httpx.TimeoutException as exc:
            raise ProviderTimeout("Ollama chat timed out") from exc
        except httpx.HTTPError as exc:
            raise ProviderUnavailable(f"Ollama chat failed: {exc}") from exc
        data = resp.json()
        content = str(data.get("message", {}).get("content") or "")
        self.last_usage = Usage(
            input_tokens=int(data.get("prompt_eval_count") or 0),
            output_tokens=int(data.get("eval_count") or 0),
            characters=len(content),
        )
        return content

    def load(self) -> None:
        """Resident memory is in the Ollama runner; ModelManager accounts by estimate."""

    async def unload(self) -> None:
        if not self._client.is_closed:
            body = {"model": self._model, "prompt": "", "keep_alive": 0}
            try:
                resp = await run_with_timeout(
                    self._client.post("/api/generate", json=body),
                    self._timeout_s,
                    label="Ollama unload",
                )
                resp.raise_for_status()
            except httpx.HTTPError:
                pass
        if self._owns_client and not self._client.is_closed:
            await self._client.aclose()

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


def ollama_model_from_config(ref: str | None = None) -> str:
    if ref is not None:
        return parse_ollama_model(ref)
    return load_models_roles().conversation_llm