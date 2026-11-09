"""CLI: T-009 full voice loop latency + 30-min memory soak."""

from __future__ import annotations

import argparse
import gc
import random
import sys
import time
from datetime import UTC, datetime
from pathlib import Path
from typing import Any, Literal

from spikes.asr_engines import AsrEngine, make_asr_engine
from spikes.fixtures import texts_for_tts_set
from spikes.loop import (
    DEFAULT_LLM_MODEL_PRIMARY,
    DEFAULT_LLM_MODEL_SECONDARY,
    ConversationState,
    FakeLlmTurnRunner,
    OllamaLlmTurnRunner,
    PrewarmStats,
    SoakMemoryTracker,
    TurnLatency,
    load_s1_tts_summaries,
    measured,
    next_clip_for_turn,
    prewarm_next_turn_if_reset,
    run_voice_turn,
    stable_prefix,
    summarize_latencies,
)
from spikes.memory import find_ollama_runner_pids, load_average, system_memory_snapshot
from spikes.ollama_client import OllamaClient
from spikes.report import SpikeReport, host_info, write_report
from spikes.speech_fixtures import (
    AsrSpeechClip,
    ensure_asr_speech_clips,
    ensure_loop_asr_speech_clips,
)
from spikes.tts_engines import TtsEngine, make_tts_engine

S6_SAMPLE_DIR = Path("spikes/out/s6-samples")
US_VOICES = ("af_sarah", "af_bella", "af_nicole")
UK_VOICES = ("bf_emma", "bf_isabella", "bf_alice")
TURN_INTERVAL_S = 20.0
GATE_FIRST_AUDIO_P50_S = 8.0
TARGET_FIRST_AUDIO_P50_S = 6.0


def leg_host_context() -> dict[str, Any]:
    la = load_average()
    mem = system_memory_snapshot()
    return {
        "load_avg_1m": measured(la[0]),
        "load_avg_5m": measured(la[1]),
        "load_avg_15m": measured(la[2]),
        "mem_available_mb": measured(mem.available_mb),
        "swap_used_mb": measured(mem.swap_used_mb),
    }


def run_latency_suite(
    *,
    asr: AsrEngine,
    tts: TtsEngine,
    models: list[str],
    turns_per_model: int,
    clips: list[AsrSpeechClip],
    llm_fake: bool,
    client: OllamaClient | None,
    use_loop_clips: bool,
    mode: Literal["sequential", "pipelined"] = "pipelined",
    prewarm: bool = False,
) -> dict[str, Any]:
    prefix = stable_prefix()
    all_results: dict[str, Any] = {}
    rng = random.Random(42)
    for model in models:
        leg_ctx = leg_host_context()
        ollama_ps: list[str] = []
        if not llm_fake and client is not None:
            ollama_ps = client.unload_all_except(model)
            leg_ctx["ollama_loaded_models"] = measured(ollama_ps)

        state = ConversationState()
        if llm_fake:
            llm_runner: FakeLlmTurnRunner | OllamaLlmTurnRunner = FakeLlmTurnRunner()
        else:
            if client is None:
                msg = "Ollama client required for live LLM"
                raise RuntimeError(msg)
            llm_runner = OllamaLlmTurnRunner(client=client, model=model)
        llm_runner.prewarm(prefix)
        prewarm_stats = PrewarmStats()
        rows: list[TurnLatency] = []
        last_pair: tuple[str, str] | None = None
        pool = clips if (use_loop_clips and len(clips) >= 6) else clips
        for idx in range(turns_per_model):
            clip, last_pair = next_clip_for_turn(pool, state, last_pair, rng)
            lat = run_voice_turn(
                wav_path=clip.path,
                asr=asr,
                llm=llm_runner,
                tts=tts,
                prefix=prefix,
                state=state,
                clip_id=clip.path.name,
                mode=mode,
            )
            rows.append(lat)
            print(
                f"model={model} mode={mode} prewarm={prewarm} turn={idx + 1} "
                f"clip={clip.target_duration_s:.0f}s reset={lat.prefix_reset} "
                f"total_first_audio={lat.total_first_audio_s:.2f}s "
                f"tts_ttfa={lat.tts_ttfa_s:.2f}s"
            )
            if prewarm and mode == "pipelined" and idx + 1 < turns_per_model:
                nxt, _ = next_clip_for_turn(pool, state, last_pair, rng)
                if state.would_reset_on_next_turn():
                    prewarm_next_turn_if_reset(
                        llm=llm_runner,
                        prefix=prefix,
                        state=state,
                        next_user_text=nxt.reference_text,
                        stats=prewarm_stats,
                    )
        non_reset = [r for r in rows if not r.prefix_reset]
        summary_all = summarize_latencies(rows)
        summary_warm = summarize_latencies(rows, include_only=non_reset)
        prefix_resets = sum(1 for r in rows if r.prefix_reset)
        leg_key = f"{model}|{mode}|prewarm={prewarm}"
        all_results[leg_key] = {
            "model": model,
            "mode": mode,
            "prewarm": prewarm,
            "leg_context": leg_ctx,
            "summary_all_turns": summary_all,
            "summary_non_reset_turns": summary_warm,
            "prefix_reset_count": prefix_resets,
            "prewarm_count": prewarm_stats.count,
            "prewarm_total_s": measured(prewarm_stats.total_s),
            "turns": [r.model_dump() for r in rows],
        }
        t_p50 = summary_warm["total_first_audio_s"]["p50"]
        print(
            f"summary {leg_key} total_first_audio (non-reset) p50={t_p50:.2f}s "
            f"p95={summary_warm['total_first_audio_s']['p95']:.2f}s "
            f"resets={prefix_resets} gate={'PASS' if t_p50 <= GATE_FIRST_AUDIO_P50_S else 'FAIL'}"
        )
    return all_results


