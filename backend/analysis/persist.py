"""Stage 10: persist GEC findings and detector correct_use observations."""

from __future__ import annotations

import json
import logging
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session, sessionmaker

from backend.analysis.correct_use import (
    DETECTOR_CORRECT_USE,
    P2_CARD_IDS,
    build_detector_uses_for_sentence,
    default_card_version,
    nudge_scaffold_for_turn,
    tokens_for_turn_verbatim,
)
from backend.analysis.vocab import (
    both_asr_contain_lemma,
    first_lemma_token_span,
    token_span_overlaps_confirmed_finding,
)
from backend.core.config import GrammarSettings
from backend.learner.schemas import LexiconCandidate, TimedTalkInput
from backend.learner.service import LearnerService
from backend.storage.models import LexiconEvent, LexiconItem, Observation, Turn
from backend.storage.models import Session as SessionRow

_LOG = logging.getLogger(__name__)

_DETECTOR = "gec.corrector_vote"


def _distinct_session_concept_ids(
    session_factory: sessionmaker[Session],
    session_id: int,
) -> list[str]:
    with session_factory() as db:
        rows = db.scalars(
            select(Observation.concept_id)
            .where(
                Observation.session_id == session_id,
                Observation.concept_id.is_not(None),
            )
            .distinct()
        ).all()
    return sorted({str(r) for r in rows if r})


def _recompute_session_mastery(
    *,
    learner: LearnerService,
    user_id: int,
    session_factory: sessionmaker[Session],
    session_id: int,
) -> int:
    concept_ids = _distinct_session_concept_ids(session_factory, session_id)
    if not concept_ids:
        return 0
    changes = learner.recompute(user_id, concept_ids)
    return len(changes)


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


def _load_session_meta(
    session_factory: sessionmaker[Session],
    session_id: int,
) -> tuple[str | None, list[dict[str, Any]], int | None]:
    with session_factory() as db:
        sess = db.get(SessionRow, session_id)
        if sess is None:
            return None, [], None
        mode = sess.mode
        nudges: list[dict[str, Any]] = []
        if sess.plan_json:
            try:
                plan = json.loads(sess.plan_json)
                raw = plan.get("nudges")
                if isinstance(raw, list):
                    nudges = [x for x in raw if isinstance(x, dict)]
            except json.JSONDecodeError:
                pass
        return mode, nudges, int(sess.user_id)


def _verbatim_by_turn(
    session_factory: sessionmaker[Session],
    turn_ids: list[int],
) -> dict[int, str]:
    out: dict[int, str] = {}
    if not turn_ids:
        return out
    with session_factory() as db:
        for tid in turn_ids:
            turn = db.get(Turn, tid)
            if turn is not None and turn.text_verbatim:
                out[tid] = turn.text_verbatim
    return out


def _scaffold_context_for_finding(
    *,
    turn_idx: int,
    concept_id: str,
    nudges: list[dict[str, Any]],
    session_mode: str | None,
    default_context: str,
) -> tuple[str, str]:
    nudged = nudge_scaffold_for_turn(
        turn_idx=turn_idx,
        concept_id=concept_id,
        nudges=nudges,
        session_mode=session_mode,
    )
    if nudged is not None:
        return nudged
    return "S0", default_context


def _apply_nudge_scaffold(
    findings: list[dict[str, Any]],
    *,
    turn_by_id: dict[int, dict[str, Any]],
    nudges: list[dict[str, Any]],
    session_mode: str | None,
    default_context: str,
) -> list[dict[str, Any]]:
    out: list[dict[str, Any]] = []
    for f in findings:
        row = dict(f)
        turn = turn_by_id.get(int(f["turn_id"]), {})
        idx = int(turn.get("idx", -1))
        scaffold, ctx = _scaffold_context_for_finding(
            turn_idx=idx,
            concept_id=str(f["concept_id"]),
            nudges=nudges,
            session_mode=session_mode,
            default_context=default_context,
        )
        row["scaffold"] = scaffold
        row["context"] = ctx
        out.append(row)
    return out


