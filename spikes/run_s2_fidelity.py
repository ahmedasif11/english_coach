"""S2 read-aloud ASR fidelity spike (--source synthetic|owner)."""

from __future__ import annotations

import argparse
import gc
import json
from collections import defaultdict
from datetime import UTC, datetime
from pathlib import Path
from typing import Any, Literal

from spikes.asr_engines import AsrEngineId, make_asr_engine
from spikes.item_synth import ensure_s2_synth
from spikes.memory import system_memory_snapshot
from spikes.read_items import S2ReadAloudItem, load_s2_items
from spikes.recording_io import count_existing_s2, s2_wav_path, set_dir
from spikes.report import SpikeReport, host_info, write_report
from spikes.s2_metrics import (
    aggregate_rates,
    candidate_overlaps_planted,
    divergence_candidates,
    filter_divergence_candidates,
    planted_a_word_span,
    preserved_by_asr_a,
    s2_word_error_rate,
    surfaced_error,
)
from spikes.wav2vec_models import Wav2Vec2AsrB

MIN_OWNER_CLIPS = 36
ASR_A_ENGINES: tuple[AsrEngineId, ...] = ("faster-whisper", "moonshine", "parakeet")
SYNTHETIC_NOTE = "pipeline_dress_rehearsal_not_acceptance_verdict"


def _wait_ram(min_mb: float = 2500.0) -> None:
    import time

    while system_memory_snapshot().available_mb < min_mb:
        print(f"waiting for RAM (need {min_mb:.0f} MB available)...")
        time.sleep(5)


def _owner_clips(items: list[S2ReadAloudItem]) -> list[tuple[S2ReadAloudItem, Path]]:
    base = set_dir("s2")
    out: list[tuple[S2ReadAloudItem, Path]] = []
    for item in items:
        path = s2_wav_path(item.id, base=base)
        if path.is_file():
            out.append((item, path))
    return out


def _missing_owner_ids(items: list[S2ReadAloudItem]) -> list[str]:
    base = set_dir("s2")
    return [i.id for i in items if not s2_wav_path(i.id, base=base).is_file()]


def _count_false_candidates(
    item: S2ReadAloudItem,
    transcript_a: str,
    transcript_b: str,
    *,
    filtered: bool,
) -> tuple[int, int]:
    raw = divergence_candidates(transcript_a, transcript_b)
    cands = (
        [fc.candidate for fc in filter_divergence_candidates(raw) if fc.kept]
        if filtered
        else raw
    )
    if item.label == "control":
        return len(cands), 0
    if item.error is None:
        return 0, 0
    a_span = planted_a_word_span(
        item.text,
        transcript_a,
        error_start=item.error.start,
        error_end=item.error.end,
    )
    overlap = 0
    false = 0
    for cand in cands:
        if candidate_overlaps_planted(cand, a_span=a_span):
            overlap += 1
        else:
            false += 1
    return overlap, false


def analyse_clip(
    item: S2ReadAloudItem,
    wav: Path,
    *,
    asr_a_name: str,
    transcript_a: str,
    transcript_b: str,
    rtf_a: float,
    rtf_b: float,
    candidate_audit: list[dict[str, Any]] | None = None,
) -> dict[str, Any]:
    wer_a = s2_word_error_rate(item.text, transcript_a)
    wer_b = s2_word_error_rate(item.text, transcript_b)
    row: dict[str, Any] = {
        "id": item.id,
        "label": item.label,
        "wer_a": wer_a,
        "wer_b": wer_b,
        "rtf_a": rtf_a,
        "rtf_b": rtf_b,
        "preserved_by_a": False,
        "surfaced": False,
        "divergence_candidates": 0,
        "false_candidate": False,
    }
    if item.label == "planted" and item.error is not None:
        err = item.error
        row["preserved_by_a"] = preserved_by_asr_a(
            item.text,
            transcript_a,
            error_original=err.original,
            error_start=err.start,
            error_end=err.end,
        )
        row["surfaced"] = surfaced_error(
            item.text,
            transcript_a,
            transcript_b,
            error_original=err.original,
            error_start=err.start,
            error_end=err.end,
        )
        row["category"] = err.category
        row["surfaced_filtered"] = row["surfaced"]
    raw = divergence_candidates(transcript_a, transcript_b)
    filtered = filter_divergence_candidates(raw)
    kept = [fc for fc in filtered if fc.kept]
    row["divergence_candidates_raw"] = len(raw)
    row["divergence_candidates_filtered"] = len(kept)
    _, false_raw = _count_false_candidates(item, transcript_a, transcript_b, filtered=False)
    _, false_filt = _count_false_candidates(item, transcript_a, transcript_b, filtered=True)
    row["false_candidates_raw"] = false_raw
    row["false_candidates_filtered"] = false_filt
    if item.label == "control":
        row["control_candidates_raw"] = len(raw)
        row["control_candidates_filtered"] = len(kept)
    if candidate_audit is not None:
        for fc in filtered:
            candidate_audit.append(
                {
                    "clip_id": item.id,
                    "a_span": fc.a_span,
                    "b_span": fc.b_span,
                    "kept": fc.kept,
                    "reason": fc.reason,
                }
            )
    return row


