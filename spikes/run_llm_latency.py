"""CLI: S1 LLM latency probe against local Ollama."""

from __future__ import annotations

import argparse
import secrets
import sys
from datetime import UTC, datetime
from typing import Any, Literal

from spikes.fixtures import PromptSetName, prompts_for_set
from spikes.memory import RssSampler, find_ollama_runner_pids, system_memory_snapshot
from spikes.ollama_client import OllamaClient
from spikes.report import SpikeReport, host_info, write_report
from spikes.timing import percentile_nearest_rank

Mode = Literal["warm_cache", "cold_prefill"]

MEMORY_PRESSURE_AVAILABLE_MB = 3000.0
MEMORY_PRESSURE_SWAP_MB = 500.0


def cold_prefill_prompt(base: str, *, prompt_index: int, run: int) -> str:
    """
    Prepend a unique nonce so Ollama cannot reuse the prompt/KV prefix cache.

    Measures cold *prefill* cost per run, not full model load/unload (no reload between runs).
    """
    token = secrets.token_hex(4)
    return f"[nonce:{token} p{prompt_index} r{run}]\n{base}"


def _measured(value: float | int | None) -> dict[str, Any]:
    return {"value": value, "measurement_label": "measured"}


def _run_probe(
    model: str,
    runs: int,
    prompt_set: PromptSetName | str,
    num_predict: int,
    *,
    cold: bool = False,
) -> int:
    try:
        client = OllamaClient()
    except ValueError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 1

    try:
        try:
            client.version()
        except Exception as exc:
            print(
                f"error: Ollama is not reachable at http://127.0.0.1:11434 ({exc!s})",
                file=sys.stderr,
            )
            return 1

        installed = client.list_models()
        if model not in installed:
            print(
                f"error: model {model!r} is not installed. "
                f"Available: {', '.join(installed) or '(none)'}",
                file=sys.stderr,
            )
            return 1

        mem_before = system_memory_snapshot()
        note_parts: list[str] = [
            f"prompt_set={prompt_set}",
            f"runs={runs}",
            f"num_predict={num_predict}",
            f"cold_prefill={cold}",
        ]
        if mem_before.available_mb < MEMORY_PRESSURE_AVAILABLE_MB:
            note_parts.append(
                f"memory_pressure: available_ram_mb={mem_before.available_mb:.0f} "
                f"< {MEMORY_PRESSURE_AVAILABLE_MB:.0f}"
            )
        if mem_before.swap_used_mb > MEMORY_PRESSURE_SWAP_MB:
            note_parts.append(
                f"memory_pressure: swap_used_mb={mem_before.swap_used_mb:.0f} "
                f"> {MEMORY_PRESSURE_SWAP_MB:.0f}"
            )

        resident_before = client.loaded_models()
        note_parts.append(f"loaded_models_before_unload={resident_before!r}")

        resident_after_unload = client.unload_all_except(model)
        note_parts.append(f"loaded_models_after_unload={resident_after_unload!r}")

        prompts = prompts_for_set(prompt_set)  # type: ignore[arg-type]
        mode: Mode = "cold_prefill" if cold else "warm_cache"

        client.generate_stream(
            model,
            prompts[0] if not cold else cold_prefill_prompt(prompts[0], prompt_index=0, run=0),
            num_predict=num_predict,
            think=False,
        )

        runner_pids = find_ollama_runner_pids()
        note_parts.append(f"runner_pids={runner_pids!r}")

        results: list[dict[str, Any]] = []
        header = (
            f"{'prompt':<8} {'run':>3} {'mode':<12} {'TTFT_s':>8} {'prefill/s':>9} "
            f"{'tok/s':>7} {'total_s':>8} {'peak_MB':>8}"
        )
        print(header)
        print("-" * len(header))

        for pidx, prompt in enumerate(prompts):
            label = f"p{pidx}"
            for run in range(1, runs + 1):
                effective = (
                    cold_prefill_prompt(prompt, prompt_index=pidx, run=run) if cold else prompt
                )
                with RssSampler(
                    interval_s=0.25,
                    extra_pids=runner_pids,
                    include_self=False,
                    name_contains=None,
                    per_process=True,
                ) as sampler:
                    stats = client.generate_stream(
                        model,
                        effective,
                        num_predict=num_predict,
                        think=False,
                    )
                    peak = sampler.peak_mb
                    rss_by_proc = sampler.peak_rss_by_process

                prefill = stats.prompt_tokens_per_second
                row = {
                    "prompt_index": pidx,
                    "prompt_label": label,
                    "run": run,
                    "mode": mode,
                    "model": model,
                    "num_predict": num_predict,
                    "ttft_s": _measured(stats.ttft_s),
                    "total_s": _measured(stats.total_s),
                    "tokens_per_second": _measured(stats.tokens_per_second),
                    "prompt_tokens_per_second": _measured(prefill),
                    "prompt_eval_count": stats.prompt_eval_count,
                    "eval_count": stats.eval_count,
                    "peak_rss_mb": _measured(peak),
                    "rss_by_process": {
                        "value": rss_by_proc,
                        "measurement_label": "measured",
                    },
                }
                results.append(row)
                tps = stats.tokens_per_second if stats.tokens_per_second is not None else 0.0
                prefill_s = prefill if prefill is not None else 0.0
                print(
                    f"{label:<8} {run:>3} {mode:<12} {stats.ttft_s:>8.3f} "
                    f"{prefill_s:>9.1f} {tps:>7.1f} {stats.total_s:>8.3f} {peak:>8.1f}"
                )

        mem_after = system_memory_snapshot()

        ttfts = [r["ttft_s"]["value"] for r in results]
        totals = [r["total_s"]["value"] for r in results]
        peaks = [r["peak_rss_mb"]["value"] for r in results]
        print()
        print(
            f"summary mode={mode} p50 TTFT_s={percentile_nearest_rank(ttfts, 50):.3f} "
            f"p95 total_s={percentile_nearest_rank(totals, 95):.3f} "
            f"peak RSS p50={percentile_nearest_rank(peaks, 50):.1f} MB"
        )

        report = SpikeReport(
            spike_id="S1-llm",
            created_at=datetime.now(UTC).isoformat(),
            host=host_info(),
            results=results,
            notes="; ".join(note_parts),
            system_memory={
                "before": mem_before.model_dump(),
                "after": mem_after.model_dump(),
            },
        )
        path = write_report(report)
        print(f"wrote {path}")
        return 0
    finally:
        client.close()


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="S1 LLM latency probe (Ollama loopback)")
    parser.add_argument("--model", required=True, help="Ollama model tag")
    parser.add_argument("--runs", type=int, default=3, help="Timed runs per prompt")
    parser.add_argument(
        "--prompt-set",
        choices=["short", "medium", "long", "all"],
        default="short",
    )
    parser.add_argument("--num-predict", type=int, default=80, dest="num_predict")
    parser.add_argument(
        "--cold",
        action="store_true",
        help="Cold prefill: unique nonce prefix per timed run (KV cache bust, not model reload)",
    )
    args = parser.parse_args(argv)
    return _run_probe(
        args.model,
        args.runs,
        args.prompt_set,
        args.num_predict,
        cold=args.cold,
    )


if __name__ == "__main__":
    raise SystemExit(main())