def _collect_detector_uses(
    *,
    stage4: dict[str, Any],
    stage6: dict[str, Any],
    turn_by_id: dict[int, dict[str, Any]],
    verbatim_by_turn: dict[int, str],
    nudges: list[dict[str, Any]],
    session_mode: str | None,
    default_context: str,
    n_required: int,
) -> list:
    from backend.learner.schemas import DetectorUseInput

    if not turn_by_id:
        return []

    findings = list(stage6.get("findings") or [])
    sentences_by_key = {
        (int(s["turn_id"]), int(s["sent_idx"])): s for s in (stage4.get("sentences") or [])
    }
    uses: list[DetectorUseInput] = []
    for key, sent in sentences_by_key.items():
        if sent.get("skip_reason"):
            continue
        turn_id = int(sent["turn_id"])
        turn = turn_by_id.get(turn_id)
        if turn is None:
            continue
        n_valid = int(sent.get("n_valid_samples") or 0)
        if n_valid < n_required:
            continue
        display_tokens = list(turn.get("stage1_tokens") or [])
        verbatim_tokens = tokens_for_turn_verbatim(verbatim_by_turn.get(turn_id))
        sentence = str(sent["text"])
        raw_sample_edits = sent.get("sample_edits")
        sample_edits: list[list[dict[str, Any]]] | None = None
        if isinstance(raw_sample_edits, list):
            sample_edits = raw_sample_edits
        sent_offset = int(sent.get("sent_token_offset") or 0)
        turn_idx = int(turn.get("idx", -1))
        for concept_id in P2_CARD_IDS:
            nudged = nudge_scaffold_for_turn(
                turn_idx=turn_idx,
                concept_id=concept_id,
                nudges=nudges,
                session_mode=session_mode,
            )
            if nudged is not None:
                scaffold, ctx = nudged
            else:
                scaffold, ctx = "S0", default_context
            use = build_detector_uses_for_sentence(
                concept_id=concept_id,
                sentence=sentence,
                turn_id=turn_id,
                sent_idx=int(key[1]),
                sample_edits=sample_edits,
                n_valid_samples=n_valid,
                n_required=n_required,
                findings=findings,
                turn_display_tokens=display_tokens,
                turn_verbatim_tokens=verbatim_tokens,
                sent_token_offset=sent_offset,
                scaffold=scaffold,
                context=ctx,
                card_version=default_card_version(concept_id),
            )
            if use is not None:
                uses.append(use)
    return uses


def _learner_turn_conversation_s0(
    *,
    turn_idx: int,
    nudges: list[dict[str, Any]],
    session_mode: str | None,
) -> bool:
    if session_mode != "conversation":
        return False
    for entry in nudges:
        if not isinstance(entry, dict):
            continue
        coach_idx = entry.get("coach_idx")
        if not isinstance(coach_idx, int) or turn_idx != coach_idx + 1:
            continue
        if entry.get("concept_id"):
            return bool(entry.get("due", False))
    return True


def _turn_blocked_for_lexicon_nudge(
    *,
    turn_idx: int,
    lexicon_item_id: int,
    nudges: list[dict[str, Any]],
) -> bool:
    for entry in nudges:
        if not isinstance(entry, dict):
            continue
        if int(entry.get("lexicon_item_id") or -1) != lexicon_item_id:
            continue
        coach_idx = entry.get("coach_idx")
        if isinstance(coach_idx, int) and turn_idx == coach_idx + 1:
            return True
    return False


def _record_qualifying_lexicon_uses(
    *,
    session_factory: sessionmaker[Session],
    learner: LearnerService,
    session_id: int,
    user_id: int,
    stage6: dict[str, Any],
    nudges: list[dict[str, Any]],
    session_mode: str | None,
) -> int:
    if session_mode != "conversation":
        return 0
    findings = [
        f
        for f in (stage6.get("findings") or [])
        if isinstance(f, dict) and f.get("tier") == "confirmed"
    ]
    recorded = 0
    with session_factory() as db:
        existing = {
            (int(e.turn_id), int(e.lexicon_item_id))
            for e in db.scalars(
                select(LexiconEvent).where(
                    LexiconEvent.session_id == session_id,
                    LexiconEvent.kind == "qualifying_use",
                ),
            ).all()
            if e.turn_id is not None and e.lexicon_item_id is not None
        }
        items = db.scalars(
            select(LexiconItem).where(
                LexiconItem.user_id == user_id,
                LexiconItem.status.in_(("learning", "used_unprompted", "established")),
            ),
        ).all()
        turns = db.scalars(
            select(Turn)
            .where(Turn.session_id == session_id, Turn.speaker == "learner")
            .order_by(Turn.idx.asc()),
        ).all()
        for turn in turns:
            display = turn.text_display or ""
            verbatim = turn.text_verbatim or ""
            if not display or not verbatim:
                continue
            turn_idx = int(turn.idx)
            if not _learner_turn_conversation_s0(
                turn_idx=turn_idx,
                nudges=nudges,
                session_mode=session_mode,
            ):
                continue
            turn_id = int(turn.id)
            for item in items:
                item_id = int(item.id)
                if (turn_id, item_id) in existing:
                    continue
                lemma = str(item.lemma)
                if _turn_blocked_for_lexicon_nudge(
                    turn_idx=turn_idx,
                    lexicon_item_id=item_id,
                    nudges=nudges,
                ):
                    continue
                if not both_asr_contain_lemma(display, verbatim, lemma):
                    continue
                span = first_lemma_token_span(display, lemma)
                if span is None:
                    continue
                if token_span_overlaps_confirmed_finding(
                    turn_id=turn_id,
                    span_start=span[0],
                    span_end=span[1],
                    findings=findings,
                ):
                    continue
                learner.record_qualifying_use(
                    user_id,
                    item_id,
                    session_id=session_id,
                    turn_id=turn_id,
                )
                existing.add((turn_id, item_id))
                recorded += 1
    return recorded