def run_soak(
    *,
    asr: AsrEngine,
    tts: TtsEngine,
    model: str,
    minutes: float,
    clips: list[AsrSpeechClip],
    llm_fake: bool,
    client: OllamaClient | None,
    use_loop_clips: bool,
    mode: Literal["sequential", "pipelined"] = "pipelined",
    prewarm: bool = False,
) -> dict[str, Any]:
    leg_ctx = leg_host_context()
    if not llm_fake and client is not None:
        leg_ctx["ollama_loaded_models"] = measured(client.unload_all_except(model))

    prefix = stable_prefix()
    state = ConversationState()
    if llm_fake:
        llm_runner: FakeLlmTurnRunner | OllamaLlmTurnRunner = FakeLlmTurnRunner()
    else:
        if client is None:
            msg = "Ollama client required for live soak"
            raise RuntimeError(msg)
        llm_runner = OllamaLlmTurnRunner(client=client, model=model)
    llm_runner.prewarm(prefix)
    prewarm_stats = PrewarmStats()

    runner_pids = find_ollama_runner_pids()
    tracker = SoakMemoryTracker(interval_s=5.0, runner_pids=runner_pids)
    tracker.start()

    deadline = time.monotonic() + minutes * 60.0
    latencies: list[TurnLatency] = []
    slow_turns: list[dict[str, Any]] = []
    turn_idx = 0
    pool = clips if (use_loop_clips and len(clips) >= 6) else clips
    rng = random.Random(99)
    last_pair: tuple[str, str] | None = None

    while time.monotonic() < deadline:
        turn_start = time.monotonic()
        clip, last_pair = next_clip_for_turn(pool, state, last_pair, rng)
        lat = run_voice_turn(
            wav_path=clip.path,
            asr=asr,
            llm=llm_runner,
            tts=tts,
            prefix=prefix,
            state=state,
            clip_id=clip.path.name,
            mode=mode,
        )
        latencies.append(lat)
        turn_idx += 1
        print(
            f"soak turn={turn_idx} mode={mode} reset={lat.prefix_reset} "
            f"total_first_audio={lat.total_first_audio_s:.2f}s"
        )

        elapsed = time.monotonic() - turn_start
        sleep_s = max(0.0, TURN_INTERVAL_S - elapsed)
        if time.monotonic() + sleep_s >= deadline:
            break
        if sleep_s > 0:
            nxt_clip, _ = next_clip_for_turn(pool, state, last_pair, rng)
            if prewarm and mode == "pipelined" and state.would_reset_on_next_turn():
                prewarm_next_turn_if_reset(
                    llm=llm_runner,
                    prefix=prefix,
                    state=state,
                    next_user_text=nxt_clip.reference_text,
                    stats=prewarm_stats,
                )
            time.sleep(sleep_s)

    tracker.stop()

    non_reset = [lat for lat in latencies if not lat.prefix_reset]
    baseline_source = non_reset[: min(10, len(non_reset))]
    baseline_p50 = (
        percentile_from_rows(baseline_source, "total_first_audio_s", 50)
        if baseline_source
        else None
    )
    for i, lat in enumerate(latencies):
        if baseline_p50 and lat.total_first_audio_s > 2.0 * baseline_p50:
            slow_turns.append(
                {
                    "turn": i + 1,
                    "total_first_audio_s": lat.total_first_audio_s,
                    "prefix_reset": lat.prefix_reset,
                }
            )

    mem = tracker.summary()
    soak_summary = {
        "model": model,
        "mode": mode,
        "prewarm": prewarm,
        "minutes": minutes,
        "leg_context": leg_ctx,
        "turns_completed": turn_idx,
        "prefix_reset_count": sum(1 for lat in latencies if lat.prefix_reset),
        "prewarm_count": prewarm_stats.count,
        "prewarm_total_s": measured(prewarm_stats.total_s),
        "baseline_p50_total_first_audio_s": measured(baseline_p50),
        "baseline_source": "first_10_non_reset_turns",
        "turns_over_2x_p50": slow_turns,
        "memory": mem,
    }
    if latencies:
        soak_summary["latency_summary_all_turns"] = summarize_latencies(latencies)
        if non_reset:
            soak_summary["latency_summary_non_reset_turns"] = summarize_latencies(
                latencies, include_only=non_reset
            )
    return soak_summary


