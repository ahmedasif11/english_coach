"""S5 minimal-pair pronunciation spike (--source synthetic|owner)."""

from __future__ import annotations

import argparse
import gc
from collections import defaultdict
from datetime import UTC, datetime
from pathlib import Path
from typing import Any, Literal

from spikes.item_synth import S5_UNRELIABLE_PLANTED, ensure_s5_synth
from spikes.memory import system_memory_snapshot
from spikes.read_items import S5MinimalPairItem, load_s5_items
from spikes.recording_io import count_existing_s5, s5_wav_path, set_dir
from spikes.report import SpikeReport, host_info, write_report
from spikes.s5_metrics import aggregate_s5, score_minimal_pair, strip_carrier_phones
from spikes.wav2vec_models import Wav2Vec2PhoneAsr

MIN_OWNER_TAKES = 54
SYNTHETIC_NOTE = "pipeline_dress_rehearsal_not_acceptance_verdict"


def _wait_ram(min_mb: float = 2500.0) -> None:
    import time

    while system_memory_snapshot().available_mb < min_mb:
        print(f"waiting for RAM (need {min_mb:.0f} MB available)...")
        time.sleep(5)


def _clip_paths(
    source: Literal["synthetic", "owner"],
    items: list[S5MinimalPairItem],
) -> dict[tuple[str, str], Path]:
    out: dict[tuple[str, str], Path] = {}
    if source == "synthetic":
        for sc in ensure_s5_synth():
            out[(sc.item_id, sc.take or "careful")] = sc.path
    else:
        base = set_dir("s5")
        for item in items:
            for take in ("careful", "planted"):
                p = s5_wav_path(item.id, take, base=base)  # type: ignore[arg-type]
                if p.is_file():
                    out[(item.id, take)] = p
    return out


def run_s5(source: Literal["synthetic", "owner"]) -> SpikeReport:
    items = load_s5_items()
    if source == "owner":
        n = count_existing_s5([i.id for i in items])
        if n < MIN_OWNER_TAKES:
            raise SystemExit(f"owner S5 takes: {n}/60 (need {MIN_OWNER_TAKES})")
    paths = _clip_paths(source, items)
    _wait_ram()
    phone_asr = Wav2Vec2PhoneAsr()
    phone_asr.load()

    rows: list[dict[str, Any]] = []
    confusion: dict[str, dict[str, int]] = defaultdict(lambda: defaultdict(int))
    for item in items:
        for take in ("careful", "planted"):
            key = (item.id, take)
            wav = paths.get(key)
            if wav is None:
                continue
            pr = phone_asr.transcribe_phones(wav)
            from spikes.s5_metrics import expected_word_phones

            word_phones = strip_carrier_phones(
                list(pr.phones), word_phones=expected_word_phones(item.word_ipa)
            )
            result = score_minimal_pair(
                take=take,  # type: ignore[arg-type]
                word_ipa=item.word_ipa,
                expected_phone=item.expected_phone,
                substitute=item.substitute,
                heard_word_phones=word_phones,
            )
            if result.heard_at_target:
                confusion[item.expected_phone][result.heard_at_target] += 1
            row: dict[str, Any] = {
                "id": item.id,
                "take": take,
                "contrast": item.contrast,
                "flagged": result.flagged,
                "expected_phone": item.expected_phone,
                "heard_at_target": result.heard_at_target,
                "substitute": item.substitute,
            }
            if source == "synthetic":
                row["phones_raw"] = pr.phones
                row["phones_word"] = word_phones
            rows.append(row)
    phone_asr.close()
    gc.collect()

    planted = [r for r in rows if r["take"] == "planted"]
    careful = [r for r in rows if r["take"] == "careful"]
    planted_flagged = sum(1 for r in planted if r["flagged"])
    careful_flagged = sum(1 for r in careful if r["flagged"])
    all_flags = sum(1 for r in rows if r["flagged"])
    agg = aggregate_s5(
        planted_flagged=planted_flagged,
        planted_total=len(planted),
        careful_flagged=careful_flagged,
        careful_total=len(careful),
        all_flags=all_flags,
    )
    by_contrast: dict[str, dict[str, int]] = defaultdict(lambda: {"planted": 0, "flagged": 0})
    for r in planted:
        by_contrast[r["contrast"]]["planted"] += 1
        if r["flagged"]:
            by_contrast[r["contrast"]]["flagged"] += 1
    per_contrast = {
        k: {
            "recall": v["flagged"] / v["planted"] if v["planted"] else None,
            **v,
        }
        for k, v in by_contrast.items()
    }
    notes = SYNTHETIC_NOTE if source == "synthetic" else "owner_aggregate_only"
    unreliable = sorted(S5_UNRELIABLE_PLANTED)
    return SpikeReport(
        spike_id=f"S5-pron-{source}",
        created_at=datetime.now(UTC).isoformat(),
        host=host_info(),
        results=[
            {
                "aggregate": {
                    **agg,
                    "per_contrast": per_contrast,
                    "confusion": {k: dict(v) for k, v in confusion.items()},
                    "acceptance_precision_ge_0_70": (agg.get("precision") or 0) >= 0.70,
                    "synthetic_unreliable_planted_readings": unreliable,
                },
                "clips": rows,
            }
        ],
        notes=notes,
        system_memory=system_memory_snapshot().model_dump(),
    )


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="S5 pronunciation analyser")
    parser.add_argument("--source", choices=["synthetic", "owner"], required=True)
    args = parser.parse_args(argv)
    report = run_s5(args.source)
    path = write_report(report)
    print(f"report -> {path}")
    agg = report.results[0]["aggregate"]
    print(
        f"planted_recall={agg.get('planted_recall')} "
        f"careful_false_alarm={agg.get('careful_false_alarm_rate')} "
        f"precision={agg.get('precision')}"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
