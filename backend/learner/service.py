from __future__ import annotations

import json
import logging
from datetime import UTC, datetime
from typing import Any, Literal

from sqlalchemy import delete, select
from sqlalchemy.orm import Session, sessionmaker

from backend.analysis.gec_diff import DiffEdit, apply_diff_edits
from backend.core.clock import Clock
from backend.core.errors import Conflict, NotFound
from backend.learner.evidence import (
    apply_fold_result,
    clear_mastery_cache,
    confirmed_concept_ids,
    fold_for_concept,
)
from backend.learner.mastery import load_mastery_yaml
from backend.learner.schemas import (
    AddFactInput,
    ConceptState,
    DetectorUseInput,
    DisputeResult,
    EvidenceBundle,
    EvidenceObservation,
    LearnerValidationError,
    LexiconCandidate,
    MasteryChange,
    NewObservation,
    ObservationDetail,
    PracticeItemRef,
    ProbeDue,
    ProfileFactView,
    PromotionResult,
    ScenarioResultInput,
    TimedTalkInput,
    TimedTalkView,
    UpdateFactInput,
    default_observation_weight,
    normalize_fact_key_value,
    validate_dispute_note,
    validate_dispute_reason,
    validate_new_observation,
)
from backend.learner.vocab_schedule import VocabCard, VocabRating, new_card, review_card
from backend.storage.models import (
    Attempt,
    Concept,
    Dispute,
    LexiconEvent,
    LexiconItem,
    MasteryHistory,
    MasteryState,
    Observation,
    PracticeRun,
    ProfileFact,
    Recommendation,
    ScenarioResult,
    TimedTalk,
    WeeklySummary,
)
from backend.storage.models import Session as SessionRow

_LOG = logging.getLogger(__name__)


def _iso_now(clock: Clock) -> str:
    return clock.now().isoformat().replace("+00:00", "Z")


def _detail_to_json(detail: ObservationDetail | dict[str, Any] | None) -> str | None:
    if detail is None:
        return None
    if isinstance(detail, ObservationDetail):
        payload = detail.model_dump(exclude_none=True)
    else:
        payload = detail
    if not payload:
        return None
    return json.dumps(payload, separators=(",", ":"))


def _parse_detail_json(raw: str | None) -> dict[str, Any]:
    if not raw:
        return {}
    data = json.loads(raw)
    if not isinstance(data, dict):
        return {}
    return data


