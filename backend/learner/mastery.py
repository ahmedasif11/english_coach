"""Pure mastery fold from confirmed observations (doc 10 §3.1). No I/O."""

from __future__ import annotations

import hashlib
import math
from dataclasses import dataclass, field
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any, Literal

import yaml
from pydantic import BaseModel, Field, ValidationError

from backend.core.errors import ConfigError

_REPO_ROOT = Path(__file__).resolve().parents[2]
_DEFAULT_MASTERY_CONFIG = _REPO_ROOT / "config" / "mastery.yaml"

MasteryStateLabel = Literal["unassessed", "needs_practice", "improving", "mastered"]

_CEFR_ORDER: tuple[str, ...] = ("A1", "A2", "B1", "B2", "C1", "C2")
_LEVEL_ALIASES: dict[str, str] = {
    "beginner": "A1",
    "elementary": "A2",
    "pre-intermediate": "A2",
    "preintermediate": "A2",
    "intermediate": "B1",
    "upper-intermediate": "B2",
    "upper intermediate": "B2",
    "advanced": "C1",
}


class MasteryThresholds(BaseModel):
    n_eff_min: float = 3
    needs_practice_mean: float = 0.65
    mastered_mean: float = 0.90
    mastered_p_low: float = 0.80
    indep_min: int = 6
    indep_s0_min: int = 3
    success_distinct_days_min: int = 3
    success_distinct_sessions_min: int = 3
    success_span_days_min: int = 7
    delayed_probe_hours: int = 48
    regression_errors_in_last: int = 2
    regression_window: int = 5


class PriorMean(BaseModel):
    gap_ge_2: float = 0.85
    gap_1: float = 0.6
    gap_le_0: float = 0.3


class PracticeAdaptation(BaseModel):
    rolling_window: int = 6
    raise_accuracy: float = 0.85
    drop_accuracy: float = 0.50
    queue_cap: int = 12
    consecutive_rung3_fails: int = 3


class MasteryConfig(BaseModel):
    config_version: str = "1"
    half_life_days: float = 30
    prior_pseudo: float = 2
    prior_mean: PriorMean = Field(default_factory=PriorMean)
    weights: dict[str, dict[str, float]] = Field(default_factory=dict)
    thresholds: MasteryThresholds = Field(default_factory=MasteryThresholds)
    probe_schedule_days: list[int] = Field(default_factory=lambda: [7, 14, 30, 60])
    probe_jitter_days: int = 1
    practice: PracticeAdaptation = Field(default_factory=PracticeAdaptation)

    def observation_weight(self, context: str, scaffold: str) -> float:
        ctx = self.weights.get(context)
        if ctx is not None and scaffold in ctx:
            return float(ctx[scaffold])
        for block in self.weights.values():
            if scaffold in block:
                return float(block[scaffold])
        msg = f"no weight for context={context!r} scaffold={scaffold!r}"
        raise KeyError(msg)


def mastery_yaml_path() -> Path:
    return _DEFAULT_MASTERY_CONFIG


def load_mastery_yaml(path: Path | None = None) -> MasteryConfig:
    cfg_path = path or mastery_yaml_path()
    if not cfg_path.is_file():
        raise ConfigError(f"mastery config not found: {cfg_path}")
    with cfg_path.open(encoding="utf-8") as fh:
        data = yaml.safe_load(fh) or {}
    try:
        return MasteryConfig.model_validate(data)
    except ValidationError as exc:
        raise ConfigError(f"mastery.yaml invalid: {exc}") from exc


@dataclass(frozen=True, slots=True)
class ConceptFoldInfo:
    level: str | None
    card_version: int | str
    reviewed_by_owner: bool


@dataclass(frozen=True, slots=True)
class FoldObservation:
    ts: datetime
    kind: str
    context: str
    scaffold: str
    session_id: int | None = None
    detector: str | None = None
    detail: dict[str, Any] = field(default_factory=dict)