def _aggregate_engine(rows: list[dict[str, Any]], *, filtered: bool) -> dict[str, Any]:
    planted = [r for r in rows if r["label"] == "planted"]
    controls = [r for r in rows if r["label"] == "control"]
    surf_key = "surfaced_filtered" if filtered else "surfaced"
    surfaced = sum(1 for r in planted if r.get(surf_key, r.get("surfaced")))
    preserved = sum(1 for r in planted if r.get("preserved_by_a"))
    if filtered:
        false_c = sum(r.get("false_candidates_filtered", 0) for r in planted)
        all_cands = sum(r.get("divergence_candidates_filtered", 0) for r in rows)
        ctrl_cands = sum(r.get("control_candidates_filtered", 0) for r in controls)
    else:
        false_c = sum(r.get("false_candidates_raw", 0) for r in planted)
        all_cands = sum(r.get("divergence_candidates_raw", 0) for r in rows)
        ctrl_cands = sum(r.get("control_candidates_raw", 0) for r in controls)
    rates = aggregate_rates(
        planted_surfaced=surfaced,
        planted_total=len(planted),
        preserved=preserved,
        candidates_total=all_cands,
        false_candidates=false_c,
        control_candidates=ctrl_cands,
    )
    by_cat: dict[str, dict[str, float]] = defaultdict(lambda: {"total": 0, "surfaced": 0})
    for r in planted:
        cat = r.get("category", "unknown")
        by_cat[cat]["total"] += 1
        if r.get("surfaced"):
            by_cat[cat]["surfaced"] += 1
    per_cat = {
        k: {"surfacing_rate": v["surfaced"] / v["total"] if v["total"] else None, **v}
        for k, v in by_cat.items()
    }
    mean_wer_a = sum(r["wer_a"] for r in rows) / len(rows) if rows else 0.0
    mean_wer_b = sum(r["wer_b"] for r in rows) / len(rows) if rows else 0.0
    return {
        **rates,
        "mean_wer_a": mean_wer_a,
        "mean_wer_b": mean_wer_b,
        "per_category": per_cat,
        "acceptance_surfacing_ge_0_70": (rates.get("a_b_surfacing_rate") or 0) >= 0.70,
        "acceptance_false_candidate_le_0_15": (rates.get("false_candidate_rate") or 1) <= 0.15,
    }


def _aggregate_both(rows: list[dict[str, Any]]) -> dict[str, Any]:
    raw = _aggregate_engine(rows, filtered=False)
    filt = _aggregate_engine(rows, filtered=True)
    return {
        "raw": raw,
        "filtered": filt,
        "mean_wer_a": raw["mean_wer_a"],
        "mean_wer_b": raw["mean_wer_b"],
        "per_category": raw["per_category"],
        "acceptance_surfacing_ge_0_70_filtered": (
            (filt.get("a_b_surfacing_rate") or 0) >= 0.70
        ),
        "acceptance_false_candidate_le_0_15_filtered": (
            (filt.get("false_candidate_rate") or 1) <= 0.15
        ),
    }


def rebuild_from_transcript_report(
    report_path: Path,
    *,
    include_detail: bool = True,
) -> SpikeReport:
    data = json.loads(report_path.read_text(encoding="utf-8"))
    items_by_id = {i.id: i for i in load_s2_items()}
    engine_results: list[dict[str, Any]] = []
    for block in data["results"]:
        audit: list[dict[str, Any]] = []
        rows: list[dict[str, Any]] = []
        for clip in block.get("clips", []):
            item = items_by_id[clip["id"]]
            row = analyse_clip(
                item,
                Path("cached"),
                asr_a_name=str(block.get("engine", "")),
                transcript_a=str(clip["transcript_a"]),
                transcript_b=str(clip["transcript_b"]),
                rtf_a=float(clip.get("rtf_a", 0)),
                rtf_b=float(clip.get("rtf_b", 0)),
                candidate_audit=audit if include_detail else None,
            )
            if include_detail:
                row["transcript_a"] = clip["transcript_a"]
                row["transcript_b"] = clip["transcript_b"]
                row["read_text"] = item.text
            rows.append(row)
        agg = _aggregate_both(rows)
        engine_results.append(
            {
                "engine": block.get("engine"),
                "aggregate": agg,
                "candidate_filter_audit": audit if include_detail else [],
                "clips": rows if include_detail else [],
            }
        )
    return SpikeReport(
        spike_id=data.get("spike_id", "S2-fidelity-synthetic"),
        created_at=datetime.now(UTC).isoformat(),
        host=host_info(),
        results=engine_results,
        notes=str(data.get("notes", "")) + "; recomputed_with_divergence_filter",
        system_memory=system_memory_snapshot().model_dump(),
    )