class LearnerService:
    def __init__(
        self,
        session_factory: sessionmaker[Session],
        clock: Clock,
        *,
        user_id: int | None = None,
    ) -> None:
        self._session_factory = session_factory
        self._clock = clock
        self._user_id = user_id

    def _scoped_user_id(self, db: Session) -> int:
        if self._user_id is not None:
            return self._user_id
        from backend.storage.local_user import ensure_local_user

        return ensure_local_user(db, self._clock)

    def _observation_user_id(self, db: Session, obs: NewObservation) -> int:
        if obs.session_id is not None:
            row = db.get(SessionRow, int(obs.session_id))
            if row is not None:
                return int(row.user_id)
        return self._scoped_user_id(db)

    def insert_gec_findings(
        self,
        *,
        session_id: int,
        context: str,
        findings: list[dict[str, Any]],
        sentences_by_key: dict[tuple[int, int], dict[str, Any]],
        stage5_edits: list[dict[str, Any]],
        prompt_version: str | None,
        model_name: str | None,
        n_samples: int,
        gmap_version: str,
        detector: str,
    ) -> list[int]:
        payload: list[NewObservation] = []
        for f in findings:
            sent = sentences_by_key.get((int(f["turn_id"]), int(f["sent_idx"])))
            if sent is None:
                continue
            sentence = str(sent["text"])
            diff = _gec_edit_for_finding(
                f,
                stage5_edits,
                list(sent.get("edits") or []),
            )
            corrected = apply_diff_edits(sentence, [diff]) if diff is not None else None
            demoted_by = list(f.get("demoted_by") or [])
            confirmed_by = list(f.get("confirmed_by") or [])
            detail: dict[str, Any] = {
                "confirmed_by": confirmed_by or None,
                "demoted_by": demoted_by or None,
                "category_id": f.get("category_id"),
                "type": f.get("type"),
                "op": f.get("op"),
                "original": f.get("original"),
                "replacement": f.get("replacement"),
                "votes": f.get("votes"),
                "n_samples": n_samples,
                "classifier_conf": f.get("classifier_conf"),
                "span_conf": f.get("span_conf"),
                "divergence_support": f.get("divergence_support"),
                "sent_idx": f.get("sent_idx"),
                "gmap_version": gmap_version,
            }
            detail = {k: v for k, v in detail.items() if v is not None}
            obs_context = str(f.get("context") or context)
            obs_scaffold = str(f.get("scaffold") or "S0")
            payload.append(
                NewObservation(
                    concept_id=str(f["concept_id"]),
                    kind="error",
                    context=obs_context,
                    scaffold=obs_scaffold,
                    status=str(f["tier"]),
                    confidence=float(f.get("confidence") or 0.0),
                    session_id=session_id,
                    turn_id=int(f["turn_id"]),
                    span_start=int(f["start"]),
                    span_end=int(f["end"]),
                    original_text=sentence,
                    corrected_text=corrected,
                    explanation=None,
                    detail=ObservationDetail.model_validate(detail),
                    detector=detector,
                    prompt_version=prompt_version,
                    model_name=model_name,
                )
            )
        return self.add_observations(payload)

    def session_observation_ids(self, session_id: int, detector: str) -> list[int]:
        with self._session_factory() as db:
            rows = db.scalars(
                select(Observation.id).where(
                    Observation.session_id == session_id,
                    Observation.detector == detector,
                )
            ).all()
            return [int(r) for r in rows]

    def promote_or_demote(self, session_id: int) -> PromotionResult:
        now = _iso_now(self._clock)
        promoted_ids: list[int] = []
        with self._session_factory() as db:
            current = db.get(SessionRow, session_id)
            if current is None:
                return PromotionResult(promoted_ids=[])

            owner_id = int(current.user_id)
            others = db.scalars(
                select(SessionRow)
                .where(
                    SessionRow.user_id == owner_id,
                    SessionRow.status == "analyzed",
                    SessionRow.id != session_id,
                    SessionRow.started_at.is_not(None),
                )
                .order_by(SessionRow.started_at.desc())
                .limit(2)
            ).all()
            window_ids = {session_id, *(int(s.id) for s in others)}

            candidates = db.scalars(
                select(Observation).where(
                    Observation.user_id == owner_id,
                    Observation.session_id.in_(window_ids),
                    Observation.kind == "error",
                    Observation.status == "suspected",
                )
            ).all()

            by_category: dict[str, list[Observation]] = {}
            for obs in candidates:
                detail = _parse_detail_json(obs.detail_json)
                demoted = detail.get("demoted_by")
                if demoted != ["votes"]:
                    continue
                cat = detail.get("category_id")
                if not isinstance(cat, str):
                    continue
                by_category.setdefault(cat, []).append(obs)

            current_eligible: set[str] = set()
            for obs in candidates:
                if obs.session_id != session_id:
                    continue
                detail = _parse_detail_json(obs.detail_json)
                if detail.get("demoted_by") != ["votes"]:
                    continue
                cat = detail.get("category_id")
                if isinstance(cat, str):
                    current_eligible.add(cat)

            for cat_id, group in by_category.items():
                if cat_id not in current_eligible:
                    continue
                turn_ids = {int(o.turn_id) for o in group if o.turn_id is not None}
                if len(turn_ids) < 2:
                    continue
                session_ids = sorted({int(o.session_id) for o in group if o.session_id is not None})
                for obs in group:
                    if obs.status != "suspected":
                        continue
                    detail = _parse_detail_json(obs.detail_json)
                    if detail.get("confirmed_by") == ["recurrence"]:
                        continue
                    detail["confirmed_by"] = ["recurrence"]
                    detail["recurrence"] = {
                        "category_id": cat_id,
                        "turn_ids": sorted(turn_ids),
                        "session_ids": session_ids,
                    }
                    history = detail.get("history")
                    if not isinstance(history, list):
                        history = []
                    history.append(
                        {
                            "ts": now,
                            "from": "suspected",
                            "to": "confirmed",
                            "by": "recurrence",
                        }
                    )
                    detail["history"] = history
                    obs.status = "confirmed"
                    obs.detail_json = json.dumps(detail, separators=(",", ":"))
                    promoted_ids.append(int(obs.id))

            if promoted_ids:
                db.commit()
            else:
                db.rollback()

        _LOG.info("promote_or_demote session_id=%s promoted=%s", session_id, len(promoted_ids))
        return PromotionResult(promoted_ids=promoted_ids)

    def add_observations(self, observations: list[NewObservation]) -> list[int]:
        if not observations:
            return []
        with self._session_factory() as db:
            concept_ids = frozenset(db.scalars(select(Concept.id)).all())
            validated: list[NewObservation] = []
            for obs in observations:
                validated.append(validate_new_observation(obs, concept_ids=concept_ids))
            now = _iso_now(self._clock)
            ids: list[int] = []
            for obs in validated:
                ts = obs.ts or now
                created_at = obs.created_at or now
                obs_user_id = self._observation_user_id(db, obs)
                row = Observation(
                    user_id=obs_user_id,
                    concept_id=obs.concept_id,
                    kind=obs.kind,
                    context=obs.context,
                    scaffold=obs.scaffold,
                    status=obs.status,
                    confidence=obs.confidence,
                    weight=obs.weight,
                    ts=ts,
                    created_at=created_at,
                    session_id=obs.session_id,
                    turn_id=obs.turn_id,
                    span_start=obs.span_start,
                    span_end=obs.span_end,
                    original_text=obs.original_text,
                    corrected_text=obs.corrected_text,
                    explanation=obs.explanation,
                    detail_json=_detail_to_json(obs.detail),
                    detector=obs.detector,
                    prompt_version=obs.prompt_version,
                    model_name=obs.model_name,
                )
                db.add(row)
                db.flush()
                ids.append(row.id)
            db.commit()
        _LOG.info("add_observations count=%s", len(ids))
        return ids

    def dispute(self, observation_id: int, reason: str, note: str | None) -> DisputeResult:
        validate_dispute_reason(reason)
        validate_dispute_note(note)
        now = _iso_now(self._clock)
        with self._session_factory() as db:
            obs = db.get(Observation, observation_id)
            if obs is None:
                raise NotFound(f"observation not found: {observation_id}")
            if self._user_id is not None and int(obs.user_id) != self._user_id:
                raise NotFound(f"observation not found: {observation_id}")
            if obs.status in ("disputed", "rejected"):
                raise Conflict("observation already disputed or rejected")
            from_status = obs.status or "suspected"
            dispute_row = Dispute(
                user_id=int(obs.user_id),
                observation_id=observation_id,
                reason=reason,
                note=note,
                ts=now,
            )
            db.add(dispute_row)
            db.flush()
            detail = _parse_detail_json(obs.detail_json)
            history = detail.get("history")
            if not isinstance(history, list):
                history = []
            history.append(
                {
                    "ts": now,
                    "from": from_status,
                    "to": "disputed",
                    "by": "owner",
                    "reason": reason,
                },
            )
            detail["history"] = history
            obs.status = "disputed"
            obs.detail_json = json.dumps(detail, separators=(",", ":"))
            db.commit()
            dispute_id = dispute_row.id
        _LOG.info(
            "dispute observation_id=%s dispute_id=%s reason=%s",
            observation_id,
            dispute_id,
            reason,
        )
        return DisputeResult(observation_id=observation_id, dispute_id=dispute_id)

    def list_facts(self) -> list[ProfileFactView]:
        with self._session_factory() as db:
            user_id = self._scoped_user_id(db)
            rows = db.scalars(
                select(ProfileFact)
                .where(ProfileFact.user_id == user_id, ProfileFact.deleted == 0)
                .order_by(ProfileFact.pinned.desc(), ProfileFact.updated_at.desc()),
            ).all()
            return [_fact_row_to_view(r) for r in rows]

    def add_fact(self, body: AddFactInput) -> ProfileFactView:
        key, value = normalize_fact_key_value(body.key, body.value)
        now = _iso_now(self._clock)
        with self._session_factory() as db:
            user_id = self._scoped_user_id(db)
            row = ProfileFact(
                user_id=user_id,
                key=key,
                value=value,
                pinned=1 if body.pinned else 0,
                source_turn_id=body.source_turn_id,
                confidence=body.confidence,
                deleted=0,
                updated_at=now,
            )
            db.add(row)
            db.commit()
            db.refresh(row)
            fact_id = row.id
        _LOG.info("add_fact id=%s pinned=%s", fact_id, body.pinned)
        return _fact_row_to_view(row)

    def update_fact(self, fact_id: int, body: UpdateFactInput) -> ProfileFactView:
        now = _iso_now(self._clock)
        with self._session_factory() as db:
            user_id = self._scoped_user_id(db)
            row = db.get(ProfileFact, fact_id)
            if row is None or row.deleted != 0 or int(row.user_id) != user_id:
                raise NotFound(f"profile fact not found: {fact_id}")
            key = row.key or ""
            value = row.value or ""
            if body.key is not None or body.value is not None:
                new_key = body.key if body.key is not None else key
                new_value = body.value if body.value is not None else value
                key, value = normalize_fact_key_value(new_key, new_value)
                row.key = key
                row.value = value
            if body.pinned is not None:
                row.pinned = 1 if body.pinned else 0
            row.updated_at = now
            db.commit()
            db.refresh(row)
        _LOG.info("update_fact id=%s", fact_id)
        return _fact_row_to_view(row)

    def delete_fact(self, fact_id: int) -> None:
        now = _iso_now(self._clock)
        with self._session_factory() as db:
            user_id = self._scoped_user_id(db)
            row = db.get(ProfileFact, fact_id)
            if row is None or row.deleted != 0 or int(row.user_id) != user_id:
                raise NotFound(f"profile fact not found: {fact_id}")
            row.deleted = 1
            row.value = None
            row.updated_at = now
            db.commit()
        _LOG.info("delete_fact id=%s", fact_id)

    def delete_session_evidence(self, db: Session, session_id: int) -> int:
        obs_ids = list(
            db.scalars(select(Observation.id).where(Observation.session_id == session_id)).all()
        )
        if obs_ids:
            db.execute(delete(Dispute).where(Dispute.observation_id.in_(obs_ids)))
        result = db.execute(delete(Observation).where(Observation.session_id == session_id))
        return int(result.rowcount or 0)

    def delete_all_personal(self, db: Session, user_id: int) -> None:
        db.execute(delete(Attempt).where(Attempt.practice_run_id.in_(
            select(PracticeRun.id).where(PracticeRun.user_id == user_id)
        )))
        db.execute(delete(PracticeRun).where(PracticeRun.user_id == user_id))
        db.execute(delete(Recommendation).where(Recommendation.user_id == user_id))
        db.execute(delete(MasteryHistory).where(MasteryHistory.user_id == user_id))
        db.execute(delete(MasteryState).where(MasteryState.user_id == user_id))
        db.execute(delete(Dispute).where(Dispute.user_id == user_id))
        db.execute(delete(Observation).where(Observation.user_id == user_id))
        db.execute(delete(ProfileFact).where(ProfileFact.user_id == user_id))
        db.execute(delete(LexiconEvent).where(LexiconEvent.user_id == user_id))
        db.execute(delete(LexiconItem).where(LexiconItem.user_id == user_id))
        db.execute(delete(ScenarioResult).where(ScenarioResult.user_id == user_id))
        db.execute(delete(TimedTalk).where(TimedTalk.user_id == user_id))
        db.execute(delete(WeeklySummary).where(WeeklySummary.user_id == user_id))

    def _ensure_user_scope(self, user_id: int) -> None:
        if self._user_id is not None and int(self._user_id) != int(user_id):
            raise NotFound(f"user not found: {user_id}")

    def rebuild_mastery(
        self,
        user_id: int,
        concept_ids: list[str] | None = None,
    ) -> list[MasteryChange]:
        self._ensure_user_scope(user_id)
        with self._session_factory() as db:
            clear_mastery_cache(db, user_id)
            db.commit()
        return self.recompute(user_id, concept_ids)

    def recompute(
        self,
        user_id: int,
        concept_ids: list[str] | None = None,
    ) -> list[MasteryChange]:
        self._ensure_user_scope(user_id)
        cfg = load_mastery_yaml()
        now = self._clock.now()
        now_iso = _iso_now(self._clock)
        changes: list[MasteryChange] = []
        targets = concept_ids
        with self._session_factory() as db:
            if targets is None:
                targets = confirmed_concept_ids(db, user_id)
            for cid in targets:
                fold, counting, concept_row = fold_for_concept(
                    db,
                    user_id=user_id,
                    concept_id=cid,
                    cfg=cfg,
                    now=now,
                )
                prev = db.get(MasteryState, {"user_id": user_id, "concept_id": cid})
                prev_state = prev.state if prev else None
                changed = apply_fold_result(
                    db,
                    user_id=user_id,
                    concept_id=cid,
                    concept=concept_row,
                    fold=fold,
                    counting=counting,
                    cfg=cfg,
                    now_iso=now_iso,
                    prev_state=prev.state if prev and prev.state else None,  # type: ignore[arg-type]
                )
                if changed:
                    changes.append(
                        MasteryChange(
                            concept_id=cid,
                            from_state=prev_state,
                            to_state=fold.state,
                            regressed=fold.regressed,
                        ),
                    )
            db.commit()
        _LOG.info(
            "recompute user_id=%s concepts=%s changes=%s",
            user_id,
            len(targets),
            len(changes),
        )
        return changes

    def mastery_map(self, user_id: int) -> list[ConceptState]:
        self._ensure_user_scope(user_id)
        with self._session_factory() as db:
            rows = db.execute(
                select(MasteryState, Concept)
                .join(Concept, Concept.id == MasteryState.concept_id)
                .where(MasteryState.user_id == user_id)
                .order_by(MasteryState.concept_id),
            ).all()
            out: list[ConceptState] = []
            for state_row, concept_row in rows:
                out.append(
                    ConceptState(
                        concept_id=str(state_row.concept_id),
                        title=concept_row.title,
                        state=str(state_row.state or "unassessed"),
                        regressed=bool(state_row.regressed),
                        p_mean=state_row.p_mean,
                        p_low=state_row.p_low,
                        n_eff=state_row.n_eff,
                        next_probe_due=state_row.next_probe_due,
                        updated_at=state_row.updated_at,
                    ),
                )
            return out

    def evidence(self, user_id: int, concept_id: str, *, limit: int = 50) -> EvidenceBundle:
        self._ensure_user_scope(user_id)
        with self._session_factory() as db:
            state_row = db.get(MasteryState, {"user_id": user_id, "concept_id": concept_id})
            concept_row = db.get(Concept, concept_id)
            state_view: ConceptState | None = None
            criteria: dict[str, Any] | None = None
            if state_row is not None:
                state_view = ConceptState(
                    concept_id=concept_id,
                    title=concept_row.title if concept_row else None,
                    state=str(state_row.state or "unassessed"),
                    regressed=bool(state_row.regressed),
                    p_mean=state_row.p_mean,
                    p_low=state_row.p_low,
                    n_eff=state_row.n_eff,
                    next_probe_due=state_row.next_probe_due,
                    updated_at=state_row.updated_at,
                )
                if state_row.criteria_json:
                    criteria = json.loads(state_row.criteria_json)
            obs_rows = db.scalars(
                select(Observation)
                .where(
                    Observation.user_id == user_id,
                    Observation.concept_id == concept_id,
                )
                .order_by(Observation.ts.desc())
                .limit(limit),
            ).all()
            observations = [
                EvidenceObservation(
                    id=int(o.id),
                    ts=o.ts,
                    kind=o.kind,
                    context=o.context,
                    scaffold=o.scaffold,
                    quote=o.original_text,
                    detail=_parse_detail_json(o.detail_json),
                )
                for o in obs_rows
            ]
            return EvidenceBundle(
                concept_id=concept_id,
                state=state_view,
                observations=observations,
                criteria=criteria,
            )

    def due_probes(self, user_id: int, now: datetime | None = None) -> list[ProbeDue]:
        from datetime import UTC

        self._ensure_user_scope(user_id)
        instant = now or self._clock.now()
        if instant.tzinfo is None:
            instant = instant.replace(tzinfo=UTC)
        now_iso = instant.isoformat().replace("+00:00", "Z")
        with self._session_factory() as db:
            rows = db.execute(
                select(MasteryState, Concept)
                .join(Concept, Concept.id == MasteryState.concept_id)
                .where(
                    MasteryState.user_id == user_id,
                    MasteryState.next_probe_due.is_not(None),
                    MasteryState.next_probe_due <= now_iso,
                )
                .order_by(MasteryState.next_probe_due),
            ).all()
            return [
                ProbeDue(
                    concept_id=str(st.concept_id),
                    title=concept.title,
                    next_probe_due=str(st.next_probe_due),
                    state=st.state,
                )
                for st, concept in rows
            ]

    def record_item_outcome(
        self,
        user_id: int,
        run_id: int,
        item: PracticeItemRef,
        final_rung: int,
        outcome: str,
        scaffold: str,
        card_version: int | str,
        quote: str | None,
        *,
        try_no: int = 1,
        response_text: str | None = None,
        observation_status: str = "confirmed",
        skip_observation: bool = False,
    ) -> int:
        self._ensure_user_scope(user_id)
        if final_rung not in (1, 2, 3):
            raise LearnerValidationError(f"invalid final_rung: {final_rung}")
        if outcome not in ("correct", "incorrect", "not_attempted"):
            raise LearnerValidationError(f"invalid outcome: {outcome}")
        if observation_status not in ("confirmed", "suspected"):
            raise LearnerValidationError(f"invalid observation_status: {observation_status}")

        kind: str
        detail_extra: dict[str, Any] = {
            "practice_run_id": run_id,
            "item_id": item.item_id,
            "card_version": card_version,
        }
        if final_rung == 1:
            kind = "correct_use"
            detail_extra["ladder_rung"] = 1
            credit = 1.0
        elif final_rung == 2:
            kind = "correct_use"
            detail_extra["ladder_rung"] = 2
            credit = 0.6
        else:
            kind = "error"
            detail_extra["ladder_rung"] = 3
            credit = 0.2

        now = _iso_now(self._clock)
        with self._session_factory() as db:
            run = db.get(PracticeRun, run_id)
            if run is None or int(run.user_id) != user_id:
                raise NotFound(f"practice run not found: {run_id}")
            concept_id = run.concept_id
            if not concept_id:
                raise LearnerValidationError("practice run missing concept_id")
            session_id = run.session_id

            attempt = Attempt(
                practice_run_id=run_id,
                item_id=item.item_id,
                ts=now,
                try_no=try_no,
                response_text=response_text or quote,
                outcome=outcome,
                ladder_rung=final_rung,
                credit=credit,
                final=1,
            )
            db.add(attempt)
            db.flush()
            detail_extra["attempt_id"] = attempt.id

            if skip_observation:
                db.commit()
                return 0

            obs_in = NewObservation(
                concept_id=str(concept_id),
                kind=kind,
                context="exercise",
                scaffold=scaffold,
                status=observation_status,
                confidence=1.0 if observation_status == "confirmed" else 0.5,
                weight=default_observation_weight("exercise", scaffold),
                session_id=session_id,
                original_text=quote,
                detail=ObservationDetail.model_validate(
                    {
                        **detail_extra,
                        "confirmed_by": (
                            ["practice_item"] if observation_status == "confirmed" else None
                        ),
                    },
                ),
                detector="practice.item",
            )
            concept_ids = frozenset(db.scalars(select(Concept.id)).all())
            validated = validate_new_observation(obs_in, concept_ids=concept_ids)
            obs_row = Observation(
                user_id=user_id,
                concept_id=validated.concept_id,
                kind=validated.kind,
                context=validated.context,
                scaffold=validated.scaffold,
                status=validated.status,
                confidence=validated.confidence,
                weight=validated.weight,
                ts=now,
                created_at=now,
                session_id=validated.session_id,
                original_text=validated.original_text,
                detail_json=_detail_to_json(validated.detail),
                detector=validated.detector,
            )
            db.add(obs_row)
            db.flush()
            obs_id = int(obs_row.id)
            attempt.observation_id = obs_id
            db.commit()
        _LOG.info(
            "record_item_outcome user_id=%s run_id=%s item_id=%s observation_id=%s",
            user_id,
            run_id,
            item.item_id,
            obs_id,
        )
        return obs_id

    def insert_detector_uses(
        self,
        user_id: int,
        session_id: int,
        uses: list[DetectorUseInput],
    ) -> list[int]:
        if not uses:
            return []
        self._ensure_user_scope(user_id)
        with self._session_factory() as db:
            session_row = db.get(SessionRow, session_id)
            if session_row is None or int(session_row.user_id) != user_id:
                raise NotFound(f"session not found: {session_id}")

        payload: list[NewObservation] = []
        for u in uses:
            detail: dict[str, Any] = {
                "opportunity_rule": u.opportunity_rule,
                "card_version": u.card_version,
                "span_agree": u.span_agree,
                "votes_unchanged": u.votes_unchanged,
            }
            if u.status == "confirmed":
                detail["confirmed_by"] = ["detector"]
            payload.append(
                NewObservation(
                    concept_id=u.concept_id,
                    kind="correct_use",
                    context=u.context,
                    scaffold=u.scaffold,
                    status=u.status,
                    confidence=u.confidence,
                    session_id=session_id,
                    turn_id=u.turn_id,
                    span_start=u.span_start,
                    span_end=u.span_end,
                    original_text=u.original_text,
                    detail=ObservationDetail.model_validate(detail),
                    detector="card.correct_use",
                ),
            )
        return self.add_observations(payload)

    def propose_lexicon(
        self,
        user_id: int,
        candidates: list[LexiconCandidate],
        *,
        session_id: int | None = None,
    ) -> list[int]:
        self._ensure_user_scope(user_id)
        now = _iso_now(self._clock)
        created_ids: list[int] = []
        with self._session_factory() as db:
            existing = {
                row.lemma: row
                for row in db.scalars(
                    select(LexiconItem).where(LexiconItem.user_id == user_id),
                ).all()
            }
            proposed_count = sum(
                1 for row in existing.values() if row.status == "proposed"
            )
            for cand in candidates:
                if proposed_count >= 8:
                    break
                lemma = cand.lemma.strip()
                if not lemma:
                    continue
                row = existing.get(lemma)
                if row is not None:
                    if row.status == "skipped" or int(row.skip_count) >= 3:
                        continue
                    continue
                item = LexiconItem(
                    user_id=user_id,
                    lemma=lemma,
                    status="proposed",
                    source=cand.source,
                    source_turn_id=cand.source_turn_id,
                    source_session_id=cand.source_session_id or session_id,
                    zipf=cand.zipf,
                    cefr_band=cand.cefr_band,
                    skip_count=0,
                    fsrs_reps=0,
                    created_at=now,
                )
                db.add(item)
                db.flush()
                db.add(
                    LexiconEvent(
                        user_id=user_id,
                        lexicon_item_id=int(item.id),
                        session_id=session_id or cand.source_session_id,
                        turn_id=cand.source_turn_id,
                        kind="proposed",
                        ts=now,
                    ),
                )
                existing[lemma] = item
                created_ids.append(int(item.id))
                proposed_count += 1
            db.commit()
        return created_ids

    def keep_lexicon(self, user_id: int, lexicon_item_id: int) -> LexiconItem:
        self._ensure_user_scope(user_id)
        now = _iso_now(self._clock)
        with self._session_factory() as db:
            row = db.get(LexiconItem, lexicon_item_id)
            if row is None or int(row.user_id) != user_id:
                raise NotFound(f"lexicon item not found: {lexicon_item_id}")
            if row.status != "proposed":
                raise Conflict("lexicon item is not proposed")
            card = new_card()
            _apply_vocab_card(row, card, now)
            row.status = "learning"
            db.add(
                LexiconEvent(
                    user_id=user_id,
                    lexicon_item_id=int(row.id),
                    kind="kept",
                    ts=now,
                ),
            )
            db.commit()
            db.refresh(row)
        return row

    def skip_lexicon(self, user_id: int, lexicon_item_id: int) -> LexiconItem:
        self._ensure_user_scope(user_id)
        now = _iso_now(self._clock)
        with self._session_factory() as db:
            row = db.get(LexiconItem, lexicon_item_id)
            if row is None or int(row.user_id) != user_id:
                raise NotFound(f"lexicon item not found: {lexicon_item_id}")
            if row.status != "proposed":
                raise Conflict("lexicon item is not proposed")
            row.skip_count = int(row.skip_count) + 1
            if int(row.skip_count) >= 3:
                row.status = "skipped"
            db.add(
                LexiconEvent(
                    user_id=user_id,
                    lexicon_item_id=int(row.id),
                    kind="skipped",
                    ts=now,
                    detail_json=json.dumps({"skip_count": row.skip_count}, separators=(",", ":")),
                ),
            )
            db.commit()
            db.refresh(row)
        return row

    def record_lexicon_review(
        self,
        user_id: int,
        lexicon_item_id: int,
        rating: VocabRating,
    ) -> LexiconItem:
        self._ensure_user_scope(user_id)
        now = _iso_now(self._clock)
        with self._session_factory() as db:
            row = db.get(LexiconItem, lexicon_item_id)
            if row is None or int(row.user_id) != user_id:
                raise NotFound(f"lexicon item not found: {lexicon_item_id}")
            if row.status not in ("learning", "used_unprompted", "established"):
                raise Conflict("lexicon item is not scheduled")
            card = _vocab_card_from_row(row)
            updated = review_card(card, rating)
            _apply_vocab_card(row, updated, now)
            row.fsrs_reps = int(row.fsrs_reps) + 1
            db.add(
                LexiconEvent(
                    user_id=user_id,
                    lexicon_item_id=int(row.id),
                    kind="review",
                    ts=now,
                    detail_json=json.dumps({"rating": rating.value}, separators=(",", ":")),
                ),
            )
            db.commit()
            db.refresh(row)
        return row

    def record_qualifying_use(
        self,
        user_id: int,
        lexicon_item_id: int,
        *,
        session_id: int | None = None,
        turn_id: int | None = None,
        ts: str | None = None,
    ) -> LexiconItem:
        self._ensure_user_scope(user_id)
        event_ts = ts or _iso_now(self._clock)
        with self._session_factory() as db:
            row = db.get(LexiconItem, lexicon_item_id)
            if row is None or int(row.user_id) != user_id:
                raise NotFound(f"lexicon item not found: {lexicon_item_id}")
            if row.status in ("proposed", "skipped"):
                return row
            db.add(
                LexiconEvent(
                    user_id=user_id,
                    lexicon_item_id=int(row.id),
                    session_id=session_id,
                    turn_id=turn_id,
                    kind="qualifying_use",
                    ts=event_ts,
                ),
            )
            if row.status == "learning":
                row.status = "used_unprompted"
            elif row.status == "used_unprompted":
                first_ts = db.scalars(
                    select(LexiconEvent.ts)
                    .where(
                        LexiconEvent.lexicon_item_id == int(row.id),
                        LexiconEvent.kind == "qualifying_use",
                    )
                    .order_by(LexiconEvent.ts)
                    .limit(1),
                ).first()
                if first_ts and _qualifying_use_establishes(first_ts, event_ts):
                    row.status = "established"
                    row.established_at = event_ts
            db.commit()
            db.refresh(row)
        return row

    def list_lexicon(
        self,
        user_id: int,
        *,
        status: str | None = None,
        source_session_id: int | None = None,
    ) -> list[LexiconItem]:
        self._ensure_user_scope(user_id)
        with self._session_factory() as db:
            stmt = select(LexiconItem).where(LexiconItem.user_id == user_id)
            if status is not None:
                stmt = stmt.where(LexiconItem.status == status)
            if source_session_id is not None:
                stmt = stmt.where(LexiconItem.source_session_id == source_session_id)
            stmt = stmt.order_by(LexiconItem.id)
            return list(db.scalars(stmt).all())

    def due_lexicon(self, user_id: int, now: datetime | None = None) -> list[LexiconItem]:
        self._ensure_user_scope(user_id)
        instant = now or self._clock.now()
        if instant.tzinfo is None:
            instant = instant.replace(tzinfo=UTC)
        now_iso = instant.isoformat().replace("+00:00", "Z")
        with self._session_factory() as db:
            return list(
                db.scalars(
                    select(LexiconItem)
                    .where(
                        LexiconItem.user_id == user_id,
                        LexiconItem.status.in_(("learning", "used_unprompted", "established")),
                        LexiconItem.fsrs_due.is_not(None),
                        LexiconItem.fsrs_due <= now_iso,
                    )
                    .order_by(LexiconItem.fsrs_due),
                ).all(),
            )

    def list_scenario_results(self, user_id: int, session_id: int) -> list[ScenarioResult]:
        self._ensure_user_scope(user_id)
        with self._session_factory() as db:
            session_row = db.get(SessionRow, session_id)
            if session_row is None or int(session_row.user_id) != user_id:
                raise NotFound(f"session not found: {session_id}")
            return list(
                db.scalars(
                    select(ScenarioResult)
                    .where(
                        ScenarioResult.user_id == user_id,
                        ScenarioResult.session_id == session_id,
                    )
                    .order_by(ScenarioResult.id.asc()),
                ).all(),
            )

    def replace_scenario_results(
        self,
        user_id: int,
        session_id: int,
        scenario_id: str,
        rows: list[ScenarioResultInput],
    ) -> None:
        self._ensure_user_scope(user_id)
        with self._session_factory() as db:
            session_row = db.get(SessionRow, session_id)
            if session_row is None or int(session_row.user_id) != user_id:
                raise NotFound(f"session not found: {session_id}")
            db.execute(
                delete(ScenarioResult).where(
                    ScenarioResult.user_id == user_id,
                    ScenarioResult.session_id == session_id,
                ),
            )
            for r in rows:
                db.add(
                    ScenarioResult(
                        user_id=user_id,
                        session_id=session_id,
                        scenario_id=scenario_id,
                        goal_id=r.goal_id,
                        met=r.met,
                        quote=r.quote,
                    ),
                )
            db.commit()

    def upsert_timed_talk(
        self,
        user_id: int,
        session_id: int,
        row: TimedTalkInput,
    ) -> TimedTalk:
        self._ensure_user_scope(user_id)
        now = _iso_now(self._clock)
        with self._session_factory() as db:
            session_row = db.get(SessionRow, session_id)
            if session_row is None or int(session_row.user_id) != user_id:
                raise NotFound(f"session not found: {session_id}")
            existing = db.scalars(
                select(TimedTalk).where(TimedTalk.session_id == session_id),
            ).first()
            if existing is not None:
                talk = existing
                talk.prompt_id = row.prompt_id
                talk.target_s = row.target_s
                talk.word_count = row.word_count
                talk.fillers_per_100 = row.fillers_per_100
                talk.markers_json = row.markers_json
                talk.retell_of_session_id = row.retell_of_session_id
            else:
                talk = TimedTalk(
                    user_id=user_id,
                    session_id=session_id,
                    prompt_id=row.prompt_id,
                    target_s=row.target_s,
                    word_count=row.word_count,
                    fillers_per_100=row.fillers_per_100,
                    markers_json=row.markers_json,
                    retell_of_session_id=row.retell_of_session_id,
                    created_at=now,
                )
                db.add(talk)
            db.commit()
            db.refresh(talk)
        return talk

    def get_timed_talk(self, user_id: int, session_id: int) -> TimedTalkView | None:
        self._ensure_user_scope(user_id)
        with self._session_factory() as db:
            session_row = db.get(SessionRow, session_id)
            if session_row is None or int(session_row.user_id) != user_id:
                return None
            talk = db.scalars(
                select(TimedTalk).where(TimedTalk.session_id == session_id),
            ).first()
            if talk is None:
                return None
            return TimedTalkView(
                session_id=int(talk.session_id),
                prompt_id=str(talk.prompt_id),
                target_s=int(talk.target_s),
                word_count=talk.word_count,
                fillers_per_100=talk.fillers_per_100,
                markers_json=talk.markers_json,
                retell_of_session_id=talk.retell_of_session_id,
            )

    def find_retell_session_id(
        self,
        user_id: int,
        original_session_id: int,
    ) -> int | None:
        self._ensure_user_scope(user_id)
        with self._session_factory() as db:
            row = db.scalars(
                select(TimedTalk).where(
                    TimedTalk.user_id == user_id,
                    TimedTalk.retell_of_session_id == original_session_id,
                ),
            ).first()
            if row is None:
                return None
            return int(row.session_id)

    def upsert_weekly_summary(
        self,
        user_id: int,
        week_start: str,
        facts: dict[str, Any],
        prose: str | None,
        prose_source: Literal["llm", "template"] | None,
    ) -> WeeklySummary:
        self._ensure_user_scope(user_id)
        facts_json = json.dumps(facts, separators=(",", ":"))
        with self._session_factory() as db:
            row = db.scalars(
                select(WeeklySummary).where(
                    WeeklySummary.user_id == user_id,
                    WeeklySummary.week_start == week_start,
                ),
            ).first()
            if row is None:
                row = WeeklySummary(
                    user_id=user_id,
                    week_start=week_start,
                    facts_json=facts_json,
                    prose=prose,
                    prose_source=prose_source,
                )
                db.add(row)
            else:
                row.facts_json = facts_json
                row.prose = prose
                row.prose_source = prose_source
            db.commit()
            db.refresh(row)
        return row


