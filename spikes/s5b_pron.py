"""S5b pronunciation re-score on owner's existing S5 takes (T-087)."""

from __future__ import annotations

import argparse
import gc
import json
import tarfile
import urllib.request
from collections import defaultdict
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from spikes.item_synth import S5_UNRELIABLE_PLANTED
from spikes.memory import RssSampler, system_memory_snapshot
from spikes.read_items import S5MinimalPairItem, load_s5_items
from spikes.recording_io import count_existing_s5, s5_wav_path, set_dir
from spikes.report import SpikeReport, host_info, write_report
from spikes.s5_metrics import (
    aggregate_s5,
    expected_word_phones,
    score_minimal_pair,
    strip_carrier_phones,
)
from spikes.s5b_models import (
    POWSM_HF_BASE,
    ZIPA_DIR_NAME,
    ZIPA_RELEASE_TARBALL,
    PhoneRecognizer,
    PowsmCtcPhoneRecognizer,
    ZipaCrSmallPhoneRecognizer,
    powsm_model_dir,
    powsm_model_ready,
    zipa_model_dir,
    zipa_model_ready,
)
from spikes.s5b_report import assert_report_safe, clip_row_for_report

MIN_OWNER_TAKES = 60

AGGREGATE_METRIC_KEYS = (
    "planted_recall",
    "careful_false_alarm_rate",
    "precision",
)

FALSE_ALARM_BAR = 0.20
PRECISION_BAR = 0.70

SHERPA_ONNX_LICENCE = "Apache-2.0 (sherpa-onnx package; k2-fsa/sherpa-onnx)"
ZIPA_WEIGHTS_LICENCE = "CC-BY-4.0 (ZIPA-Cr-small int8 sherpa-onnx package)"
POWSM_WEIGHTS_LICENCE = "CC-BY-4.0 (allan-valin/powsm-ctc-onnx)"
ONNXRUNTIME_LICENCE = "MIT (onnxruntime, transitive dependency)"


def assert_owner_takes_complete(
    item_ids: list[str],
    *,
    recordings_base: Path | None = None,
) -> None:
    n = count_existing_s5(item_ids, base=recordings_base)
    if n < MIN_OWNER_TAKES:
        raise SystemExit(
            f"owner S5 takes: {n}/{MIN_OWNER_TAKES} (need all takes before model load)"
        )


def _clip_paths(
    items: list[S5MinimalPairItem],
    *,
    recordings_base: Path,
) -> dict[tuple[str, str], Path]:
    out: dict[tuple[str, str], Path] = {}
    for item in items:
        for take in ("careful", "planted"):
            p = s5_wav_path(item.id, take, base=recordings_base)  # type: ignore[arg-type]
            if p.is_file():
                out[(item.id, take)] = p
    return out


