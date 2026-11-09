"""CLI: S1 ASR latency probe (Kokoro speech fixtures, one engine resident at a time)."""

from __future__ import annotations

import argparse
import gc
import sys
from datetime import UTC, datetime
from typing import Any

from spikes.asr_engines import AsrEngine, AsrEngineId, TranscribeResult, make_asr_engine
from spikes.memory import RssSampler, system_memory_snapshot
from spikes.report import SpikeReport, host_info, write_report
from spikes.speech_fixtures import AsrSpeechClip, ensure_asr_speech_clips
from spikes.timing import percentile_nearest_rank
from spikes.wer import word_error_rate

MEMORY_PRESSURE_AVAILABLE_MB = 3000.0
FIXTURE_NOTE = (
    "fixture=kokoro_tts_speech_indicative; WER optimistic (clean TTS); RTF indicative only"
)


def _measured(value: float | int | str | None) -> dict[str, Any]:
    return {"value": value, "measurement_label": "measured"}


def run_asr_probe(
    engine: AsrEngine,
    *,
    runs: int = 5,
    clips: list[AsrSpeechClip] | None = None,
) -> tuple[list[dict[str, Any]], float, list[str]]:
    note_parts: list[str] = [FIXTURE_NOTE]
    mem_before = system_memory_snapshot()
    if mem_before.available_mb < MEMORY_PRESSURE_AVAILABLE_MB:
        note_parts.append(
            f"memory_pressure: available_ram_mb={mem_before.available_mb:.0f}"
        )

    speech_clips = clips or ensure_asr_speech_clips()
    load_s = engine.load()
    note_parts.append(f"engine={engine.name}")
    note_parts.append(f"load_s={load_s:.3f}")

    engine.transcribe(speech_clips[0].path)

    results: list[dict[str, Any]] = []
    header = (
        f"{'clip':<6} {'dur_s':>5} {'run':>3} {'RTF':>6} "
        f"{'WER':>6} {'proc_s':>7} {'peak_MB':>8}"
    )
    print(header)
    print("-" * len(header))

    for cidx, clip in enumerate(speech_clips):
        label = f"c{cidx}"
        for run in range(1, runs + 1):
            with RssSampler(interval_s=0.25, include_self=True, per_process=False) as sampler:
                tr: TranscribeResult = engine.transcribe(clip.path)
                peak = sampler.peak_mb
            wer = word_error_rate(clip.reference_text, tr.text)
            row = {
                "clip_index": cidx,
                "clip_label": label,
                "clip_path": str(clip.path),
                "target_duration_s": clip.target_duration_s,
                "audio_duration_s": tr.audio_duration_s,
                "reference_text": clip.reference_text,
                "transcript": tr.text,
                "fixture_kind": clip.fixture_kind,
                "fixture_measurement_label": clip.measurement_label,
                "run": run,
                "engine": engine.name,
                "load_s": _measured(load_s if run == 1 and cidx == 0 else 0.0),
                "process_s": _measured(tr.process_s),
                "rtf": _measured(tr.rtf),
                "wer": _measured(round(wer, 4)),
                "peak_rss_mb": _measured(peak),
            }
            results.append(row)
            print(
                f"{label:<6} {tr.audio_duration_s:>5.1f} {run:>3} {tr.rtf:>6.3f} "
                f"{wer:>6.3f} {tr.process_s:>7.3f} {peak:>8.1f}"
            )

    rtfs = [r["rtf"]["value"] for r in results]
    peaks = [r["peak_rss_mb"]["value"] for r in results]
    wers = [r["wer"]["value"] for r in results]
    print()
    print(
        f"summary engine={engine.name} load_s={load_s:.3f} "
        f"RTF p50={percentile_nearest_rank(rtfs, 50):.3f} "
        f"RTF p95={percentile_nearest_rank(rtfs, 95):.3f} "
        f"WER p50={percentile_nearest_rank(wers, 50):.3f} "
        f"peak RSS p50={percentile_nearest_rank(peaks, 50):.1f} MB"
    )
    return results, load_s, note_parts + [f"runs={runs}", f"clips={len(speech_clips)}"]


def _run_probe(engine_id: AsrEngineId, runs: int, *, use_sine: bool) -> int:
    if use_sine:
        print(
            "error: sine fixtures are invalid for ASR measurements; use speech clips",
            file=sys.stderr,
        )
        return 1
    engine: AsrEngine | None = None
    try:
        try:
            engine = make_asr_engine(engine_id)
        except Exception as exc:
            print(f"error: cannot create engine {engine_id!r}: {exc}", file=sys.stderr)
            return 1

        mem_before = system_memory_snapshot()
        results, load_s, note_parts = run_asr_probe(engine, runs=runs)
        mem_after = system_memory_snapshot()

        report = SpikeReport(
            spike_id="S1-asr",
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
    parser = argparse.ArgumentParser(description="S1 ASR latency probe")
    parser.add_argument(
        "--engine",
        choices=["fake", "faster-whisper", "moonshine", "parakeet"],
        default="faster-whisper",
    )
    parser.add_argument("--runs", type=int, default=5)
    args = parser.parse_args(argv)
    return _run_probe(args.engine, args.runs, use_sine=False)


if __name__ == "__main__":
    raise SystemExit(main())