def _dt_to_iso(value: datetime | None) -> str | None:
    if value is None:
        return None
    return value.astimezone(UTC).isoformat().replace("+00:00", "Z")


def _iso_to_dt(value: str | None) -> datetime | None:
    if not value:
        return None
    parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
    if parsed.tzinfo is None:
        parsed = parsed.replace(tzinfo=UTC)
    return parsed


def _vocab_card_from_row(row: LexiconItem) -> VocabCard:
    return VocabCard(
        due=_iso_to_dt(row.fsrs_due),
        stability=row.fsrs_stability,
        difficulty=row.fsrs_difficulty,
        state=row.fsrs_state,
        last_review=_iso_to_dt(row.last_review),
    )


def _apply_vocab_card(row: LexiconItem, card: VocabCard, now_iso: str) -> None:
    row.fsrs_due = _dt_to_iso(card.due)
    row.fsrs_stability = card.stability
    row.fsrs_difficulty = card.difficulty
    row.fsrs_state = card.state
    row.last_review = _dt_to_iso(card.last_review) or now_iso


def _qualifying_use_establishes(first_ts: str, current_ts: str) -> bool:
    first = _iso_to_dt(first_ts)
    current = _iso_to_dt(current_ts)
    if first is None or current is None:
        return False
    if first.date() == current.date():
        return False
    gap_days = (current.date() - first.date()).days
    return gap_days >= 7


