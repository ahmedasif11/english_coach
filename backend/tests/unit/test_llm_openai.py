from __future__ import annotations

import asyncio
import json

import httpx

from backend.providers.base import LLMOptions, Msg
from backend.providers.llm_openai import OpenAICompatibleLlmProvider


def test_openai_non_stream_chat() -> None:
    async def _run() -> None:
        captured: dict = {}

        def handler(request: httpx.Request) -> httpx.Response:
            assert request.url.path.endswith("/chat/completions")
            assert request.headers["authorization"] == "Bearer sk-unit"
            captured["body"] = json.loads(request.content)
            return httpx.Response(
                200,
                json={"choices": [{"message": {"content": "Hi there"}}]},
            )

        transport = httpx.MockTransport(handler)
        async with httpx.AsyncClient(
            transport=transport, base_url="https://api.openai.com/v1"
        ) as client:
            llm = OpenAICompatibleLlmProvider(
                base_url="https://api.openai.com/v1",
                api_key="sk-unit",
                model="gpt-4o-mini",
                client=client,
                timeout_s=5.0,
            )
            out = await llm.chat(
                [Msg(role="user", content="Hello")],
                stream=False,
                options=LLMOptions(temperature=0.0, max_tokens=42, extra={"num_ctx": 8192}),
            )
        assert out == "Hi there"
        assert captured["body"]["max_tokens"] == 42
        assert "num_ctx" not in captured["body"]

    asyncio.run(_run())


def test_openai_stream_yields_deltas_until_done() -> None:
    async def _run() -> None:
        sse = (
            'data: {"choices":[{"delta":{"content":"Hel"}}]}\n\n'
            'data: {"choices":[{"delta":{"content":"lo"}}]}\n\n'
            "data: [DONE]\n\n"
        )

        def handler(request: httpx.Request) -> httpx.Response:
            body = json.loads(request.content)
            assert body["stream"] is True
            return httpx.Response(200, content=sse.encode())

        transport = httpx.MockTransport(handler)
        async with httpx.AsyncClient(
            transport=transport, base_url="https://api.openai.com/v1"
        ) as client:
            llm = OpenAICompatibleLlmProvider(
                base_url="https://api.openai.com/v1",
                api_key="sk-unit",
                model="m",
                client=client,
                timeout_s=5.0,
            )
            stream = await llm.chat(
                [Msg(role="user", content="x")],
                stream=True,
                options=LLMOptions(),
            )
            parts = [p async for p in stream]  # type: ignore[union-attr]

        assert parts == ["Hel", "lo"]

    asyncio.run(_run())


def test_openai_schema_sets_response_format() -> None:
    async def _run() -> None:
        captured: dict = {}

        def handler(request: httpx.Request) -> httpx.Response:
            captured["body"] = json.loads(request.content)
            return httpx.Response(
                200,
                json={"choices": [{"message": {"content": "{}"}}]},
            )

        transport = httpx.MockTransport(handler)
        schema = {"type": "object", "properties": {"x": {"type": "string"}}}
        async with httpx.AsyncClient(
            transport=transport, base_url="https://api.openai.com/v1"
        ) as client:
            llm = OpenAICompatibleLlmProvider(
                base_url="https://api.openai.com/v1",
                api_key="sk-unit",
                model="m",
                client=client,
                timeout_s=5.0,
            )
            await llm.chat(
                [Msg(role="user", content="x")],
                schema=schema,
                stream=False,
                options=LLMOptions(),
            )
        rf = captured["body"]["response_format"]
        assert rf["type"] == "json_schema"
        assert rf["json_schema"]["name"] == "response"
        assert rf["json_schema"]["schema"] == schema

    asyncio.run(_run())