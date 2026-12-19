"""Planner scoring, persistence, and progress reads (doc 10 §4, doc 05 §11)."""

from __future__ import annotations

import json
import logging
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from typing import Any, Literal

from sqlalchemy import func, select
from sqlalchemy.orm import Session, sessionmaker

from backend.analysis.correct_use import P2_CARD_IDS, load_p2_card
from backend.core.clock import Clock
from backend.core.config import PlannerSettings, Settings
from backend.core.errors import NotFound
from backend.learner.evidence import confirmed_concept_ids, parse_observation_ts
from backend.learner.schemas import NewObservation, ObservationDetail
from backend.learner.service import LearnerService
from backend.storage.models import (
    AppSetting,
    Concept,
    LexiconEvent,
    LexiconItem,
    MasteryHistory,
    MasteryState,
    Observation,
    PracticeRun,
    Profile,
    Recommendation,
)
from backend.storage.models import Session as SessionRow

_LOG = logging.getLogger(__name__)

PlanActivity = Literal["practice", "conversation", "lexicon"]
PlanItemStatus = Literal["open", "accepted", "skipped", "done", "expired"]

_PLAN_STALE_KEY = "plan_stale"


def plan_stale_key() -> str:
    return _PLAN_STALE_KEY


@dataclass(frozen=True)
class PlanReason:
    text: str
    observation_id: int | None = None
    quote: str | None = None
    date: str | None = None

    def to_json(self) -> dict[str, Any]:
        out: dict[str, Any] = {"text": self.text}
        if self.observation_id is not None:
            out["observation_id"] = self.observation_id
        if self.quote is not None:
            out["quote"] = self.quote
        if self.date is not None:
            out["date"] = self.date
        return out


@dataclass(frozen=True)
class ScoredCandidate:
    activity: PlanActivity
    concept_id: str | None
    title: str
    score: float
    est_min: int
    reason: PlanReason
    probe_driven: bool = False
    lexicon_item_id: int | None = None


def need_factor(
    *,
    state: str | None,
    regressed: bool,
    cfg: PlannerSettings,
) -> float:
    label = state or "unassessed"
    if label == "needs_practice":
        return cfg.need.needs_practice
    if regressed:
        return cfg.need.regressed
    if label == "improving":
        return cfg.need.improving
    if label == "mastered":
        return cfg.need.mastered
    return cfg.need.unassessed


def evidence_confidence(confirmed_last_30d: int, cfg: PlannerSettings) -> float:
    if confirmed_last_30d <= 0:
        return 0.0
    return min(1.0, confirmed_last_30d / cfg.evidence_confidence_divisor)


def variety_factor(*, practised_recently: bool, cfg: PlannerSettings) -> float:
    if practised_recently:
        return cfg.variety_recent_multiplier
    return 1.0


def practice_score(
    *,
    need: float,
    evidence_conf: float,
    practised_recently: bool,
    cfg: PlannerSettings,
) -> float:
    variety = variety_factor(practised_recently=practised_recently, cfg=cfg)
    return need * evidence_conf * variety


def lexicon_due_score(
    *,
    practised_recently: bool,
    overdue: bool,
    cfg: PlannerSettings,
) -> float:
    need = cfg.need.lexicon_due
    evidence = 1.0
    due = cfg.due_multiplier if overdue else 1.0
    variety = variety_factor(practised_recently=practised_recently, cfg=cfg)
    return need * evidence * due * variety


def conversation_score(
    *,
    due_probe: bool,
    conversation_first: bool,
    cfg: PlannerSettings,
) -> float:
    due = cfg.due_multiplier if due_probe else 1.0
    score = cfg.conversation_base_score * due
    if conversation_first:
        return score + 10.0
    return score


def select_within_budget(
    ranked: list[ScoredCandidate],
    *,
    budget_min: int,
    cfg: PlannerSettings,
) -> list[ScoredCandidate]:
    chosen: list[ScoredCandidate] = []
    spent = 0
    for cand in ranked:
        if len(chosen) >= cfg.max_items:
            break
        if spent + cand.est_min > budget_min and chosen:
            continue
        if spent + cand.est_min > budget_min and not chosen:
            chosen.append(cand)
            break
        chosen.append(cand)
        spent += cand.est_min
    if not chosen and ranked:
        chosen.append(ranked[0])
    return chosen[: cfg.max_items]


def utc_plan_date(now: datetime) -> str:
    instant = now if now.tzinfo else now.replace(tzinfo=UTC)
    return instant.astimezone(UTC).date().isoformat()


