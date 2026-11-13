from __future__ import annotations

import json
import logging
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session, sessionmaker

from backend.app.core.clock import Clock
from backend.app.core.errors import Conflict, NotFound
from backend.app.learner.schemas import (
    AddFactInput,
    DisputeResult,
    NewObservation,
    ObservationDetail,
    ProfileFactView,
    UpdateFactInput,
    normalize_fact_key_value,
    validate_dispute_note,
    validate_dispute_reason,
    validate_new_observation,
)
from backend.app.storage.models import Concept, Dispute, Observation, ProfileFact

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
    ) -> None:
        self._session_factory = session_factory
        self._clock = clock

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
                row = Observation(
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
            if obs.status in ("disputed", "rejected"):
                raise Conflict("observation already disputed or rejected")
            from_status = obs.status or "suspected"
            dispute_row = Dispute(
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
            rows = db.scalars(
                select(ProfileFact)
                .where(ProfileFact.deleted == 0)
                .order_by(ProfileFact.pinned.desc(), ProfileFact.updated_at.desc()),
            ).all()
            return [_fact_row_to_view(r) for r in rows]

    def add_fact(self, body: AddFactInput) -> ProfileFactView:
        key, value = normalize_fact_key_value(body.key, body.value)
        now = _iso_now(self._clock)
        with self._session_factory() as db:
            row = ProfileFact(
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
            row = db.get(ProfileFact, fact_id)
            if row is None or row.deleted != 0:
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
            row = db.get(ProfileFact, fact_id)
            if row is None or row.deleted != 0:
                raise NotFound(f"profile fact not found: {fact_id}")
            row.deleted = 1
            row.value = None
            row.updated_at = now
            db.commit()
        _LOG.info("delete_fact id=%s", fact_id)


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
