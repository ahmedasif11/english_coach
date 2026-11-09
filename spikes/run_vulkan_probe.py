"""Ollama Vulkan vs CPU A/B on temporary ports (does not touch :11434)."""

from __future__ import annotations

import argparse
import contextlib
import json
import os
import re
import secrets
import signal
import subprocess
import time
from datetime import UTC, datetime
from pathlib import Path
from typing import Any, Literal

from spikes.fixtures import prompts_for_set
from spikes.ollama_client import OllamaClient
from spikes.report import SpikeReport, host_info, write_report
from spikes.timing import percentile_nearest_rank

Backend = Literal["cpu", "vulkan"]
PROMPT_SPECS: dict[str, str] = {
    "prefill_250": "medium",
    "prefill_1000": "long",
}


def cold_prefill_prompt(base: str, *, run: int) -> str:
    token = secrets.token_hex(4)
    return f"[nonce:{token} r{run}]\n{base}"


def _wait_port(port: int, *, timeout_s: float = 90.0) -> bool:
    import httpx

    url = f"http://127.0.0.1:{port}/api/version"
    deadline = time.monotonic() + timeout_s
    while time.monotonic() < deadline:
        try:
            r = httpx.get(url, timeout=1.0)
            if r.status_code == 200:
                return True
        except httpx.HTTPError:
            pass
        time.sleep(0.5)
    return False


def _start_server(
    port: int, *, vulkan: bool, log_path: Path
) -> tuple[subprocess.Popen[bytes], object]:
    env = os.environ.copy()
    env["OLLAMA_HOST"] = f"127.0.0.1:{port}"
    env.pop("OLLAMA_VULKAN", None)
    if vulkan:
        env["OLLAMA_VULKAN"] = "1"
    log_path.parent.mkdir(parents=True, exist_ok=True)
    log_fp = log_path.open("w", encoding="utf-8")
    proc = subprocess.Popen(
        ["ollama", "serve"],
        env=env,
        stdout=log_fp,
        stderr=subprocess.STDOUT,
        start_new_session=True,
    )
    return proc, log_fp


def _stop_server(proc: subprocess.Popen[bytes], log_fp: object) -> str:
    with contextlib.suppress(ProcessLookupError):
        os.killpg(proc.pid, signal.SIGTERM)
    try:
        proc.wait(timeout=15)
    except subprocess.TimeoutExpired:
        with contextlib.suppress(ProcessLookupError):
            os.killpg(proc.pid, signal.SIGKILL)
        proc.wait(timeout=5)
    if hasattr(log_fp, "close"):
        log_fp.close()
    return ""


def _log_gpu_hints(log_path: Path) -> dict[str, Any]:
    if not log_path.is_file():
        return {"iris_xe_mentioned": False, "vulkan_mentioned": False, "snippets": []}
    text = log_path.read_text(encoding="utf-8", errors="replace")
    lower = text.lower()
    snippets: list[str] = []
    for line in text.splitlines():
        if re.search(r"iris\s*xe|vulkan|igpu", line, re.I):
            snippets.append(line.strip()[:200])
    return {
        "iris_xe_mentioned": "iris" in lower and "xe" in lower,
        "vulkan_mentioned": "vulkan" in lower,
        "snippets": snippets[:8],
    }


