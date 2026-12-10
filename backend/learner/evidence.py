"""Load observations and persist mastery fold results (doc 10 §3.1)."""

from __future__ import annotations

import json
from datetime import UTC, datetime
from typing import Any

from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from backend.learner.mastery import (
    ConceptFoldInfo,
    FoldObservation,
    MasteryConfig,
    MasteryFoldResult,
    MasteryStateLabel,
    fold_mastery,
)
from backend.storage.models import Concept, MasteryHistory, MasteryState, Observation, Profile


def parse_observation_ts(raw: str | None) -> datetime:
    if not raw:
        return datetime.min.replace(tzinfo=UTC)
    text = raw.replace("Z", "+00:00")
    dt = datetime.fromisoformat(text)
    if dt.tzinfo is None:
        return dt.replace(tzinfo=UTC)
    return dt


def observation_to_fold(row: Observation) -> FoldObservation:
    detail = {}
    if row.detail_json:
        try:
            loaded = json.loads(row.detail_json)
            if isinstance(loaded, dict):
                detail = loaded
        except json.JSONDecodeError:
            detail = {}
    return FoldObservation(
        ts=parse_observation_ts(row.ts),
        kind=str(row.kind or ""),
        context=str(row.context or ""),
        scaffold=str(row.scaffold or ""),
        session_id=row.session_id,
        detector=row.detector,
        detail=detail,
    )


def concept_fold_info(row: Concept) -> ConceptFoldInfo:
    card_v = row.card_version
    if card_v is not None and card_v.isdigit():
        card_version: int | str = int(card_v)
    else:
        card_version = card_v if card_v is not None else 1
    return ConceptFoldInfo(
        level=row.level,
        card_version=card_version,
        reviewed_by_owner=bool(row.reviewed_by_owner),
    )


def learner_level_for_user(db: Session, user_id: int) -> str | None:
    profile = db.scalars(select(Profile).where(Profile.user_id == user_id)).first()
    if profile is None:
        return None
    return profile.self_level or profile.level_estimate


def confirmed_concept_ids(db: Session, user_id: int) -> list[str]:
    rows = db.scalars(
        select(Observation.concept_id)
        .where(
            Observation.user_id == user_id,
            Observation.status == "confirmed",
            Observation.concept_id.is_not(None),
        )
        .distinct()
    ).all()
    return sorted({str(r) for r in rows if r})


def load_fold_observations(
    db: Session,
    *,
    user_id: int,
    concept_id: str,
) -> list[FoldObservation]:
    rows = db.scalars(
        select(Observation)
        .where(
            Observation.user_id == user_id,
            Observation.concept_id == concept_id,
            Observation.status == "confirmed",
        )
        .order_by(Observation.ts.asc())
    ).all()
    return [observation_to_fold(r) for r in rows]


def _iso(dt: datetime | None) -> str | None:
    if dt is None:
        return None
    return dt.isoformat().replace("+00:00", "Z")


def _counting_fields(
    counting: list[FoldObservation],
    fold: MasteryFoldResult,
) -> dict[str, Any]:
    indep = [o for o in counting if o.scaffold in ("S0", "S1")]
    successes = [o for o in indep if o.kind == "correct_use"]
    success_days = {o.ts.astimezone(UTC).date() for o in successes}
    success_sessions = {o.session_id for o in successes if o.session_id is not None}
    first_success = min(successes, key=lambda o: o.ts) if successes else None
    last_success = max(successes, key=lambda o: o.ts) if successes else None
    last_evidence = max(counting, key=lambda o: o.ts) if counting else None
    exercise = [o for o in counting if o.context == "exercise"]
    last_taught = max(exercise, key=lambda o: o.ts) if exercise else None
    passed_probes = [
        o
        for o in counting
        if o.context == "delayed_probe"
        and o.scaffold == "S0"
        and o.kind == "correct_use"
    ]
    probe_interval_days: int | None = None
    if passed_probes:
        probe_interval_days = min(len(passed_probes), 4)  # schedule index + 1 capped

    return {
        "independent_opps": len(indep),
        "spontaneous_opps": sum(1 for o in indep if o.scaffold == "S0"),
        "distinct_days": len(success_days),
        "distinct_sessions": len(success_sessions),
        "first_success_at": _iso(first_success.ts if first_success else None),
        "last_success_at": _iso(last_success.ts if last_success else None),
        "last_evidence_at": _iso(last_evidence.ts if last_evidence else None),
        "delayed_probe_passed": 1 if fold.criteria.get("d", {}).get("met") else 0,
        "last_taught_at": _iso(last_taught.ts if last_taught else None),
        "next_probe_due": _iso(fold.next_probe_due),
        "probe_interval_days": probe_interval_days,
    }