def percentile_from_rows(rows: list[TurnLatency], field: str, p: float) -> float:
    from spikes.timing import percentile_nearest_rank

    return percentile_nearest_rank([getattr(r, field) for r in rows], p)


def write_s6_samples() -> list[dict[str, Any]]:
    S6_SAMPLE_DIR.mkdir(parents=True, exist_ok=True)
    samples: list[dict[str, Any]] = []
    texts = texts_for_tts_set("three")
    piper = make_tts_engine("piper")
    piper.load()
    try:
        for voice in US_VOICES:
            engine = make_tts_engine("kokoro", voice=voice)
            engine.load()
            try:
                for idx, text in enumerate(texts):
                    path = S6_SAMPLE_DIR / f"kokoro_us_{voice}_{idx + 1}.wav"
                    sr = engine.synth(text, out_path=path)
                    samples.append(
                        {
                            "engine": engine.name,
                            "region": "US",
                            "voice": voice,
                            "text_index": idx + 1,
                            "wav_path": str(path),
                            "rtf": measured(sr.rtf),
                            "ttfa_s": measured(sr.time_to_first_audio_s or sr.process_s),
                        }
                    )
            finally:
                engine.close()
        for voice in UK_VOICES:
            engine = make_tts_engine("kokoro", voice=voice)
            engine.load()
            try:
                for idx, text in enumerate(texts):
                    path = S6_SAMPLE_DIR / f"kokoro_uk_{voice}_{idx + 1}.wav"
                    sr = engine.synth(text, out_path=path)
                    samples.append(
                        {
                            "engine": engine.name,
                            "region": "UK",
                            "voice": voice,
                            "text_index": idx + 1,
                            "wav_path": str(path),
                            "rtf": measured(sr.rtf),
                            "ttfa_s": measured(sr.time_to_first_audio_s or sr.process_s),
                        }
                    )
            finally:
                engine.close()
        for idx, text in enumerate(texts):
            path = S6_SAMPLE_DIR / f"piper_{idx + 1}.wav"
            sr = piper.synth(text, out_path=path)
            samples.append(
                {
                    "engine": piper.name,
                    "region": "US",
                    "voice": "en_US-lessac-medium",
                    "text_index": idx + 1,
                    "wav_path": str(path),
                    "rtf": measured(sr.rtf),
                    "ttfa_s": measured(sr.process_s),
                }
            )
    finally:
        piper.close()
    return samples


