import json
import time

import httpx
import pytest

from spikes.ollama_client import (
    OllamaClient,
    _validate_base_url,
    prompt_tokens_per_second,
)


def test_reject_non_loopback_host() -> None:
    with pytest.raises(ValueError, match="loopback"):
        _validate_base_url("http://192.168.1.1:11434")
    with pytest.raises(ValueError, match="loopback"):
        OllamaClient("http://example.com:11434")


def test_prompt_tokens_per_second_guard() -> None:
    assert prompt_tokens_per_second(100, 1_000_000_000) == pytest.approx(100.0)
    assert prompt_tokens_per_second(0, 1_000_000_000) is None
    assert prompt_tokens_per_second(10, 0) is None


def test_generate_stream_parses_ndjson_stats() -> None:
    lines = [
        json.dumps({"response": "Hel", "done": False}),
        json.dumps({"response": "lo", "done": False}),
        json.dumps(
            {
                "response": "",
                "done": True,
                "eval_count": 4,
                "eval_duration": 2_000_000_000,
                "prompt_eval_count": 10,
                "prompt_eval_duration": 500_000_000,
            }
        ),
    ]
    body = "\n".join(lines) + "\n"

    def handler(request: httpx.Request) -> httpx.Response:
        if request.url.path == "/api/generate":
            return httpx.Response(200, content=body.encode())
        return httpx.Response(404)

    transport = httpx.MockTransport(handler)
    with httpx.Client(transport=transport, base_url="http://127.0.0.1:11434") as http:
        client = OllamaClient()
        client._client = http  # noqa: SLF001
        stats = client.generate_stream("m", "hi", num_predict=8, think=False)

    assert stats.eval_count == 4
    assert stats.prompt_eval_count == 10
    assert stats.tokens_per_second == pytest.approx(2.0)
    assert stats.prompt_tokens_per_second == pytest.approx(20.0)
    assert stats.ttft_s <= stats.total_s
    assert stats.measurement_label == "measured"


def test_list_models_tags() -> None:
    payload = {"models": [{"name": "qwen3:1.7b"}, {"name": "gemma3:4b"}]}

    def handler(request: httpx.Request) -> httpx.Response:
        if request.url.path == "/api/tags":
            return httpx.Response(200, json=payload)
        return httpx.Response(404)

    transport = httpx.MockTransport(handler)
    with httpx.Client(transport=transport, base_url="http://127.0.0.1:11434") as http:
        client = OllamaClient()
        client._client = http  # noqa: SLF001
        names = client.list_models()
    assert names == ["qwen3:1.7b", "gemma3:4b"]


def test_loaded_models_ps() -> None:
    payload = {"models": [{"name": "qwen3:1.7b"}, {"name": "qwen3:4b-instruct"}]}

    def handler(request: httpx.Request) -> httpx.Response:
        if request.url.path == "/api/ps":
            return httpx.Response(200, json=payload)
        return httpx.Response(404)

    transport = httpx.MockTransport(handler)
    with httpx.Client(transport=transport, base_url="http://127.0.0.1:11434") as http:
        client = OllamaClient()
        client._client = http  # noqa: SLF001
        assert client.loaded_models() == ["qwen3:1.7b", "qwen3:4b-instruct"]


def test_unload_all_except() -> None:
    resident = ["qwen3:1.7b", "qwen3:4b-instruct"]
    unload_calls: list[str] = []

    def handler(request: httpx.Request) -> httpx.Response:
        if request.url.path == "/api/ps":
            return httpx.Response(200, json={"models": [{"name": m} for m in resident]})
        if request.url.path == "/api/generate":
            body = json.loads(request.content.decode())
            model = body.get("model")
            if body.get("keep_alive") == 0 and model in resident and model != "qwen3:1.7b":
                resident.remove(model)
                unload_calls.append(model)
            return httpx.Response(200, json={"done": True})
        return httpx.Response(404)

    transport = httpx.MockTransport(handler)
    with httpx.Client(transport=transport, base_url="http://127.0.0.1:11434") as http:
        client = OllamaClient()
        client._client = http  # noqa: SLF001
        still = client.unload_all_except("qwen3:1.7b")

    assert unload_calls == ["qwen3:4b-instruct"]
    assert still == ["qwen3:1.7b"]


def test_unload_all_except_polls_until_clear(monkeypatch: pytest.MonkeyPatch) -> None:
    resident = ["qwen3:4b-instruct"]
    calls = {"ps": 0}

    def handler(request: httpx.Request) -> httpx.Response:
        if request.url.path == "/api/ps":
            calls["ps"] += 1
            if calls["ps"] < 3:
                return httpx.Response(200, json={"models": [{"name": "qwen3:4b-instruct"}]})
            resident.clear()
            return httpx.Response(200, json={"models": []})
        if request.url.path == "/api/generate":
            return httpx.Response(200, json={"done": True})
        return httpx.Response(404)

    sleeps: list[float] = []
    monkeypatch.setattr(time, "sleep", lambda s: sleeps.append(s))
    monkeypatch.setattr(
        "spikes.ollama_client.UNLOAD_MAX_WAIT_S",
        5.0,
    )

    transport = httpx.MockTransport(handler)
    with httpx.Client(transport=transport, base_url="http://127.0.0.1:11434") as http:
        client = OllamaClient()
        client._client = http  # noqa: SLF001
        still = client.unload_all_except("qwen3:1.7b")

    assert still == []
    assert len(sleeps) >= 1