def build_model_result(
    *,
    recognizer: PhoneRecognizer,
    items: list[S5MinimalPairItem],
    paths: dict[tuple[str, str], Path],
    peak_rss_mb: float,
    mean_rtf: float,
    load_time_s: float,
) -> dict[str, Any]:
    rows: list[dict[str, Any]] = []
    confusion: dict[str, dict[str, int]] = defaultdict(lambda: defaultdict(int))
    total_audio_s = 0.0
    total_process_s = 0.0

    for item in items:
        for take in ("careful", "planted"):
            key = (item.id, take)
            wav = paths.get(key)
            if wav is None:
                continue
            pr = recognizer.transcribe_phones(wav)
            total_audio_s += pr.audio_duration_s
            total_process_s += pr.process_s
            word_phones = strip_carrier_phones(
                list(pr.phones),
                word_phones=expected_word_phones(item.word_ipa),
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
            row = clip_row_for_report(
                {
                    "id": item.id,
                    "take": take,
                    "contrast": item.contrast,
                    "flagged": result.flagged,
                    "expected_phone": item.expected_phone,
                    "heard_at_target": result.heard_at_target,
                    "substitute": item.substitute,
                }
            )
            rows.append(row)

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
    precision = float(agg.get("precision") or 0.0)
    false_alarm = agg.get("careful_false_alarm_rate")
    false_alarm_f = float(false_alarm) if false_alarm is not None else 1.0
    block: dict[str, Any] = {
        "model": recognizer.name,
        "aggregate": {
            **agg,
            "per_contrast": per_contrast,
            "confusion": {k: dict(v) for k, v in confusion.items()},
            "acceptance_precision_ge_0_70": precision >= PRECISION_BAR,
            "acceptance_careful_false_alarm_le_0_20": false_alarm_f <= FALSE_ALARM_BAR,
            "synthetic_unreliable_planted_readings": sorted(S5_UNRELIABLE_PLANTED),
            "peak_rss_mb": peak_rss_mb,
            "mean_rtf": mean_rtf if mean_rtf else (
                total_process_s / total_audio_s if total_audio_s > 0 else None
            ),
            "load_time_s": load_time_s,
        },
        "clips": rows,
    }
    assert_report_safe(block)
    return block


def _score_with_recognizer(
    recognizer: PhoneRecognizer,
    items: list[S5MinimalPairItem],
    paths: dict[tuple[str, str], Path],
) -> dict[str, Any]:
    with RssSampler(interval_s=0.25, include_self=True) as sampler:
        load_s = recognizer.load()
        block = build_model_result(
            recognizer=recognizer,
            items=items,
            paths=paths,
            peak_rss_mb=sampler.peak_mb,
            mean_rtf=0.0,
            load_time_s=load_s,
        )
    recognizer.close()
    gc.collect()
    return block


def _download_file(url: str, dest: Path) -> None:
    dest.parent.mkdir(parents=True, exist_ok=True)
    tmp = dest.with_suffix(dest.suffix + ".tmp")
    urllib.request.urlretrieve(url, tmp)  # noqa: S310 — spike bootstrap only
    tmp.replace(dest)


def ensure_zipa_model() -> None:
    if zipa_model_ready():
        return
    dest_root = zipa_model_dir().parent
    dest_root.mkdir(parents=True, exist_ok=True)
    archive = dest_root / "zipa-int8.tar.bz2"
    if not archive.is_file():
        print(f"downloading ZIPA from {ZIPA_RELEASE_TARBALL}")
        _download_file(ZIPA_RELEASE_TARBALL, archive)
    with tarfile.open(archive, "r:bz2") as tar:
        tar.extractall(path=dest_root, filter="data")
    if not zipa_model_dir().is_dir():
        msg = f"ZIPA extract missing {ZIPA_DIR_NAME}"
        raise FileNotFoundError(msg)


def ensure_powsm_model() -> None:
    if powsm_model_ready():
        return
    dest = powsm_model_dir()
    dest.mkdir(parents=True, exist_ok=True)
    for name in ("model.int8.onnx", "frontend.json", "vocab.json"):
        target = dest / name
        if target.is_file():
            continue
        url = f"{POWSM_HF_BASE}/{name}"
        print(f"downloading POWSM {name}")
        _download_file(url, target)


def run_s5b_owner(
    *,
    write_per_take_debug: bool = True,
    models_base: Path | None = None,
    recordings_base: Path | None = None,
) -> SpikeReport:
    items = load_s5_items()
    item_ids = [i.id for i in items]
    rec_base = recordings_base or set_dir("s5")
    assert_owner_takes_complete(item_ids, recordings_base=rec_base)
    paths = _clip_paths(items, recordings_base=rec_base)
    if len(paths) < MIN_OWNER_TAKES:
        raise SystemExit(f"resolved wav paths: {len(paths)}/{MIN_OWNER_TAKES}")

    deps_note: list[str] = []
    results: list[dict[str, Any]] = []

    if zipa_model_ready(models_base):
        rec = ZipaCrSmallPhoneRecognizer(zipa_model_dir(models_base))
        try:
            results.append(_score_with_recognizer(rec, items, paths))
        except ImportError as exc:
            deps_note.append(f"ZIPA skipped: {exc}")
    else:
        deps_note.append("ZIPA weights not present (run with --fetch-models)")

    if powsm_model_ready(models_base):
        rec = PowsmCtcPhoneRecognizer(powsm_model_dir(models_base))
        try:
            results.append(_score_with_recognizer(rec, items, paths))
        except ImportError as exc:
            deps_note.append(f"POWSM skipped: {exc}")
    else:
        deps_note.append("POWSM weights not present (run with --fetch-models)")

    if write_per_take_debug and results:
        debug_dir = Path("spikes/out") / "s5b_per_take"
        debug_dir.mkdir(parents=True, exist_ok=True)
        for block in results:
            model = block["model"]
            for row in block["clips"]:
                fname = f"{model}_{row['id']}_{row['take']}.json"
                (debug_dir / fname).write_text(
                    json.dumps(row, indent=2, sort_keys=True) + "\n",
                    encoding="utf-8",
                )

    notes = (
        "owner_aggregate_only; models=zipa-cr-small-int8+powsm-ctc-int8; "
        f"runtime_pkg=sherpa-onnx ({SHERPA_ONNX_LICENCE}); "
        f"zipa_weights={ZIPA_WEIGHTS_LICENCE}; "
        f"powsm_weights={POWSM_WEIGHTS_LICENCE}; "
        f"powsm_runtime=onnxruntime ({ONNXRUNTIME_LICENCE})"
    )
    if deps_note:
        notes = notes + "; " + "; ".join(deps_note)

    return SpikeReport(
        spike_id="S5b-pron-owner",
        created_at=datetime.now(UTC).isoformat(),
        host=host_info(),
        results=results,
        notes=notes,
        system_memory=system_memory_snapshot().model_dump(),
        # extra fields via model_dump hack — use results[0] runtime metadata instead
    )


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="S5b pronunciation re-score (T-087)")
    parser.add_argument(
        "--fetch-models",
        action="store_true",
        help="Download CC BY int8 ZIPA and POWSM weights into spikes/out/models/",
    )
    args = parser.parse_args(argv)

    if args.fetch_models:
        ensure_zipa_model()
        ensure_powsm_model()

    report = run_s5b_owner(write_per_take_debug=True)
    if not report.results:
        print("no model results; fetch weights or install deps")
        return 1
    path = write_report(report)
    print(f"report -> {path}")
    for block in report.results:
        agg = block["aggregate"]
        print(
            f"{block['model']}: precision={agg.get('precision')} "
            f"careful_false_alarm={agg.get('careful_false_alarm_rate')} "
            f"planted_recall={agg.get('planted_recall')} "
            f"peak_rss_mb={agg.get('peak_rss_mb')} mean_rtf={agg.get('mean_rtf')}"
        )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())