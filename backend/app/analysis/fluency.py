"""Stage 7: session fluency metrics (deterministic, flu.v1)."""

from __future__ import annotations

import json
import math
from typing import Any

from backend.app.analysis.divergence import normalize
from backend.app.analysis.pipeline import FILLER_TOKENS, parse_words_json
from backend.app.core.config import FluencySettings

_MTLD_FACTOR = 0.72


def _round1(value: float | None) -> float | None:
    if value is None:
        return None
    return round(value, 1)


def _word_token(w: str) -> str:
    norm = normalize(w)
    parts = norm.split()
    return parts[0] if parts else ""


def _is_finite_ms(value: object) -> bool:
    if not isinstance(value, (int, float)):
        return False
    f = float(value)
    return not (math.isnan(f) or math.isinf(f))


def _is_timed_word(item: dict[str, Any]) -> bool:
    return _is_finite_ms(item.get("start_ms")) and _is_finite_ms(item.get("end_ms"))


def _timed_words_all(words_json: list[dict[str, Any]]) -> list[dict[str, Any]]:
    return [w for w in words_json if _is_timed_word(w)]


def _is_filler_item(item: dict[str, Any]) -> bool:
    tok = _word_token(str(item.get("w", "")))
    return bool(tok) and tok in FILLER_TOKENS


def _mtld_direction(tokens: list[str], *, threshold: float = _MTLD_FACTOR) -> float | None:
    if not tokens:
        return None
    factors = 0.0
    types: set[str] = set()
    count = 0
    for tok in tokens:
        count += 1
        types.add(tok)
        ttr = len(types) / count
        if ttr <= threshold:
            factors += 1.0
            types = set()
            count = 0
    if count > 0:
        ttr = len(types) / count
        factors += (1.0 - ttr) / (1.0 - threshold)
    if factors == 0.0:
        return None
    return len(tokens) / factors


def mtld(tokens: list[str], *, factor: float = _MTLD_FACTOR) -> float | None:
    if len(tokens) < 2:
        return None
    fwd = _mtld_direction(tokens, threshold=factor)
    rev = _mtld_direction(list(reversed(tokens)), threshold=factor)
    if fwd is None or rev is None:
        return None
    return (fwd + rev) / 2.0


def run_fluency_stage(
    stage1: dict[str, Any],
    *,
    settings: FluencySettings,
) -> dict[str, Any]:
    turns = list(stage1.get("turns") or [])
    pause_min = settings.pause_min_ms
    long_pause = settings.long_pause_ms
    mtld_min = settings.mtld_min_tokens

    all_tokens: list[str] = []
    filler_total = 0
    repetition_count = 0

    timed_word_count = 0
    speaking_ms = 0
    pause_ms_total = 0
    pause_count = 0
    long_pause_count = 0
    run_lengths: list[int] = []
    untimed_turns = 0

    for row in turns:
        prev_token: str | None = None
        tokens = list(row.get("tokens") or [])
        filler_total += int(row.get("filler_count") or 0)
        for tok in tokens:
            all_tokens.append(tok)
            if prev_token is not None and tok == prev_token:
                repetition_count += 1
            prev_token = tok

        raw_words = parse_words_json(row.get("words_json"))
        timed_all = _timed_words_all(raw_words)
        if not timed_all:
            untimed_turns += 1
            continue

        non_filler_timed = [w for w in timed_all if not _is_filler_item(w)]
        if not non_filler_timed:
            untimed_turns += 1
            continue

        timed_word_count += len(non_filler_timed)
        first = timed_all[0]
        last = timed_all[-1]
        span = int(float(last["end_ms"])) - int(float(first["start_ms"]))
        speaking_ms += max(0, span)

        run_len = 0
        for i, witem in enumerate(timed_all):
            if not _is_filler_item(witem):
                run_len += 1
            if i + 1 < len(timed_all):
                gap = int(float(timed_all[i + 1]["start_ms"])) - int(float(witem["end_ms"]))
                if gap >= pause_min:
                    if run_len > 0:
                        run_lengths.append(run_len)
                    run_len = 0
                    pause_ms_total += gap
                    pause_count += 1
                    if gap >= long_pause:
                        long_pause_count += 1
        if run_len > 0:
            run_lengths.append(run_len)

    words = len(all_tokens)
    learner_turns = len(turns)
    speaking_min = speaking_ms / 60_000.0 if speaking_ms else 0.0
    articulation_denom = max(0, speaking_ms - pause_ms_total) / 60_000.0

    speech_rate = _round1(timed_word_count / speaking_min) if speaking_min > 0 else None
    articulation_rate = (
        _round1(timed_word_count / articulation_denom) if articulation_denom > 0 else None
    )
    pauses_per_min = (
        _round1(pause_count / speaking_min) if speaking_min > 0 else None
    )
    mean_pause = _round1(pause_ms_total / pause_count) if pause_count else None
    mean_run = _round1(sum(run_lengths) / len(run_lengths)) if run_lengths else None
    longest_run = max(run_lengths) if run_lengths else 0
    fillers_per_100w = _round1(100.0 * filler_total / words) if words else None
    reps_per_100w = _round1(100.0 * repetition_count / words) if words else None

    mtld_val: float | None = None
    if len(all_tokens) >= mtld_min:
        raw_mtld = mtld(all_tokens)
        mtld_val = _round1(raw_mtld) if raw_mtld is not None else None

    metrics = {
        "words": words,
        "timed_words": timed_word_count,
        "speaking_ms": speaking_ms,
        "speech_rate_wpm": speech_rate,
        "articulation_rate_wpm": articulation_rate,
        "pauses_per_min": pauses_per_min,
        "mean_pause_ms": mean_pause,
        "long_pauses": long_pause_count,
        "mean_length_of_run": mean_run,
        "longest_run": longest_run,
        "fillers_per_100w": fillers_per_100w,
        "repetitions_per_100w": reps_per_100w,
        "mtld": mtld_val,
        "untimed_turns": untimed_turns,
        "learner_turns": learner_turns,
    }
    return {"metrics": metrics, "version": "flu.v1"}


def parse_fluency_metrics(metrics_json: str | None) -> dict[str, Any] | None:
    if not metrics_json:
        return None
    try:
        data = json.loads(metrics_json)
    except json.JSONDecodeError:
        return None
    if not isinstance(data, dict):
        return None
    flu = data.get("fluency")
    return flu if isinstance(flu, dict) else None


def median_metric(baseline_sessions: list[dict[str, Any]], key: str) -> float | None:
    vals: list[float] = []
    for flu in baseline_sessions:
        raw = flu.get(key)
        if isinstance(raw, (int, float)) and not math.isnan(float(raw)):
            vals.append(float(raw))
    if not vals:
        return None
    vals.sort()
    mid = len(vals) // 2
    if len(vals) % 2 == 1:
        return vals[mid]
    return (vals[mid - 1] + vals[mid]) / 2.0
