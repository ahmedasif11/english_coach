from __future__ import annotations

import json
import logging
from typing import Any

from sqlalchemy import delete, select
from sqlalchemy.orm import Session, sessionmaker

from backend.analysis.gec_diff import DiffEdit, apply_diff_edits
from backend.core.clock import Clock
from backend.core.errors import Conflict, NotFound
from backend.learner.schemas import (
    AddFactInput,
    DisputeResult,
    NewObservation,
    ObservationDetail,
    ProfileFactView,
    PromotionResult,
    UpdateFactInput,
    normalize_fact_key_value,
    validate_dispute_note,
    validate_dispute_reason,
    validate_new_observation,
)
from backend.storage.models import Concept, Dispute, Observation, ProfileFact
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
            payload.append(
                NewObservation(
                    concept_id=str(f["concept_id"]),
                    kind="error",
                    context=context,
                    scaffold="S0",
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
        db.execute(delete(Dispute).where(Dispute.user_id == user_id))
        db.execute(delete(Observation).where(Observation.user_id == user_id))
        db.execute(delete(ProfileFact).where(ProfileFact.user_id == user_id))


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
