"""Stage 10: persist GEC findings as learner observations."""

from __future__ import annotations

import logging
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session, sessionmaker

from backend.app.core.config import GrammarSettings
from backend.app.learner.service import LearnerService
from backend.app.storage.models import Observation
from backend.app.storage.models import Session as SessionRow

_LOG = logging.getLogger(__name__)

_DETECTOR = "gec.corrector_vote"


def _context_for_mode(mode: str | None) -> str:
    if mode == "baseline":
        return "baseline"
    return "conversation"


def _status_counts(session_factory: sessionmaker[Session], session_id: int) -> tuple[int, int]:
    with session_factory() as db:
        obs_rows = db.scalars(
            select(Observation).where(
                Observation.session_id == session_id,
                Observation.detector == _DETECTOR,
            )
        ).all()
        confirmed = sum(1 for o in obs_rows if o.status == "confirmed")
        suspected = sum(1 for o in obs_rows if o.status == "suspected")
        return confirmed, suspected


def run_persist_stage(
    *,
    session_factory: sessionmaker[Session],
    learner: LearnerService,
    session_id: int,
    stage4: dict[str, Any],
    stage5: dict[str, Any],
    stage6: dict[str, Any],
    grammar: GrammarSettings,
    gmap_version: str,
) -> dict[str, Any]:
    existing = learner.session_observation_ids(session_id, _DETECTOR)
    if existing:
        promo = learner.promote_or_demote(session_id)
        confirmed, suspected = _status_counts(session_factory, session_id)
        return {
            "observation_ids": existing,
            "inserted": False,
            "confirmed": confirmed,
            "suspected": suspected,
            "promoted_ids": list(promo.promoted_ids),
        }

    with session_factory() as db:
        sess = db.get(SessionRow, session_id)
        mode = sess.mode if sess else None
    context = _context_for_mode(mode)

    sentences_by_key = {
        (int(s["turn_id"]), int(s["sent_idx"])): s for s in (stage4.get("sentences") or [])
    }
    findings = list(stage6.get("findings") or [])

    inserted = False
    inserted_ids: list[int] = []
    if findings:
        inserted_ids = learner.insert_gec_findings(
            session_id=session_id,
            context=context,
            findings=findings,
            sentences_by_key=sentences_by_key,
            stage5_edits=list(stage5.get("edits") or []),
            prompt_version=str(stage4.get("prompt_version") or "") or None,
            model_name=str(stage4.get("model") or "") or None,
            n_samples=len(grammar.seeds),
            gmap_version=gmap_version,
            detector=_DETECTOR,
        )
        inserted = bool(inserted_ids)

    promo = learner.promote_or_demote(session_id)
    obs_ids = inserted_ids or learner.session_observation_ids(session_id, _DETECTOR)
    confirmed, suspected = _status_counts(session_factory, session_id)

    _LOG.info(
        "analyze stage 10 session_id=%s inserted=%s obs_count=%s promoted=%s",
        session_id,
        inserted,
        len(obs_ids),
        len(promo.promoted_ids),
    )
    return {
        "observation_ids": obs_ids,
        "inserted": inserted,
        "confirmed": confirmed,
        "suspected": suspected,
        "promoted_ids": list(promo.promoted_ids),
    }