def select_lexicon_stretch_entries(
    db: Session,
    *,
    user_id: int,
    now: datetime,
    limit: int = 2,
) -> list[dict[str, Any]]:
    """Up to two kept lemmas in learning or used_unprompted for conversation stretch (T-092)."""
    instant = now if now.tzinfo else now.replace(tzinfo=UTC)
    now_iso = instant.isoformat().replace("+00:00", "Z")
    rows = db.scalars(
        select(LexiconItem).where(
            LexiconItem.user_id == user_id,
            LexiconItem.status.in_(("learning", "used_unprompted")),
        ),
    ).all()

    def sort_key(row: LexiconItem) -> tuple[int, str]:
        due = row.fsrs_due is not None and str(row.fsrs_due) <= now_iso
        return (0 if due else 1, str(row.fsrs_due or ""), str(row.lemma))

    picked = sorted(rows, key=sort_key)[:limit]
    return [
        {"lexicon_item_id": int(row.id), "lemma": str(row.lemma)}
        for row in picked
    ]


def attach_lexicon_stretch_to_plan(
    plan: dict[str, Any],
    *,
    session_factory: sessionmaker[Session],
    user_id: int,
    now: datetime,
) -> dict[str, Any]:
    if plan.get("lexicon_stretch") is not None:
        return plan
    with session_factory() as db:
        stretch = select_lexicon_stretch_entries(db, user_id=user_id, now=now)
    if not stretch:
        return plan
    merged = dict(plan)
    merged["lexicon_stretch"] = stretch
    return merged


def mark_plan_stale(session_factory: sessionmaker[Session], user_id: int, plan_date: str) -> None:
    with session_factory() as db:
        row = db.get(AppSetting, {"user_id": user_id, "key": _PLAN_STALE_KEY})
        payload = json.dumps({"plan_date": plan_date}, separators=(",", ":"))
        if row is None:
            db.add(AppSetting(user_id=user_id, key=_PLAN_STALE_KEY, value_json=payload))
        else:
            row.value_json = payload
        db.commit()


def _is_plan_stale(db: Session, user_id: int, plan_date: str) -> bool:
    row = db.get(AppSetting, {"user_id": user_id, "key": _PLAN_STALE_KEY})
    if row is None or not row.value_json:
        return False
    try:
        data = json.loads(row.value_json)
    except json.JSONDecodeError:
        return False
    return isinstance(data, dict) and data.get("plan_date") == plan_date


def _clear_plan_stale(db: Session, user_id: int) -> None:
    row = db.get(AppSetting, {"user_id": user_id, "key": _PLAN_STALE_KEY})
    if row is not None:
        db.delete(row)