def _lexicon_candidates_from_stage8(
    stage8: dict[str, Any],
    *,
    session_id: int,
) -> list[LexiconCandidate]:
    raw = stage8.get("candidates")
    if not isinstance(raw, list):
        return []
    out: list[LexiconCandidate] = []
    for row in raw:
        if not isinstance(row, dict):
            continue
        lemma = str(row.get("lemma") or "").strip()
        source = row.get("source")
        if not lemma or source not in ("gap", "above_level"):
            continue
        turn_raw = row.get("turn_id")
        turn_id = int(turn_raw) if turn_raw is not None else None
        out.append(
            LexiconCandidate(
                lemma=lemma,
                source=source,
                source_turn_id=turn_id,
                source_session_id=session_id,
                zipf=row.get("zipf"),
                cefr_band=row.get("cefr_band"),
            ),
        )
    return out


def _propose_lexicon_from_stage8(
    *,
    learner: LearnerService,
    session_factory: sessionmaker[Session],
    session_id: int,
    stage8: dict[str, Any] | None,
) -> int:
    if not stage8:
        return 0
    _mode, _nudges, user_id = _load_session_meta(session_factory, session_id)
    if user_id is None:
        return 0
    candidates = _lexicon_candidates_from_stage8(stage8, session_id=session_id)
    if not candidates:
        return 0
    return len(learner.propose_lexicon(user_id, candidates, session_id=session_id))


def _upsert_timed_talk_metrics(
    *,
    learner: LearnerService,
    user_id: int,
    session_id: int,
    stage7: dict[str, Any],
    stage8: dict[str, Any] | None,
) -> None:
    existing = learner.get_timed_talk(user_id, session_id)
    if existing is None:
        return
    metrics = stage7.get("metrics") or {}
    word_count = int(metrics.get("words") or 0)
    raw_fillers = metrics.get("fillers_per_100w")
    fillers_per_100 = float(raw_fillers) if raw_fillers is not None else None
    markers = (stage8 or {}).get("markers")
    markers_json = (
        json.dumps(markers, separators=(",", ":")) if markers is not None else None
    )
    target_s = existing.target_s
    if target_s not in (60, 90, 120):
        target_s = 90
    learner.upsert_timed_talk(
        user_id,
        session_id,
        TimedTalkInput(
            prompt_id=existing.prompt_id,
            target_s=target_s,  # type: ignore[arg-type]
            retell_of_session_id=existing.retell_of_session_id,
            word_count=word_count,
            fillers_per_100=fillers_per_100,
            markers_json=markers_json,
        ),
    )