@dataclass(frozen=True, slots=True)
class MasteryFoldResult:
    state: MasteryStateLabel
    regressed: bool
    alpha: float
    beta: float
    n_eff: float
    p_mean: float
    p_low: float
    criteria: dict[str, Any]
    next_probe_due: datetime | None


def _normalize_level(level: str | None) -> str | None:
    if level is None:
        return None
    key = level.strip().lower()
    if key in _LEVEL_ALIASES:
        return _LEVEL_ALIASES[key]
    upper = level.strip().upper()
    if upper in _CEFR_ORDER:
        return upper
    return None


def _level_index(level: str | None) -> int | None:
    norm = _normalize_level(level)
    if norm is None:
        return None
    return _CEFR_ORDER.index(norm)


def prior_mean_for_levels(
    concept_level: str | None,
    learner_level: str | None,
    cfg: MasteryConfig,
) -> float:
    ci = _level_index(concept_level)
    li = _level_index(learner_level)
    if ci is None or li is None:
        return cfg.prior_mean.gap_le_0
    gap = li - ci
    if gap >= 2:
        return cfg.prior_mean.gap_ge_2
    if gap == 1:
        return cfg.prior_mean.gap_1
    return cfg.prior_mean.gap_le_0


def _is_card_derived(obs: FoldObservation) -> bool:
    if obs.context == "exercise":
        return True
    return bool(obs.detector and obs.detector.startswith("card."))


def observation_counts(
    obs: FoldObservation,
    concept: ConceptFoldInfo,
) -> bool:
    if not _is_card_derived(obs):
        return True
    card_v = obs.detail.get("card_version")
    return (
        concept.reviewed_by_owner
        and card_v is not None
        and card_v == concept.card_version
    )


def _rung_factor(obs: FoldObservation) -> float:
    rung = obs.detail.get("ladder_rung")
    if rung == 2:
        return 0.6
    return 1.0


def _decay_weight(
    base: float,
    *,
    now: datetime,
    obs_ts: datetime,
    half_life_days: float,
) -> float:
    if half_life_days <= 0:
        return base
    age_days = (now - obs_ts).total_seconds() / 86400.0
    if age_days < 0:
        age_days = 0.0
    return base * (0.5 ** (age_days / half_life_days))


def _log_beta(a: float, b: float) -> float:
    return math.lgamma(a) + math.lgamma(b) - math.lgamma(a + b)


def _betacf(a: float, b: float, x: float, eps: float = 3e-14, max_iter: int = 200) -> float:
    am = 1.0
    bm = 1.0
    az = 1.0
    qab = a + b
    qap = a + 1.0
    qam = a - 1.0
    bz = 1.0 - qab * x / qap
    for m in range(1, max_iter + 1):
        em = float(m)
        tem = em + em
        d = em * (b - em) * x / ((qam + tem) * (a + tem))
        ap = az + d * am
        bp = bz + d * bm
        d = -(a + em) * (qab + em) * x / ((a + tem) * (qap + tem))
        app = ap + d * az
        bpp = bp + d * bz
        am = ap / bpp
        bm = bp / bpp
        az = app / bpp
        bz = 1.0
        if abs(az - am) < eps * abs(az):
            return az
    return az


def _regularized_incomplete_beta(a: float, b: float, x: float) -> float:
    if x <= 0.0:
        return 0.0
    if x >= 1.0:
        return 1.0
    if x < (a + 1.0) / (a + b + 2.0):
        return (
            math.exp(a * math.log(x) + b * math.log(1.0 - x) - _log_beta(a, b))
            * _betacf(a, b, x)
            / a
        )
    return 1.0 - (
        math.exp(b * math.log(1.0 - x) + a * math.log(x) - _log_beta(a, b))
        * _betacf(b, a, 1.0 - x)
        / b
    )


def beta_ppf(p: float, a: float, b: float) -> float:
    """10th-percentile (or any p) of Beta(a,b) without scipy."""
    if p <= 0.0:
        return 0.0
    if p >= 1.0:
        return 1.0
    if a <= 0.0 or b <= 0.0:
        return float("nan")
    lo, hi = 0.0, 1.0
    for _ in range(80):
        mid = (lo + hi) * 0.5
        if _regularized_incomplete_beta(a, b, mid) < p:
            lo = mid
        else:
            hi = mid
    return (lo + hi) * 0.5