class PlannerService:
    def __init__(
        self,
        session_factory: sessionmaker[Session],
        clock: Clock,
        learner: LearnerService,
        *,
        settings: Settings,
    ) -> None:
        self._session_factory = session_factory
        self._clock = clock
        self._learner = learner
        self._planner = settings.planner

    def mark_stale(self, user_id: int) -> None:
        plan_date = utc_plan_date(self._clock.now())
        mark_plan_stale(self._session_factory, user_id, plan_date)

    def mark_recommendation_done(self, user_id: int, recommendation_id: int | None) -> None:
        if recommendation_id is None:
            return
        now = self._clock.now().isoformat().replace("+00:00", "Z")
        with self._session_factory() as db:
            row = db.get(Recommendation, recommendation_id)
            if row is None or int(row.user_id) != user_id:
                return
            if row.status in ("open", "accepted"):
                row.status = "done"
                row.created_at = row.created_at or now
            db.commit()
        self.mark_stale(user_id)

    def get_today_plan(self, user_id: int) -> dict[str, Any]:
        now = self._clock.now()
        plan_date = utc_plan_date(now)
        with self._session_factory() as db:
            stale = _is_plan_stale(db, user_id, plan_date)
            rows = db.scalars(
                select(Recommendation)
                .where(
                    Recommendation.user_id == user_id,
                    Recommendation.plan_date == plan_date,
                )
                .order_by(Recommendation.rank.asc().nulls_last(), Recommendation.id.asc()),
            ).all()
            open_rows = [r for r in rows if r.status in ("open", "accepted")]
            if stale or not open_rows:
                self._rebuild_plan_db(db, user_id=user_id, plan_date=plan_date, now=now)
                db.commit()
                rows = db.scalars(
                    select(Recommendation)
                    .where(
                        Recommendation.user_id == user_id,
                        Recommendation.plan_date == plan_date,
                    )
                    .order_by(Recommendation.rank.asc().nulls_last(), Recommendation.id.asc()),
                ).all()
            else:
                _clear_plan_stale(db, user_id)
                db.commit()
            items = self._public_items(db, rows)
        return {"plan_date": plan_date, "items": items}

    def accept_item(self, user_id: int, item_id: int) -> dict[str, Any]:
        with self._session_factory() as db:
            db_row = db.get(Recommendation, item_id)
            if db_row is None or int(db_row.user_id) != user_id:
                raise NotFound(f"plan item not found: {item_id}")
            if db_row.status != "open":
                raise NotFound(f"plan item not found: {item_id}")
            db_row.status = "accepted"
            db.commit()
            item = _row_to_item(db_row, self._planner)
        self.mark_stale(user_id)
        return item

    def skip_item(self, user_id: int, item_id: int) -> dict[str, Any]:
        with self._session_factory() as db:
            db_row = db.get(Recommendation, item_id)
            if db_row is None or int(db_row.user_id) != user_id:
                raise NotFound(f"plan item not found: {item_id}")
            if db_row.status not in ("open", "accepted"):
                raise NotFound(f"plan item not found: {item_id}")
            db_row.status = "skipped"
            concept_id = db_row.concept_id
            db.commit()
            item = _row_to_item(db_row, self._planner)
        plan_date = utc_plan_date(self._clock.now())
        _LOG.info(
            "plan_skip user_id=%s item_id=%s concept_id=%s plan_date=%s",
            user_id,
            item_id,
            concept_id,
            plan_date,
        )
        self.mark_stale(user_id)
        return item

    def list_mastery(self, user_id: int) -> list[dict[str, Any]]:
        with self._session_factory() as db:
            card_ids = {cid for cid in P2_CARD_IDS if load_p2_card(cid) is not None}
            confirmed = set(confirmed_concept_ids(db, user_id))
            allowed = card_ids | confirmed
            if not allowed:
                return []
            rows = db.execute(
                select(MasteryState, Concept)
                .join(Concept, Concept.id == MasteryState.concept_id)
                .where(
                    MasteryState.user_id == user_id,
                    MasteryState.concept_id.in_(sorted(allowed)),
                )
                .order_by(MasteryState.concept_id),
            ).all()
            out: list[dict[str, Any]] = []
            for st, concept in rows:
                out.append(
                    {
                        "concept_id": str(st.concept_id),
                        "title": concept.title,
                        "state": str(st.state or "unassessed"),
                        "regressed": bool(st.regressed),
                        "card_reviewed": bool(concept.reviewed_by_owner),
                        "n_eff": st.n_eff,
                        "last_evidence_at": st.last_evidence_at,
                    },
                )
            seen = {r["concept_id"] for r in out}
            for cid in sorted(card_ids - seen):
                concept = db.get(Concept, cid)
                out.append(
                    {
                        "concept_id": cid,
                        "title": concept.title if concept else cid,
                        "state": "unassessed",
                        "regressed": False,
                        "card_reviewed": bool(concept.reviewed_by_owner) if concept else False,
                        "n_eff": None,
                        "last_evidence_at": None,
                    },
                )
                seen.add(cid)
            for cid in sorted(confirmed - seen):
                concept = db.get(Concept, cid)
                out.append(
                    {
                        "concept_id": cid,
                        "title": concept.title if concept else cid,
                        "state": "unassessed",
                        "regressed": False,
                        "card_reviewed": bool(concept.reviewed_by_owner) if concept else False,
                        "n_eff": None,
                        "last_evidence_at": None,
                    },
                )
            out.sort(key=lambda r: r["concept_id"])
            return out

    def get_concept_detail(self, user_id: int, concept_id: str) -> dict[str, Any]:
        bundle = self._learner.evidence(user_id, concept_id)
        if bundle.state is None and not bundle.observations:
            raise NotFound(f"concept not found: {concept_id}")
        obs_ids = [int(o.id) for o in bundle.observations]
        status_by_id: dict[int, str | None] = {}
        with self._session_factory() as db:
            if obs_ids:
                for row in db.scalars(
                    select(Observation).where(
                        Observation.user_id == user_id,
                        Observation.id.in_(obs_ids),
                    ),
                ):
                    status_by_id[int(row.id)] = row.status
        criteria = bundle.criteria or {}
        counts: dict[str, int] = {}
        quotes: list[dict[str, Any]] = []
        for obs in bundle.observations:
            ctx = obs.context or "unknown"
            sc = obs.scaffold or "S0"
            key = f"{ctx}×{sc}"
            counts[key] = counts.get(key, 0) + 1
            if obs.quote and len(quotes) < 20:
                quotes.append(
                    {
                        "text": obs.quote,
                        "date": (obs.ts or "")[:10] if obs.ts else None,
                        "kind": obs.kind,
                        "status": status_by_id.get(int(obs.id)) or "suspected",
                        "source": obs.context,
                    },
                )
        state = bundle.state.state if bundle.state else "unassessed"
        why = _why_for_state(state, bundle.state.regressed if bundle.state else False)
        history = self._mastery_history(user_id, concept_id)
        return {
            "state": state,
            "why": why,
            "criteria": criteria,
            "counts": counts,
            "quotes": quotes,
            "history": history,
        }

    def get_metrics(self, user_id: int, *, range_key: str = "30d") -> dict[str, Any]:
        if range_key != "30d":
            raise NotFound(f"unsupported metrics range: {range_key}")
        now = self._clock.now()
        if now.tzinfo is None:
            now = now.replace(tzinfo=UTC)
        start = now - timedelta(days=30)
        start_iso = start.isoformat().replace("+00:00", "Z")
        with self._session_factory() as db:
            sessions = db.scalars(
                select(SessionRow)
                .where(
                    SessionRow.user_id == user_id,
                    SessionRow.mode.in_(("conversation", "guided_talk", "baseline")),
                    SessionRow.status == "analyzed",
                    SessionRow.ended_at.is_not(None),
                    SessionRow.ended_at >= start_iso,
                )
                .order_by(SessionRow.ended_at.asc()),
            ).all()
            day_rows: dict[str, dict[str, Any]] = {}
            for sess in sessions:
                day = (sess.ended_at or "")[:10]
                if not day:
                    continue
                metrics = _session_words_minutes(sess)
                errors = int(
                    db.scalar(
                        select(func.count())
                        .select_from(Observation)
                        .where(
                            Observation.user_id == user_id,
                            Observation.session_id == sess.id,
                            Observation.kind == "error",
                            Observation.status == "confirmed",
                        ),
                    )
                    or 0,
                )
                words = int(metrics.get("words") or 0)
                bucket = day_rows.setdefault(
                    day,
                    {"date": day, "words": 0, "minutes": 0.0, "errors_per_100w": 0.0},
                )
                bucket["words"] += words
                bucket["minutes"] += float(metrics.get("minutes") or 0.0)
                prev_words = bucket["words"]
                if prev_words > 0:
                    bucket["errors_per_100w"] = round(
                        (bucket.get("_errors", 0) + errors) / prev_words * 100.0,
                        2,
                    )
                bucket["_errors"] = bucket.get("_errors", 0) + errors
            for bucket in day_rows.values():
                bucket.pop("_errors", None)
            practice_minutes = _practice_minutes(db, user_id=user_id, since_iso=start_iso)
        return {
            "sessions": [day_rows[k] for k in sorted(day_rows)],
            "practice_minutes": practice_minutes,
        }

    def _mastery_history(self, user_id: int, concept_id: str) -> list[dict[str, Any]]:
        with self._session_factory() as db:
            rows = db.scalars(
                select(MasteryHistory)
                .where(
                    MasteryHistory.user_id == user_id,
                    MasteryHistory.concept_id == concept_id,
                )
                .order_by(MasteryHistory.ts.asc()),
            ).all()
            return [
                {
                    "ts": r.ts,
                    "from_state": r.from_state,
                    "to_state": r.to_state,
                    "reason": json.loads(r.reason_json) if r.reason_json else None,
                }
                for r in rows
            ]

    def _public_items(self, db: Session, rows: list[Recommendation]) -> list[dict[str, Any]]:
        cfg = self._planner
        out: list[dict[str, Any]] = []
        for row in rows:
            if row.status == "expired":
                continue
            item = _row_to_item(row, cfg)
            if row.concept_id:
                concept = db.get(Concept, row.concept_id)
                if concept and concept.title:
                    item["title"] = concept.title
            if row.activity == "lexicon" and row.lexicon_item_id is not None:
                lex_row = db.get(LexiconItem, int(row.lexicon_item_id))
                if lex_row is not None:
                    item["title"] = str(lex_row.lemma)
            out.append(item)
        return out

    def _rebuild_plan_db(
        self,
        db: Session,
        *,
        user_id: int,
        plan_date: str,
        now: datetime,
    ) -> None:
        cfg = self._planner
        existing = db.scalars(
            select(Recommendation).where(
                Recommendation.user_id == user_id,
                Recommendation.plan_date == plan_date,
            ),
        ).all()
        kept = [r for r in existing if r.status in ("done", "skipped", "accepted")]
        skipped_concepts = {
            str(r.concept_id) for r in kept if r.status == "skipped" and r.concept_id
        }
        kept_concepts = {str(r.concept_id) for r in kept if r.concept_id}
        skipped_lexicon = {
            int(r.lexicon_item_id)
            for r in kept
            if r.status == "skipped" and r.lexicon_item_id is not None
        }
        kept_lexicon = {
            int(r.lexicon_item_id)
            for r in kept
            if r.lexicon_item_id is not None
        }
        for r in existing:
            if r not in kept:
                db.delete(r)
        budget = self._available_minutes(db, user_id)
        kept_minutes = sum(_est_min_for_row(r, cfg) for r in kept)
        remaining_budget = budget - kept_minutes
        slots = cfg.max_items - len(kept)
        picks: list[ScoredCandidate] = []
        can_add = slots > 0 and (not kept or remaining_budget > 0)
        if can_add:
            ranked = self._rank_candidates(
                db,
                user_id=user_id,
                plan_date=plan_date,
                now=now,
                skipped_concepts=skipped_concepts,
                kept_concepts=kept_concepts,
                skipped_lexicon=skipped_lexicon,
                kept_lexicon=kept_lexicon,
            )
            picks = select_within_budget(
                ranked,
                budget_min=remaining_budget if kept else budget,
                cfg=cfg,
            )
            picks = picks[:slots]
        created_iso = now.isoformat().replace("+00:00", "Z")
        for rank, cand in enumerate(picks, start=len(kept) + 1):
            db.add(
                Recommendation(
                    user_id=user_id,
                    plan_date=plan_date,
                    created_at=created_iso,
                    concept_id=cand.concept_id,
                    lexicon_item_id=cand.lexicon_item_id,
                    activity=cand.activity,
                    reason_json=json.dumps(cand.reason.to_json(), separators=(",", ":")),
                    score=cand.score,
                    rank=rank,
                    status="open",
                ),
            )
        _clear_plan_stale(db, user_id)
        db.flush()

    def _available_minutes(self, db: Session, user_id: int) -> int:
        profile = db.scalars(select(Profile).where(Profile.user_id == user_id)).first()
        if profile is not None and profile.available_min_per_day is not None:
            return int(profile.available_min_per_day)
        return self._planner.default_available_min_per_day

    def _rank_candidates(
        self,
        db: Session,
        *,
        user_id: int,
        plan_date: str,
        now: datetime,
        skipped_concepts: set[str],
        kept_concepts: set[str],
        skipped_lexicon: set[int],
        kept_lexicon: set[int],
    ) -> list[ScoredCandidate]:
        cfg = self._planner
        instant = now if now.tzinfo else now.replace(tzinfo=UTC)
        plan_day = datetime.fromisoformat(plan_date).replace(tzinfo=UTC).date()
        window_start = instant - timedelta(days=cfg.evidence_window_days)
        practised = self._recent_practice_concepts(db, user_id=user_id, plan_date=plan_date)
        reviewed_lexicon = self._recent_lexicon_reviews(db, user_id=user_id, plan_date=plan_date)
        analyzed_convos = self._analyzed_conversation_count(db, user_id)
        conversation_first = analyzed_convos < cfg.cold_start_conversation_sessions
        due_ids = {p.concept_id for p in self._learner.due_probes(user_id, now=instant)}

        mastery_rows = db.scalars(
            select(MasteryState).where(MasteryState.user_id == user_id),
        ).all()
        mastery_by_id = {str(r.concept_id): r for r in mastery_rows}

        candidates: list[ScoredCandidate] = []
        for concept_id in sorted(P2_CARD_IDS):
            if concept_id in skipped_concepts or concept_id in kept_concepts:
                continue
            if load_p2_card(concept_id) is None:
                continue
            concept = db.get(Concept, concept_id)
            title = concept.title if concept else concept_id
            st = mastery_by_id.get(concept_id)
            state = str(st.state) if st and st.state else "unassessed"
            regressed = bool(st.regressed) if st else False
            confirmed_30 = self._confirmed_count_since(
                db,
                user_id=user_id,
                concept_id=concept_id,
                since=window_start,
            )
            ev_conf = evidence_confidence(confirmed_30, cfg)
            need = need_factor(state=state, regressed=regressed, cfg=cfg)
            score = practice_score(
                need=need,
                evidence_conf=ev_conf,
                practised_recently=concept_id in practised,
                cfg=cfg,
            )
            if score <= 0:
                continue
            reason = self._need_reason(
                db,
                user_id=user_id,
                concept_id=concept_id,
                title=title,
                cfg=cfg,
            )
            candidates.append(
                ScoredCandidate(
                    activity="practice",
                    concept_id=concept_id,
                    title=title,
                    score=score,
                    est_min=cfg.practice_est_min,
                    reason=reason,
                ),
            )

        for row in self._learner.due_lexicon(user_id, now=instant):
            item_id = int(row.id)
            if item_id in skipped_lexicon or item_id in kept_lexicon:
                continue
            lemma = str(row.lemma)
            overdue = self._lexicon_overdue(row.fsrs_due, plan_day)
            score = lexicon_due_score(
                practised_recently=item_id in reviewed_lexicon,
                overdue=overdue,
                cfg=cfg,
            )
            due_date = (row.fsrs_due or "")[:10] or plan_date
            reason = PlanReason(
                text=f'"{lemma}" — FSRS review due ({due_date}).',
                date=due_date,
            )
            candidates.append(
                ScoredCandidate(
                    activity="lexicon",
                    concept_id=None,
                    title=lemma,
                    score=score,
                    est_min=cfg.lexicon_est_min,
                    reason=reason,
                    lexicon_item_id=item_id,
                ),
            )

        probe_targets = self._conversation_probe_targets(
            mastery_by_id,
            due_ids=due_ids,
            skipped=skipped_concepts,
        )
        conv_due = any(t in due_ids for t in probe_targets)
        conv_score = conversation_score(
            due_probe=conv_due,
            conversation_first=conversation_first,
            cfg=cfg,
        )
        conv_reason = self._conversation_reason(
            db,
            user_id=user_id,
            probe_targets=probe_targets,
            due_ids=due_ids,
            mastery_by_id=mastery_by_id,
        )
        candidates.append(
            ScoredCandidate(
                activity="conversation",
                concept_id=None,
                title="Conversation practice",
                score=conv_score,
                est_min=cfg.conversation_est_min,
                reason=conv_reason,
                probe_driven=conv_due,
            ),
        )
        candidates.sort(key=lambda c: (-c.score, c.activity, c.title))
        return candidates

    def _conversation_probe_targets(
        self,
        mastery_by_id: dict[str, MasteryState],
        *,
        due_ids: set[str],
        skipped: set[str],
    ) -> list[str]:
        scored: list[tuple[float, str]] = []
        cfg = self._planner
        for cid, st in mastery_by_id.items():
            if cid in skipped:
                continue
            state = str(st.state or "unassessed")
            regressed = bool(st.regressed)
            weak = state in ("needs_practice", "unassessed", "improving") or regressed
            if cid not in due_ids and not weak:
                continue
            need = need_factor(state=state, regressed=regressed, cfg=cfg)
            if cid in due_ids:
                need *= cfg.due_multiplier
            scored.append((need, cid))
        scored.sort(key=lambda x: (-x[0], x[1]))
        return [cid for _, cid in scored[:2]]

    def _confirmed_count_since(
        self,
        db: Session,
        *,
        user_id: int,
        concept_id: str,
        since: datetime,
    ) -> int:
        rows = db.scalars(
            select(Observation).where(
                Observation.user_id == user_id,
                Observation.concept_id == concept_id,
                Observation.status == "confirmed",
            ),
        ).all()
        count = 0
        for row in rows:
            if parse_observation_ts(row.ts) >= since:
                count += 1
        return count

    @staticmethod
    def _lexicon_overdue(fsrs_due: str | None, plan_day: datetime.date) -> bool:
        if not fsrs_due:
            return False
        try:
            due_day = parse_observation_ts(fsrs_due).astimezone(UTC).date()
        except ValueError:
            return False
        return due_day < plan_day

    def _recent_lexicon_reviews(
        self,
        db: Session,
        *,
        user_id: int,
        plan_date: str,
    ) -> set[int]:
        cfg = self._planner
        day = datetime.fromisoformat(plan_date).replace(tzinfo=UTC)
        dates = {day.date()}
        for d in range(1, cfg.variety_lookback_days + 1):
            dates.add((day - timedelta(days=d)).date())
        reviewed: set[int] = set()
        runs = db.scalars(
            select(PracticeRun).where(
                PracticeRun.user_id == user_id,
                PracticeRun.lexicon_item_id.is_not(None),
                PracticeRun.ended_at.is_not(None),
            ),
        ).all()
        for run in runs:
            if run.lexicon_item_id is None:
                continue
            try:
                rd = parse_observation_ts(run.ended_at or "").astimezone(UTC).date()
            except ValueError:
                continue
            if rd in dates:
                reviewed.add(int(run.lexicon_item_id))
        events = db.scalars(
            select(LexiconEvent).where(
                LexiconEvent.user_id == user_id,
                LexiconEvent.kind == "review",
            ),
        ).all()
        for event in events:
            try:
                rd = parse_observation_ts(event.ts or "").astimezone(UTC).date()
            except ValueError:
                continue
            if rd in dates:
                reviewed.add(int(event.lexicon_item_id))
        return reviewed

    def _recent_practice_concepts(
        self,
        db: Session,
        *,
        user_id: int,
        plan_date: str,
    ) -> set[str]:
        cfg = self._planner
        day = datetime.fromisoformat(plan_date).replace(tzinfo=UTC)
        dates = {day.date()}
        for d in range(1, cfg.variety_lookback_days + 1):
            dates.add((day - timedelta(days=d)).date())
        runs = db.scalars(
            select(PracticeRun).where(PracticeRun.user_id == user_id),
        ).all()
        out: set[str] = set()
        for run in runs:
            if not run.concept_id or not run.ended_at:
                continue
            try:
                rd = parse_observation_ts(run.ended_at).astimezone(UTC).date()
            except ValueError:
                continue
            if rd in dates:
                out.add(str(run.concept_id))
        return out

    def _analyzed_conversation_count(self, db: Session, user_id: int) -> int:
        return int(
            db.scalar(
                select(func.count())
                .select_from(SessionRow)
                .where(
                    SessionRow.user_id == user_id,
                    SessionRow.mode.in_(("conversation", "guided_talk")),
                    SessionRow.status == "analyzed",
                ),
            )
            or 0,
        )

    def _need_reason(
        self,
        db: Session,
        *,
        user_id: int,
        concept_id: str,
        title: str,
        cfg: PlannerSettings,
    ) -> PlanReason:
        err = db.scalars(
            select(Observation)
            .where(
                Observation.user_id == user_id,
                Observation.concept_id == concept_id,
                Observation.kind == "error",
                Observation.status == "confirmed",
            )
            .order_by(Observation.ts.desc()),
        ).first()
        if err is None:
            return PlanReason(text=f"Practice {title} based on your recent learning focus.")
        session_ids = db.scalars(
            select(Observation.session_id)
            .where(
                Observation.user_id == user_id,
                Observation.concept_id == concept_id,
                Observation.kind == "error",
                Observation.status == "confirmed",
                Observation.session_id.is_not(None),
            )
            .distinct()
            .order_by(Observation.session_id.desc())
            .limit(cfg.reason_error_sessions),
        ).all()
        if session_ids:
            count = int(
                db.scalar(
                    select(func.count())
                    .select_from(Observation)
                    .where(
                        Observation.user_id == user_id,
                        Observation.concept_id == concept_id,
                        Observation.kind == "error",
                        Observation.status == "confirmed",
                        Observation.session_id.in_(session_ids),
                    ),
                )
                or 0,
            )
        else:
            count = 1
        quote = err.original_text or err.corrected_text or ""
        date = (err.ts or "")[:10] if err.ts else None
        text = (
            f'"{quote}" ({date}) — {count} confirmed error'
            f"{'' if count == 1 else 's'} in your last {len(session_ids)} session"
            f"{'' if len(session_ids) == 1 else 's'}."
        )
        return PlanReason(
            text=text,
            observation_id=int(err.id),
            quote=quote or None,
            date=date,
        )

    def _conversation_reason(
        self,
        db: Session,
        *,
        user_id: int,
        probe_targets: list[str],
        due_ids: set[str],
        mastery_by_id: dict[str, MasteryState],
    ) -> PlanReason:
        for cid in probe_targets:
            if cid not in due_ids:
                continue
            concept = db.get(Concept, cid)
            title = concept.title if concept else cid
            st = mastery_by_id.get(cid)
            practised = (st.last_taught_at or st.last_evidence_at or "")[:10] if st else None
            date = practised or "recently"
            text = f"Check on {title} is due (practised {date})."
            return PlanReason(text=text, date=date)
        return PlanReason(text="Keep talking — conversation builds usable evidence.")

    def simulate_day_observations(
        self,
        user_id: int,
        *,
        weak_concept: str,
        day_index: int,
        session_id: int,
    ) -> None:
        """Test helper: inject confirmed conversation errors for the weak concept."""
        ts = self._clock.now().isoformat().replace("+00:00", "Z")
        self._learner.add_observations(
            [
                NewObservation(
                    concept_id=weak_concept,
                    kind="error",
                    context="conversation",
                    scaffold="S0",
                    status="confirmed",
                    session_id=session_id,
                    ts=ts,
                    original_text=f"error sample day {day_index}",
                    detector="test.sim",
                    detail=ObservationDetail(confirmed_by=["test"]),
                ),
            ],
        )
        self._learner.recompute(user_id, [weak_concept])