def emit_s6_report(samples: list[dict[str, Any]]) -> Path:
    table = load_s1_tts_summaries(Path("spikes/reports"))
    mem = system_memory_snapshot()
    report = SpikeReport(
        spike_id="S6-tts",
        created_at=datetime.now(UTC).isoformat(),
        host=host_info(),
        results=[{"s1_summaries": table, "samples": samples}],
        notes="Kokoro US/UK vs Piper; samples under spikes/out/s6-samples/",
        system_memory={"at_run": mem.model_dump()},
    )
    return write_report(report)


def _run(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="T-009 voice loop latency + soak")
    parser.add_argument("--asr", choices=["fake", "faster-whisper"], default="faster-whisper")
    parser.add_argument("--tts", choices=["fake", "kokoro"], default="kokoro")
    parser.add_argument("--tts-voice", default="af_sarah")
    parser.add_argument("--llm", choices=["ollama", "fake"], default="ollama")
    parser.add_argument("--turns", type=int, default=12, help="Latency turns per LLM model")
    parser.add_argument(
        "--mode",
        choices=["sequential", "pipelined"],
        default="pipelined",
        help="Turn pipeline: sequential waits for full LLM reply before TTS",
    )
    parser.add_argument(
        "--prewarm",
        action="store_true",
        help="Prefill KV during idle when the next turn will reset history (pipelined)",
    )
    parser.add_argument(
        "--verdict",
        action="store_true",
        help="T-009c: run all latency legs (seq + pipelined ±prewarm) per model",
    )
    parser.add_argument(
        "--models",
        nargs="+",
        default=[DEFAULT_LLM_MODEL_PRIMARY, DEFAULT_LLM_MODEL_SECONDARY],
    )
    parser.add_argument("--minutes", type=float, default=15.0, help="Soak duration")
    parser.add_argument("--latency-only", action="store_true")
    parser.add_argument("--soak-only", action="store_true")
    parser.add_argument("--skip-s6", action="store_true")
    parser.add_argument("--skip-soak", action="store_true")
    args = parser.parse_args(argv)

    do_latency = not args.soak_only
    do_soak = not args.latency_only and not args.skip_soak
    do_s6 = not args.skip_s6 and do_latency
    llm_fake = args.llm == "fake"
    asr_id: Literal["fake", "faster-whisper"] = args.asr  # type: ignore[assignment]

    asr = make_asr_engine("fake" if asr_id == "fake" else "faster-whisper")
    tts = make_tts_engine("fake" if args.tts == "fake" else "kokoro", voice=args.tts_voice)

    client: OllamaClient | None = None
    if not llm_fake:
        try:
            client = OllamaClient()
            client.version()
        except Exception as exc:
            print(f"error: Ollama not reachable: {exc}", file=sys.stderr)
            return 1
        missing = [m for m in args.models if m not in client.list_models()]
        if missing and do_latency:
            print(f"error: models not installed: {missing}", file=sys.stderr)
            return 1

    mem_start = system_memory_snapshot()
    leg = leg_host_context()
    print(
        f"leg_start load_1m={leg['load_avg_1m']['value']:.2f} "
        f"MemAvailable={mem_start.available_mb:.0f} MB swap_used={mem_start.swap_used_mb:.0f} MB"
    )

    use_loop_clips = asr_id != "fake" and args.tts != "fake"
    clips: list[AsrSpeechClip] = []
    if use_loop_clips:
        clips = ensure_loop_asr_speech_clips(voice=args.tts_voice)
    elif asr_id != "fake" and args.tts != "fake":
        clips = ensure_asr_speech_clips(voice=args.tts_voice)
    else:
        from spikes.fixtures import ensure_asr_clips
        from spikes.speech_fixtures import AsrSpeechClip as Clip

        for p in ensure_asr_clips():
            clips.append(
                Clip(path=p, reference_text="synthetic", target_duration_s=3.0, fixture_kind="sine")
            )

    asr.load()
    tts.load()

    paths: list[Path] = []
    try:
        if do_latency:
            latency_results: dict[str, Any] = {}
            if args.verdict:
                for model in (args.models if not llm_fake else ["fake-llm"]):
                    for mode in ("sequential", "pipelined"):
                        prewarm_opts = (False, True) if mode == "pipelined" else (False,)
                        for prewarm_on in prewarm_opts:
                            leg = run_latency_suite(
                                asr=asr,
                                tts=tts,
                                models=[model],
                                turns_per_model=args.turns,
                                clips=clips,
                                llm_fake=llm_fake,
                                client=client,
                                use_loop_clips=use_loop_clips,
                                mode=mode,  # type: ignore[arg-type]
                                prewarm=prewarm_on,
                            )
                            latency_results.update(leg)
            else:
                latency_results = run_latency_suite(
                    asr=asr,
                    tts=tts,
                    models=args.models if not llm_fake else ["fake-llm"],
                    turns_per_model=args.turns,
                    clips=clips,
                    llm_fake=llm_fake,
                    client=client,
                    use_loop_clips=use_loop_clips,
                    mode=args.mode,  # type: ignore[arg-type]
                    prewarm=args.prewarm,
                )
            report = SpikeReport(
                spike_id="S6-loop-latency",
                created_at=datetime.now(UTC).isoformat(),
                host=host_info(),
                results=[latency_results],
                notes=(
                    f"turns_per_model={args.turns}; mode={args.mode}; "
                    f"prewarm={args.prewarm}; verdict={args.verdict}; "
                    f"target_p50<={TARGET_FIRST_AUDIO_P50_S}s; T-009c"
                ),
                system_memory={"start": mem_start.model_dump(), "leg": leg},
            )
            paths.append(write_report(report))

        if do_s6 and not llm_fake and args.tts != "fake":
            samples = write_s6_samples()
            paths.append(emit_s6_report(samples))

        if do_soak:
            soak_mode = (
                "pipelined"
                if args.verdict or args.mode == "pipelined"
                else args.mode
            )
            soak_prewarm = args.prewarm or args.verdict
            soak = run_soak(
                asr=asr,
                tts=tts,
                model=DEFAULT_LLM_MODEL_PRIMARY,
                minutes=args.minutes,
                clips=clips,
                llm_fake=llm_fake,
                client=client,
                use_loop_clips=use_loop_clips,
                mode=soak_mode,  # type: ignore[arg-type]
                prewarm=soak_prewarm,
            )
            report = SpikeReport(
                spike_id="S7-loop-soak",
                created_at=datetime.now(UTC).isoformat(),
                host=host_info(),
                results=[soak],
                notes=(
                    f"soak_minutes={args.minutes}; mode={soak_mode}; "
                    f"prewarm={soak_prewarm}; interval_s={TURN_INTERVAL_S}; T-009c"
                ),
                system_memory={"start": mem_start.model_dump()},
            )
            paths.append(write_report(report))
            print(
                f"soak complete turns={soak['turns_completed']} "
                f"peak_total_rss={soak['memory']['peak_total_rss_mb']['value']:.0f} MB"
            )

        for path in paths:
            print(f"wrote {path}")
        return 0
    finally:
        asr.close()
        tts.close()
        if client is not None:
            client.close()
        gc.collect()


def main(argv: list[str] | None = None) -> int:
    return _run(argv)


if __name__ == "__main__":
    raise SystemExit(main())