def _anchor_for_probe(
    obs: FoldObservation,
    counting: list[FoldObservation],
) -> datetime | None:
    prior_ex = [o for o in counting if o.context == "exercise" and o.ts < obs.ts]
    if prior_ex:
        return max(prior_ex, key=lambda o: o.ts).ts
    s0_ok = [
        o
        for o in counting
        if o.scaffold == "S0" and o.kind == "correct_use" and o.ts <= obs.ts
    ]
    if s0_ok:
        return min(s0_ok, key=lambda o: o.ts).ts
    return None


def _anchor_now(counting: list[FoldObservation]) -> datetime | None:
    ex = [o for o in counting if o.context == "exercise"]
    if ex:
        return max(ex, key=lambda o: o.ts).ts
    s0_ok = [o for o in counting if o.scaffold == "S0" and o.kind == "correct_use"]
    if s0_ok:
        return min(s0_ok, key=lambda o: o.ts).ts
    return None


def _criterion_d_met(
    counting: list[FoldObservation],
    *,
    delay: timedelta,
) -> tuple[bool, dict[str, Any]]:
    for o in counting:
        if o.context != "delayed_probe" or o.scaffold != "S0" or o.kind != "correct_use":
            continue
        anchor = _anchor_for_probe(o, counting)
        if anchor is None:
            continue
        if o.ts >= anchor + delay:
            return True, {"anchor_ts": anchor.isoformat(), "probe_ts": o.ts.isoformat()}
    return False, {}


def _hash_jitter_days(user_id: str, concept_id: str, schedule_index: int, max_jitter: int) -> int:
    if max_jitter <= 0:
        return 0
    raw = f"{user_id}:{concept_id}:{schedule_index}".encode()
    digest = hashlib.sha256(raw).hexdigest()
    bucket = int(digest[:8], 16) % (2 * max_jitter + 1)
    return bucket - max_jitter