def _row_to_item(row: Recommendation, cfg: PlannerSettings | None = None) -> dict[str, Any]:
    reason: dict[str, Any] = {"text": ""}
    if row.reason_json:
        try:
            loaded = json.loads(row.reason_json)
            if isinstance(loaded, dict):
                reason = loaded
        except json.JSONDecodeError:
            pass
    return {
        "id": int(row.id),
        "activity": row.activity,
        "concept_id": row.concept_id,
        "lexicon_item_id": int(row.lexicon_item_id) if row.lexicon_item_id is not None else None,
        "title": _item_title(row),
        "reason": reason,
        "est_min": _est_min_for_row(row, cfg),
        "status": row.status,
    }


def _item_title(row: Recommendation) -> str:
    if row.activity == "conversation":
        return "Conversation practice"
    if row.activity == "lexicon":
        if row.reason_json:
            try:
                loaded = json.loads(row.reason_json)
                if isinstance(loaded, dict) and loaded.get("text"):
                    text = str(loaded["text"])
                    if text.startswith('"') and '" —' in text:
                        return text[1 : text.index('" —')]
            except json.JSONDecodeError:
                pass
        return "Vocabulary"
    return str(row.concept_id or "Practice")


def _est_min_for_row(row: Recommendation, cfg: PlannerSettings | None) -> int:
    if cfg is None:
        if row.activity == "conversation":
            return 10
        if row.activity == "lexicon":
            return 5
        return 12
    if row.activity == "conversation":
        return cfg.conversation_est_min
    if row.activity == "lexicon":
        return cfg.lexicon_est_min
    return cfg.practice_est_min