def apply_fold_result(
    db: Session,
    *,
    user_id: int,
    concept_id: str,
    concept: Concept,
    fold: MasteryFoldResult,
    counting: list[FoldObservation],
    cfg: MasteryConfig,
    now_iso: str,
    prev_state: MasteryStateLabel | None,
) -> bool:
    """Upsert mastery_state; insert history when state label changes. Returns True if changed."""
    extra = _counting_fields(counting, fold)
    criteria_json = json.dumps(fold.criteria, separators=(",", ":"))
    row = db.get(MasteryState, {"user_id": user_id, "concept_id": concept_id})
    if row is None:
        row = MasteryState(user_id=user_id, concept_id=concept_id)
        db.add(row)

    from_state = row.state
    row.state = fold.state
    row.regressed = 1 if fold.regressed else 0
    row.alpha = fold.alpha
    row.beta = fold.beta
    row.n_eff = fold.n_eff
    row.p_mean = fold.p_mean
    row.p_low = fold.p_low
    row.independent_opps = extra["independent_opps"]
    row.spontaneous_opps = extra["spontaneous_opps"]
    row.distinct_days = extra["distinct_days"]
    row.distinct_sessions = extra["distinct_sessions"]
    row.first_success_at = extra["first_success_at"]
    row.last_success_at = extra["last_success_at"]
    row.last_evidence_at = extra["last_evidence_at"]
    row.delayed_probe_passed = extra["delayed_probe_passed"]
    row.last_taught_at = extra["last_taught_at"]
    row.next_probe_due = extra["next_probe_due"]
    row.probe_interval_days = extra["probe_interval_days"]
    row.criteria_json = criteria_json
    row.config_version = cfg.config_version
    row.updated_at = now_iso

    changed = from_state != fold.state or from_state is None
    if changed:
        reason = {
            "regressed": fold.regressed,
            "prev_state": prev_state or from_state,
            "n_eff": fold.n_eff,
            "p_mean": fold.p_mean,
        }
        hist = MasteryHistory(
            user_id=user_id,
            concept_id=concept_id,
            ts=now_iso,
            from_state=from_state,
            to_state=fold.state,
            reason_json=json.dumps(reason, separators=(",", ":")),
            config_version=cfg.config_version,
        )
        db.add(hist)
    return changed


def fold_for_concept(
    db: Session,
    *,
    user_id: int,
    concept_id: str,
    cfg: MasteryConfig,
    now: datetime,
) -> tuple[MasteryFoldResult, list[FoldObservation], Concept]:
    concept_row = db.get(Concept, concept_id)
    if concept_row is None:
        msg = f"unknown concept_id: {concept_id}"
        raise KeyError(msg)
    fold_obs = load_fold_observations(db, user_id=user_id, concept_id=concept_id)
    prev_row = db.get(MasteryState, {"user_id": user_id, "concept_id": concept_id})
    prev_state: MasteryStateLabel | None = None
    if prev_row is not None and prev_row.state in (
        "unassessed",
        "needs_practice",
        "improving",
        "mastered",
    ):
        prev_state = prev_row.state  # type: ignore[assignment]
    learner_level = learner_level_for_user(db, user_id)
    info = concept_fold_info(concept_row)
    fold = fold_mastery(
        fold_obs,
        concept=info,
        concept_id=concept_id,
        user_id=str(user_id),
        prev_state=prev_state,
        learner_level=learner_level,
        cfg=cfg,
        now=now,
    )
    from backend.learner.mastery import observation_counts

    counting = [o for o in fold_obs if observation_counts(o, info)]
    return fold, counting, concept_row


def clear_mastery_cache(db: Session, user_id: int) -> None:
    db.execute(delete(MasteryHistory).where(MasteryHistory.user_id == user_id))
    db.execute(delete(MasteryState).where(MasteryState.user_id == user_id))