def _edit_key_from_parts(
    *,
    turn_id: int,
    sent_idx: int,
    original: str,
    replacement: str,
    op: str,
) -> tuple[int, int, str, str, str]:
    return (turn_id, sent_idx, original, replacement, op)


def _gec_edit_for_finding(
    finding: dict[str, Any],
    stage5_edits: list[dict[str, Any]],
    sentence_edits: list[dict[str, Any]],
) -> DiffEdit | None:
    key = _edit_key_from_parts(
        turn_id=int(finding["turn_id"]),
        sent_idx=int(finding["sent_idx"]),
        original=str(finding["original"]),
        replacement=str(finding["replacement"]),
        op=str(finding["op"]),
    )

    def _match_stage5(ed: dict[str, Any]) -> bool:
        ek = _edit_key_from_parts(
            turn_id=int(ed["turn_id"]),
            sent_idx=int(ed["sent_idx"]),
            original=str(ed["original"]),
            replacement=str(ed["replacement"]),
            op=str(ed["op"]),
        )
        return ek == key

    def _match_sentence(ed: dict[str, Any]) -> bool:
        return (
            str(ed.get("original")) == key[2]
            and str(ed.get("replacement")) == key[3]
            and str(ed.get("op")) == key[4]
        )

    for ed in stage5_edits:
        if not _match_stage5(ed):
            continue
        return DiffEdit(
            start=int(ed["start"]),
            end=int(ed["end"]),
            original=str(ed["original"]),
            replacement=str(ed["replacement"]),
            op=ed["op"],  # type: ignore[arg-type]
        )
    for ed in sentence_edits:
        if not _match_sentence(ed):
            continue
        return DiffEdit(
            start=int(ed["start"]),
            end=int(ed["end"]),
            original=str(ed["original"]),
            replacement=str(ed["replacement"]),
            op=ed["op"],  # type: ignore[arg-type]
        )
    return None


def _fact_row_to_view(row: ProfileFact) -> ProfileFactView:
    return ProfileFactView(
        id=row.id,
        key=row.key or "",
        value=row.value or "",
        pinned=bool(row.pinned),
        source_turn_id=row.source_turn_id,
        confidence=row.confidence if row.confidence is not None else 1.0,
        updated_at=row.updated_at or "",
    )