def _why_for_state(state: str, regressed: bool) -> str:
    if state == "needs_practice":
        return "Recent errors show this still needs work."
    if regressed:
        return "Performance dropped after earlier success."
    if state == "improving":
        return "Evidence is trending positive but not stable yet."
    if state == "mastered":
        return "Criteria for mastery are met on current evidence."
    return "Not enough confirmed evidence yet."


def _session_words_minutes(sess: SessionRow) -> dict[str, Any]:
    if not sess.metrics_json:
        return {"words": 0, "minutes": 0.0}
    try:
        data = json.loads(sess.metrics_json)
    except json.JSONDecodeError:
        return {"words": 0, "minutes": 0.0}
    flu = data.get("fluency") if isinstance(data, dict) else None
    words = 0
    if isinstance(flu, dict):
        words = int(flu.get("words") or 0)
    minutes = 0.0
    if sess.started_at and sess.ended_at:
        try:
            start = parse_observation_ts(sess.started_at)
            end = parse_observation_ts(sess.ended_at)
            minutes = max(0.0, (end - start).total_seconds() / 60.0)
        except ValueError:
            minutes = 0.0
    return {"words": words, "minutes": round(minutes, 1)}


def _practice_minutes(db: Session, *, user_id: int, since_iso: str) -> float:
    runs = db.scalars(
        select(PracticeRun).where(
            PracticeRun.user_id == user_id,
            PracticeRun.ended_at.is_not(None),
            PracticeRun.ended_at >= since_iso,
        ),
    ).all()
    total = 0.0
    for run in runs:
        if not run.started_at or not run.ended_at:
            continue
        try:
            start = parse_observation_ts(run.started_at)
            end = parse_observation_ts(run.ended_at)
            total += max(0.0, (end - start).total_seconds() / 60.0)
        except ValueError:
            continue
    return round(total, 1)