def fold_mastery(
    observations: list[FoldObservation],
    *,
    concept: ConceptFoldInfo,
    concept_id: str,
    user_id: str,
    prev_state: MasteryStateLabel | None,
    learner_level: str | None,
    cfg: MasteryConfig,
    now: datetime,
) -> MasteryFoldResult:
    if now.tzinfo is None:
        msg = "now must be timezone-aware"
        raise ValueError(msg)

    sorted_obs = sorted(observations, key=lambda o: o.ts)
    counting = [o for o in sorted_obs if observation_counts(o, concept)]

    mean_prior = prior_mean_for_levels(concept.level, learner_level, cfg)
    pseudo = cfg.prior_pseudo
    alpha = mean_prior * pseudo
    beta = (1.0 - mean_prior) * pseudo

    th = cfg.thresholds
    half = cfg.half_life_days

    for o in counting:
        if o.kind in ("self_repair", "gap"):
            continue
        if o.kind not in ("correct_use", "error", "avoidance"):
            continue
        try:
            base_w = cfg.observation_weight(o.context, o.scaffold)
        except KeyError:
            continue
        w = _decay_weight(
            base_w * _rung_factor(o),
            now=now,
            obs_ts=o.ts,
            half_life_days=half,
        )
        if o.kind == "correct_use":
            alpha += w
        else:
            beta += w

    n_eff = (alpha + beta) - pseudo
    denom = alpha + beta
    p_mean = alpha / denom if denom > 0 else 0.0
    p_low = beta_ppf(0.10, alpha, beta) if alpha > 0 and beta > 0 else 0.0

    indep = [o for o in counting if o.scaffold in ("S0", "S1")]

    crit_a = p_mean >= th.mastered_mean and p_low >= th.mastered_p_low
    s0_in_indep = sum(1 for o in indep if o.scaffold == "S0")
    crit_b = len(indep) >= th.indep_min and s0_in_indep >= th.indep_s0_min

    successes = [o for o in indep if o.kind == "correct_use"]
    success_days = {o.ts.astimezone(UTC).date() for o in successes}
    success_sessions = {o.session_id for o in successes if o.session_id is not None}
    span_days = 0.0
    if successes:
        first = min(o.ts for o in successes)
        last = max(o.ts for o in successes)
        span_days = (last - first).total_seconds() / 86400.0
    crit_c = (
        len(success_days) >= th.success_distinct_days_min
        and len(success_sessions) >= th.success_distinct_sessions_min
        and span_days >= th.success_span_days_min
    )

    delay = timedelta(hours=th.delayed_probe_hours)
    crit_d, crit_d_detail = _criterion_d_met(counting, delay=delay)

    last_three = indep[-3:]
    crit_e = len(last_three) >= 3 and all(o.kind == "correct_use" for o in last_three)

    criteria: dict[str, Any] = {
        "a": {
            "met": crit_a,
            "p_mean": p_mean,
            "p_low": p_low,
            "need_mean": th.mastered_mean,
            "need_p_low": th.mastered_p_low,
        },
        "b": {
            "met": crit_b,
            "indep_count": len(indep),
            "s0_count": s0_in_indep,
            "need_indep": th.indep_min,
            "need_s0": th.indep_s0_min,
        },
        "c": {
            "met": crit_c,
            "distinct_days": len(success_days),
            "distinct_sessions": len(success_sessions),
            "span_days": span_days,
            "need_days": th.success_distinct_days_min,
            "need_sessions": th.success_distinct_sessions_min,
            "need_span_days": th.success_span_days_min,
        },
        "d": {"met": crit_d, **crit_d_detail},
        "e": {
            "met": crit_e,
            "last_kinds": [o.kind for o in last_three],
        },
    }

    if n_eff < th.n_eff_min:
        state: MasteryStateLabel = "unassessed"
    elif p_mean < th.needs_practice_mean:
        state = "needs_practice"
    elif crit_a and crit_b and crit_c and crit_d and crit_e:
        state = "mastered"
    else:
        state = "improving"

    regressed = False
    if prev_state == "mastered" and indep:
        window = indep[-th.regression_window :]
        err_count = sum(1 for o in window if o.kind in ("error", "avoidance"))
        if err_count >= th.regression_errors_in_last:
            state = "improving"
            regressed = True

    next_probe_due = _compute_next_probe_due(
        counting=counting,
        state=state,
        crit_d_met=crit_d,
        user_id=user_id,
        concept_id=concept_id,
        cfg=cfg,
        now=now,
        delay=delay,
    )

    return MasteryFoldResult(
        state=state,
        regressed=regressed,
        alpha=alpha,
        beta=beta,
        n_eff=n_eff,
        p_mean=p_mean,
        p_low=p_low,
        criteria=criteria,
        next_probe_due=next_probe_due,
    )


def _compute_next_probe_due(
    *,
    counting: list[FoldObservation],
    state: MasteryStateLabel,
    crit_d_met: bool,
    user_id: str,
    concept_id: str,
    cfg: MasteryConfig,
    now: datetime,
    delay: timedelta,
) -> datetime | None:
    anchor = _anchor_now(counting)
    passed_probes = [
        o
        for o in counting
        if o.context == "delayed_probe"
        and o.scaffold == "S0"
        and o.kind == "correct_use"
    ]

    if state == "mastered" and passed_probes:
        last_pass = max(passed_probes, key=lambda o: o.ts).ts
        idx = min(len(passed_probes) - 1, len(cfg.probe_schedule_days) - 1)
        days = cfg.probe_schedule_days[idx]
        jitter = _hash_jitter_days(user_id, concept_id, idx, cfg.probe_jitter_days)
        return last_pass + timedelta(days=days + jitter)

    if anchor is not None and not crit_d_met:
        return anchor + delay

    if anchor is not None and state != "mastered":
        return anchor + delay

    return None