"""CLI: S1 TTS latency probe (synthetic text, one engine resident at a time)."""

from __future__ import annotations

import argparse
import gc
import sys
from datetime import UTC, datetime
from typing import Any

from spikes.fixtures import TtsTextSetName, texts_for_tts_set
from spikes.memory import RssSampler, system_memory_snapshot
from spikes.report import SpikeReport, host_info, write_report
from spikes.timing import percentile_nearest_rank
from spikes.tts_engines import SynthResult, TtsEngine, TtsEngineId, make_tts_engine

MEMORY_PRESSURE_AVAILABLE_MB = 3000.0


def _measured(value: float | int | None) -> dict[str, Any]:
    return {"value": value, "measurement_label": "measured"}


def run_tts_probe(
    engine: TtsEngine,
    *,
    runs: int = 5,
    text_sets: list[TtsTextSetName] | None = None,
) -> tuple[list[dict[str, Any]], float, list[str]]:
    note_parts: list[str] = []
    mem_before = system_memory_snapshot()
    if mem_before.available_mb < MEMORY_PRESSURE_AVAILABLE_MB:
        note_parts.append(
            f"memory_pressure: available_ram_mb={mem_before.available_mb:.0f}"
        )

    sets = text_sets or ["one", "two", "three"]
    load_s = engine.load()
    note_parts.append(f"engine={engine.name}")
    note_parts.append(f"load_s={load_s:.3f}")

    texts = [texts_for_tts_set(name)[0] for name in sets]
    engine.synth(texts[0])

    results: list[dict[str, Any]] = []
    header = (
        f"{'set':<6} {'run':>3} {'TTFA_s':>8} {'RTF':>6} "
        f"{'proc_s':>7} {'peak_MB':>8}"
    )
    print(header)
    print("-" * len(header))

    for sidx, text in enumerate(texts):
        label = sets[sidx]
        for run in range(1, runs + 1):
            with RssSampler(interval_s=0.25, include_self=True, per_process=False) as sampler:
                sr: SynthResult = engine.synth(text)
                peak = sampler.peak_mb
            row = {
                "text_set": label,
                "text_set_index": sidx,
                "run": run,
                "engine": engine.name,
                "text_chars": len(text),
                "load_s": _measured(load_s if run == 1 and sidx == 0 else 0.0),
                "process_s": _measured(sr.process_s),
                "time_to_first_audio_s": _measured(sr.time_to_first_audio_s),
                "audio_duration_s": sr.audio_duration_s,
                "rtf": _measured(sr.rtf),
                "peak_rss_mb": _measured(peak),
                "wav_path": str(sr.wav_path),
            }
            results.append(row)
            ttfa = sr.time_to_first_audio_s
            ttfa_s = ttfa if ttfa is not None else sr.process_s
            print(
                f"{label:<6} {run:>3} {ttfa_s:>8.3f} {sr.rtf:>6.3f} "
                f"{sr.process_s:>7.3f} {peak:>8.1f}"
            )

    rtfs = [r["rtf"]["value"] for r in results]
    ttfas = [
        r["time_to_first_audio_s"]["value"] or r["process_s"]["value"] for r in results
    ]
    peaks = [r["peak_rss_mb"]["value"] for r in results]
    print()
    print(
        f"summary engine={engine.name} load_s={load_s:.3f} "
        f"TTFA p50={percentile_nearest_rank(ttfas, 50):.3f} "
        f"TTFA p95={percentile_nearest_rank(ttfas, 95):.3f} "
        f"RTF p50={percentile_nearest_rank(rtfs, 50):.3f} "
        f"peak RSS p50={percentile_nearest_rank(peaks, 50):.1f} MB"
    )
    return results, load_s, note_parts + [f"runs={runs}", f"text_sets={sets!r}"]


def _run_probe(engine_id: TtsEngineId, runs: int, voice: str) -> int:
    engine: TtsEngine | None = None
    try:
        try:
            engine = make_tts_engine(engine_id, voice=voice)
        except Exception as exc:
            print(f"error: cannot create engine {engine_id!r}: {exc}", file=sys.stderr)
            return 1

        mem_before = system_memory_snapshot()
        results, load_s, note_parts = run_tts_probe(engine, runs=runs)
        mem_after = system_memory_snapshot()

        report = SpikeReport(
            spike_id="S1-tts",
            created_at=datetime.now(UTC).isoformat(),
            host=host_info(),
            results=results,
            notes="; ".join(note_parts) + f"; reported_load_s={load_s:.3f}",
            system_memory={
                "before": mem_before.model_dump(),
                "after": mem_after.model_dump(),
            },
        )
        path = write_report(report)
        print(f"wrote {path}")
        return 0
    finally:
        if engine is not None:
            engine.close()
        gc.collect()


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="S1 TTS latency probe")
    parser.add_argument(
        "--engine",
        choices=["fake", "kokoro", "piper"],
        default="kokoro",
    )
    parser.add_argument("--runs", type=int, default=5)
    parser.add_argument("--voice", default="af_sarah", help="Kokoro voice id (US)")
    args = parser.parse_args(argv)
    return _run_probe(args.engine, args.runs, args.voice)


if __name__ == "__main__":
    raise SystemExit(main())
