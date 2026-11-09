"""Thin httpx client for Ollama generate/tags on loopback only."""

from __future__ import annotations

import json
import time
from collections.abc import Iterator
from typing import Any
from urllib.parse import urlparse

import httpx
from pydantic import BaseModel, Field

ALLOWED_HOSTS = frozenset({"127.0.0.1", "localhost", "::1"})
DEFAULT_BASE = "http://127.0.0.1:11434"
UNLOAD_POLL_INTERVAL_S = 0.25
UNLOAD_MAX_WAIT_S = 15.0


def prompt_tokens_per_second(prompt_eval_count: int, prompt_eval_duration_ns: int) -> float | None:
    """Prompt prefill throughput; returns None if duration is zero or count is zero."""
    if prompt_eval_duration_ns <= 0 or prompt_eval_count <= 0:
        return None
    return prompt_eval_count / (prompt_eval_duration_ns / 1e9)


class GenerateStats(BaseModel):
    ttft_s: float = Field(description="Time to first token, seconds")
    total_s: float = Field(description="End-to-end generate time, seconds")
    eval_count: int = 0
    eval_duration_ns: int = 0
    prompt_eval_count: int = 0
    prompt_eval_duration_ns: int = 0
    tokens_per_second: float | None = None
    prompt_tokens_per_second: float | None = None
    measurement_label: str = "measured"


class OllamaClient:
    def __init__(self, base_url: str = DEFAULT_BASE, *, timeout_s: float = 600.0) -> None:
        self._base_url = _validate_base_url(base_url)
        self._client = httpx.Client(base_url=self._base_url, timeout=timeout_s)

    def close(self) -> None:
        self._client.close()

    def __enter__(self) -> OllamaClient:
        return self

    def __exit__(self, *exc: object) -> None:
        self.close()

    def list_models(self) -> list[str]:
        resp = self._client.get("/api/tags")
        resp.raise_for_status()
        data = resp.json()
        models = data.get("models") or []
        return [m.get("name", "") for m in models if m.get("name")]

    def loaded_models(self) -> list[str]:
        """Models currently resident in Ollama (GET /api/ps)."""
        resp = self._client.get("/api/ps")
        resp.raise_for_status()
        data = resp.json()
        models = data.get("models") or []
        return [m.get("name", "") for m in models if m.get("name")]

    def unload(self, model: str) -> None:
        resp = self._client.post(
            "/api/generate",
            json={"model": model, "prompt": "", "keep_alive": 0},
        )
        resp.raise_for_status()

    def unload_all_except(self, keep: str) -> list[str]:
        """
        Unload every loaded model except ``keep`` (keep_alive=0).

        Polls /api/ps until no other models remain or ``UNLOAD_MAX_WAIT_S`` elapses.
        Returns the list of models still loaded when polling finishes (normally only ``keep``).
        """
        for name in self.loaded_models():
            if name != keep:
                self.unload(name)

        deadline = time.monotonic() + UNLOAD_MAX_WAIT_S
        while time.monotonic() < deadline:
            resident = self.loaded_models()
            if all(m == keep for m in resident):
                return resident
            for name in resident:
                if name != keep:
                    self.unload(name)
            time.sleep(UNLOAD_POLL_INTERVAL_S)
        return self.loaded_models()

    def iter_generate_chunks(
        self,
        model: str,
        prompt: str,
        *,
        num_predict: int | None = None,
        temperature: float = 0.0,
        seed: int | None = None,
        keep_alive: str | int | None = None,
        think: bool | None = False,
        extra_options: dict[str, Any] | None = None,
        json_schema: dict[str, Any] | None = None,
    ) -> Iterator[tuple[str, dict[str, Any]]]:
        """Yield (response_text_delta, raw_chunk) until done."""
        options: dict[str, Any] = {"temperature": temperature}
        if num_predict is not None:
            options["num_predict"] = num_predict
        if seed is not None:
            options["seed"] = seed
        if extra_options:
            options.update(extra_options)

        body: dict[str, Any] = {
            "model": model,
            "prompt": prompt,
            "stream": True,
            "options": options,
        }
        if think is not None:
            body["think"] = think
        if json_schema is not None:
            body["format"] = json_schema
        if keep_alive is not None:
            body["keep_alive"] = keep_alive

        with self._client.stream("POST", "/api/generate", json=body) as resp:
            resp.raise_for_status()
            for line in resp.iter_lines():
                if not line:
                    continue
                chunk = json.loads(line)
                delta = chunk.get("response") or ""
                yield delta, chunk
                if chunk.get("done"):
                    break

    def generate_stream(
        self,
        model: str,
        prompt: str,
        *,
        num_predict: int | None = None,
        temperature: float = 0.0,
        seed: int | None = None,
        keep_alive: str | int | None = None,
        think: bool | None = False,
        extra_options: dict[str, Any] | None = None,
        json_schema: dict[str, Any] | None = None,
    ) -> GenerateStats:
        start = time.perf_counter()
        ttft: float | None = None
        final: dict[str, Any] | None = None

        for delta, chunk in self.iter_generate_chunks(
            model,
            prompt,
            num_predict=num_predict,
            temperature=temperature,
            seed=seed,
            keep_alive=keep_alive,
            think=think,
            extra_options=extra_options,
            json_schema=json_schema,
        ):
            if ttft is None and delta:
                ttft = time.perf_counter() - start
            if chunk.get("done"):
                final = chunk
                break

        total = time.perf_counter() - start
        if ttft is None:
            ttft = total
        if final is None:
            final = {}

        eval_count = int(final.get("eval_count") or 0)
        eval_dur = int(final.get("eval_duration") or 0)
        prompt_eval_count = int(final.get("prompt_eval_count") or 0)
        prompt_eval_dur = int(final.get("prompt_eval_duration") or 0)

        tps: float | None = None
        if eval_dur > 0 and eval_count > 0:
            tps = eval_count / (eval_dur / 1e9)

        prefill_tps = prompt_tokens_per_second(prompt_eval_count, prompt_eval_dur)

        return GenerateStats(
            ttft_s=ttft,
            total_s=total,
            eval_count=eval_count,
            eval_duration_ns=eval_dur,
            prompt_eval_count=prompt_eval_count,
            prompt_eval_duration_ns=prompt_eval_dur,
            tokens_per_second=tps,
            prompt_tokens_per_second=prefill_tps,
        )

    def version(self) -> str:
        resp = self._client.get("/api/version")
        resp.raise_for_status()
        return str(resp.json().get("version", ""))


def _validate_base_url(base_url: str) -> str:
    parsed = urlparse(base_url)
    host = parsed.hostname
    if host is None or host not in ALLOWED_HOSTS:
        msg = f"Ollama base URL must use loopback host (127.0.0.1); got {base_url!r}"
        raise ValueError(msg)
    if parsed.scheme not in ("http", "https"):
        msg = f"Unsupported URL scheme: {parsed.scheme!r}"
        raise ValueError(msg)
    return base_url.rstrip("/")