def _benchmark_backend(
    backend: Backend,
    port: int,
    model: str,
    *,
    runs: int = 3,
    num_predict: int = 80,
) -> tuple[list[dict[str, Any]], dict[str, Any]]:
    vulkan = backend == "vulkan"
    log_path = Path(f"spikes/out/ollama-{backend}-{port}.log")
    proc, log_fp = _start_server(port, vulkan=vulkan, log_path=log_path)
    rows: list[dict[str, Any]] = []
    client: OllamaClient | None = None
    try:
        if not _wait_port(port):
            msg = f"server not ready on {port} ({backend})"
            raise RuntimeError(msg)
        client = OllamaClient(base_url=f"http://127.0.0.1:{port}")
        installed = client.list_models()
        if model not in installed:
            msg = f"model {model!r} missing on temp server"
            raise RuntimeError(msg)
        client.unload_all_except(model)
        for prompt_name, set_name in PROMPT_SPECS.items():
            base = prompts_for_set(set_name)[0]  # type: ignore[arg-type]
            for run in range(1, runs + 1):
                prompt = cold_prefill_prompt(base, run=run)
                stats = client.generate_stream(
                    model, prompt, num_predict=num_predict, think=False
                )
                rows.append(
                    {
                        "backend": backend,
                        "prompt_name": prompt_name,
                        "run": run,
                        "prompt_eval_count": stats.prompt_eval_count,
                        "prefill_tok_s": stats.prompt_tokens_per_second,
                        "gen_tok_s": stats.tokens_per_second,
                        "ttft_s": stats.ttft_s,
                        "total_s": stats.total_s,
                    }
                )
    finally:
        if client is not None:
            client.close()
        _stop_server(proc, log_fp)
    return rows, _log_gpu_hints(log_path)


def run_ab(
    model: str,
    *,
    runs: int = 3,
    port_vulkan: int = 11500,
    port_cpu: int = 11501,
) -> dict[str, Any]:
    all_rows: list[dict[str, Any]] = []
    log_hints: dict[str, Any] = {}
    for backend, port in (("vulkan", port_vulkan), ("cpu", port_cpu)):
        rows, hints = _benchmark_backend(backend, port, model, runs=runs)
        all_rows.extend(rows)
        log_hints[backend] = hints
    return {"model": model, "runs": runs, "results": all_rows, "log_hints": log_hints}


def _summarize(
    rows: list[dict[str, Any]], backend: Backend, prompt_name: str
) -> dict[str, float | None]:
    subset = [r for r in rows if r["backend"] == backend and r["prompt_name"] == prompt_name]
    prefill = [r["prefill_tok_s"] for r in subset if r["prefill_tok_s"] is not None]
    gen = [r["gen_tok_s"] for r in subset if r["gen_tok_s"] is not None]
    return {
        "prefill_p50": percentile_nearest_rank(prefill, 50) if prefill else None,
        "prefill_p95": percentile_nearest_rank(prefill, 95) if prefill else None,
        "gen_p50": percentile_nearest_rank(gen, 50) if gen else None,
        "gen_p95": percentile_nearest_rank(gen, 95) if gen else None,
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Vulkan vs CPU Ollama A/B (temp servers)")
    parser.add_argument("--model", default="qwen3:1.7b")
    parser.add_argument("--runs", type=int, default=3)
    parser.add_argument("--port-vulkan", type=int, default=11500)
    parser.add_argument("--port-cpu", type=int, default=11501)
    parser.add_argument("--write-report", action="store_true")
    args = parser.parse_args(argv)
    out = run_ab(
        args.model,
        runs=args.runs,
        port_vulkan=args.port_vulkan,
        port_cpu=args.port_cpu,
    )
    print(json.dumps(out, indent=2))
    for prompt_name in PROMPT_SPECS:
        cpu = _summarize(out["results"], "cpu", prompt_name)
        vk = _summarize(out["results"], "vulkan", prompt_name)
        print(
            f"{prompt_name}: CPU prefill_p50={cpu['prefill_p50']} gen_p50={cpu['gen_p50']} | "
            f"Vulkan prefill_p50={vk['prefill_p50']} gen_p50={vk['gen_p50']}"
        )
    print("log_hints:", out["log_hints"])
    if args.write_report:
        report = SpikeReport(
            spike_id="S1-vulkan-ab",
            created_at=datetime.now(UTC).isoformat(),
            host=host_info(),
            results=out["results"],
            notes=json.dumps(out["log_hints"]),
        )
        path = write_report(report)
        print(f"wrote {path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