def run_persist_stage(
    *,
    session_factory: sessionmaker[Session],
    learner: LearnerService,
    session_id: int,
    stage4: dict[str, Any],
    stage5: dict[str, Any],
    stage6: dict[str, Any],
    stage8: dict[str, Any] | None = None,
    stage7: dict[str, Any] | None = None,
    grammar: GrammarSettings,
    gmap_version: str,
) -> dict[str, Any]:
    stage7 = stage7 or {}
    session_mode, nudges, user_id = _load_session_meta(session_factory, session_id)
    if user_id is not None:
        _upsert_timed_talk_metrics(
            learner=learner,
            user_id=user_id,
            session_id=session_id,
            stage7=stage7,
            stage8=stage8,
        )

    existing_gec = learner.session_observation_ids(session_id, _DETECTOR)
    existing_cu = learner.session_observation_ids(session_id, DETECTOR_CORRECT_USE)
    if existing_gec and existing_cu:
        promo = learner.promote_or_demote(session_id)
        confirmed, suspected = _status_counts(session_factory, session_id)
        all_ids = list(existing_gec) + list(existing_cu)
        lexicon_proposed = _propose_lexicon_from_stage8(
            learner=learner,
            session_factory=session_factory,
            session_id=session_id,
            stage8=stage8,
        )
        lexicon_qualifying = 0
        if user_id is not None:
            lexicon_qualifying = _record_qualifying_lexicon_uses(
                session_factory=session_factory,
                learner=learner,
                session_id=session_id,
                user_id=user_id,
                stage6=stage6,
                nudges=nudges,
                session_mode=session_mode,
            )
        mastery_changes = 0
        if user_id is not None:
            mastery_changes = _recompute_session_mastery(
                learner=learner,
                user_id=user_id,
                session_factory=session_factory,
                session_id=session_id,
            )
        return {
            "observation_ids": all_ids,
            "inserted": False,
            "confirmed": confirmed,
            "suspected": suspected,
            "promoted_ids": list(promo.promoted_ids),
            "lexicon_proposed": lexicon_proposed,
            "lexicon_qualifying": lexicon_qualifying,
            "mastery_changes": mastery_changes,
        }
    default_context = _context_for_mode(session_mode)

    turn_by_id = {int(t["turn_id"]): t for t in (stage4.get("turns") or [])}
    sentences_by_key = {
        (int(s["turn_id"]), int(s["sent_idx"])): s for s in (stage4.get("sentences") or [])
    }
    findings = list(stage6.get("findings") or [])
    findings = _apply_nudge_scaffold(
        findings,
        turn_by_id=turn_by_id,
        nudges=nudges,
        session_mode=session_mode,
        default_context=default_context,
    )

    inserted_gec = False
    inserted_ids: list[int] = []
    if findings and not existing_gec:
        inserted_ids = learner.insert_gec_findings(
            session_id=session_id,
            context=default_context,
            findings=findings,
            sentences_by_key=sentences_by_key,
            stage5_edits=list(stage5.get("edits") or []),
            prompt_version=str(stage4.get("prompt_version") or "") or None,
            model_name=str(stage4.get("model") or "") or None,
            n_samples=len(grammar.seeds),
            gmap_version=gmap_version,
            detector=_DETECTOR,
        )
        inserted_gec = bool(inserted_ids)

    cu_ids: list[int] = []
    if not existing_cu and user_id is not None:
        turn_ids = list(turn_by_id.keys())
        verbatim_by_turn = _verbatim_by_turn(session_factory, turn_ids)
        uses = _collect_detector_uses(
            stage4=stage4,
            stage6=stage6,
            turn_by_id=turn_by_id,
            verbatim_by_turn=verbatim_by_turn,
            nudges=nudges,
            session_mode=session_mode,
            default_context=default_context,
            n_required=len(grammar.seeds),
        )
        if uses:
            cu_ids = learner.insert_detector_uses(user_id, session_id, uses)

    promo = learner.promote_or_demote(session_id)
    lexicon_proposed = _propose_lexicon_from_stage8(
        learner=learner,
        session_factory=session_factory,
        session_id=session_id,
        stage8=stage8,
    )
    lexicon_qualifying = 0
    if user_id is not None:
        lexicon_qualifying = _record_qualifying_lexicon_uses(
            session_factory=session_factory,
            learner=learner,
            session_id=session_id,
            user_id=user_id,
            stage6=stage6,
            nudges=nudges,
            session_mode=session_mode,
        )
    gec_ids = inserted_ids or list(existing_gec) or learner.session_observation_ids(
        session_id, _DETECTOR
    )
    all_cu = cu_ids or list(existing_cu)
    obs_ids = list(gec_ids) + list(all_cu)
    confirmed, suspected = _status_counts(session_factory, session_id)

    mastery_changes = 0
    if user_id is not None:
        mastery_changes = _recompute_session_mastery(
            learner=learner,
            user_id=user_id,
            session_factory=session_factory,
            session_id=session_id,
        )

    _LOG.info(
        "analyze stage 10 session_id=%s gec_inserted=%s cu_inserted=%s "
        "obs_count=%s promoted=%s mastery_changes=%s",
        session_id,
        inserted_gec,
        bool(cu_ids),
        len(obs_ids),
        len(promo.promoted_ids),
        mastery_changes,
    )
    return {
        "observation_ids": obs_ids,
        "inserted": inserted_gec or bool(cu_ids),
        "confirmed": confirmed,
        "suspected": suspected,
        "promoted_ids": list(promo.promoted_ids),
        "lexicon_proposed": lexicon_proposed,
        "lexicon_qualifying": lexicon_qualifying,
        "mastery_changes": mastery_changes,
    }