def run_s2(
    source: Literal["synthetic", "owner"],
    *,
    include_detail: bool = True,
) -> SpikeReport:
    items = load_s2_items()
    clip_map: dict[str, Path] = {}
    if source == "synthetic":
        for sc in ensure_s2_synth():
            clip_map[sc.item_id] = sc.path
    else:
        existing = count_existing_s2([i.id for i in items])
        if existing < MIN_OWNER_CLIPS:
            missing = _missing_owner_ids(items)
            msg = (
                f"owner recordings: {existing}/40 (need {MIN_OWNER_CLIPS}); "
                f"missing: {', '.join(missing)}"
            )
            raise SystemExit(msg)
        for item, path in _owner_clips(items):
            clip_map[item.id] = path

    _wait_ram()
    w2v = Wav2Vec2AsrB()
    w2v.load()
    b_by_id: dict[str, tuple[str, float]] = {}
    for item in items:
        wav = clip_map.get(item.id)
        if wav is None:
            continue
        tr = w2v.transcribe(wav)
        b_by_id[item.id] = (tr.text, tr.rtf)
    w2v.close()
    gc.collect()

    engine_results: list[dict[str, Any]] = []
    for engine_id in ASR_A_ENGINES:
        _wait_ram()
        engine = make_asr_engine(engine_id)
        engine.load()
        rows: list[dict[str, Any]] = []
        audit: list[dict[str, Any]] = []
        for item in items:
            wav = clip_map.get(item.id)
            if wav is None:
                continue
            tr_a = engine.transcribe(wav)
            tb, rtf_b = b_by_id[item.id]
            row = analyse_clip(
                item,
                wav,
                asr_a_name=engine.name,
                transcript_a=tr_a.text,
                transcript_b=tb,
                rtf_a=tr_a.rtf,
                rtf_b=rtf_b,
                candidate_audit=audit if include_detail else None,
            )
            if include_detail:
                row["transcript_a"] = tr_a.text
                row["transcript_b"] = tb
                row["read_text"] = item.text
            rows.append(row)
        engine.close()
        gc.collect()
        agg = _aggregate_both(rows)
        engine_results.append(
            {
                "engine": engine.name,
                "aggregate": agg,
                "candidate_filter_audit": audit if include_detail else [],
                "clips": rows if include_detail else [],
            }
        )

    notes = (
        "measurement_label=pipeline_test_for_synthetic"
        if source == "synthetic"
        else "owner_aggregate_only_no_transcripts"
    )
    if source == "synthetic":
        notes += f"; {SYNTHETIC_NOTE}"
    return SpikeReport(
        spike_id=f"S2-fidelity-{source}",
        created_at=datetime.now(UTC).isoformat(),
        host=host_info(),
        results=engine_results,
        notes=notes,
        system_memory=system_memory_snapshot().model_dump(),
    )


def _latest_synthetic_report() -> Path | None:
    reports = sorted(Path("spikes/reports").glob("S2-fidelity-synthetic-*.json"))
    return reports[-1] if reports else None


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="S2 ASR fidelity analyser")
    parser.add_argument("--source", choices=["synthetic", "owner"], required=True)
    parser.add_argument(
        "--reuse-transcripts",
        action="store_true",
        help="Re-score from latest synthetic report transcripts (no ASR re-run)",
    )
    args = parser.parse_args(argv)
    include_detail = args.source == "synthetic"
    if args.reuse_transcripts:
        src = _latest_synthetic_report()
        if src is None:
            raise SystemExit("no S2-fidelity-synthetic report to reuse")
        report = rebuild_from_transcript_report(src, include_detail=include_detail)
    else:
        report = run_s2(args.source, include_detail=include_detail)
    path = write_report(report)
    print(f"report -> {path}")
    for block in report.results:
        eng = block["engine"]
        agg = block["aggregate"]
        raw = agg.get("raw", agg)
        filt = agg.get("filtered", agg)
        print(
            f"{eng} RAW: preserve={raw.get('a_preservation_rate')} "
            f"surface={raw.get('a_b_surfacing_rate')} "
            f"false_cand={raw.get('false_candidate_rate')} "
            f"ctrl_cand={raw.get('control_candidate_count')}"
        )
        print(
            f"{eng} FILT: preserve={filt.get('a_preservation_rate')} "
            f"surface={filt.get('a_b_surfacing_rate')} "
            f"false_cand={filt.get('false_candidate_rate')} "
            f"ctrl_cand={filt.get('control_candidate_count')}"
        )
    return 0


def filtered_audit_lines(report: SpikeReport, *, limit: int = 15) -> list[str]:
    lines: list[str] = []
    for block in report.results:
        eng = block.get("engine", "?")
        for row in block.get("candidate_filter_audit", []):
            tag = "KEEP" if row["kept"] else "DROP"
            lines.append(
                f"{row['clip_id']} [{eng}] {tag} "
                f"A={row['a_span']!r} B={row['b_span']!r} {row['reason']}"
            )
            if len(lines) >= limit:
                return lines
    return lines


if __name__ == "__main__":
    raise SystemExit(main())
