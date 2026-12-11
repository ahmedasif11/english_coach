from __future__ import annotations

import json
import logging
import shutil
import zipfile
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session, sessionmaker

from backend.storage.models import (
    Dispute,
    LexiconEvent,
    LexiconItem,
    Observation,
    Profile,
    ProfileFact,
    Review,
    ScenarioResult,
    TimedTalk,
    Turn,
    WeeklySummary,
)
from backend.storage.models import Session as SessionRow  # noqa: N811

_LOG = logging.getLogger(__name__)

_EXPORT_FORMAT = "english_coach.export.v1"
_JSON_SUFFIXES = ("_json",)
_SESSION_JSON_COLS = ("plan_json", "brief_json", "metrics_json", "model_info_json")
_PROFILE_JSON_COLS = ("goals_json", "interests_json", "settings_json")
_TURN_JSON_COLS = ("words_json", "asr_info_json", "latency_json")


def _parse_json_field(raw: str | None) -> Any:
    if not raw:
        return None
    return json.loads(raw)


def _row_export_dict(row: object, *, json_cols: tuple[str, ...] = ()) -> dict[str, Any]:
    out: dict[str, Any] = {}
    table = row.__table__  # type: ignore[attr-defined]
    for col in table.columns:
        key = col.key
        val = getattr(row, key)
        if key in json_cols:
            out[key[: -len("_json")]] = _parse_json_field(val) if val is not None else None
            continue
        if key.endswith("_json") and key not in json_cols:
            out[key] = val
            continue
        out[key] = val
    return out


def _export_timestamp(now: datetime) -> str:
    return now.astimezone(UTC).strftime("%Y%m%dT%H%M%SZ")


def _prune_old_exports(exports_dir: Path) -> None:
    exports_dir.mkdir(parents=True, exist_ok=True)
    for entry in exports_dir.glob("english_coach_export_*.zip"):
        try:
            entry.unlink()
        except OSError:
            continue


def build_export_zip(
    session_factory: sessionmaker[Session],
    data_dir: Path,
    *,
    user_id: int,
    now: datetime | None = None,
) -> tuple[Path, int, int]:
    """Build export zip under ``data_dir/exports/``. Returns path, session count, byte size."""
    instant = now or datetime.now(UTC)
    exports_dir = data_dir / "exports"
    _prune_old_exports(exports_dir)
    stamp = _export_timestamp(instant)
    zip_path = exports_dir / f"english_coach_export_{stamp}.zip"

    with session_factory() as db:
        profile_row = db.scalars(
            select(Profile).where(Profile.user_id == user_id)
        ).first()
        if profile_row is None:
            profile = None
        else:
            profile = _row_export_dict(profile_row, json_cols=_PROFILE_JSON_COLS)

        facts = db.scalars(
            select(ProfileFact)
            .where(ProfileFact.user_id == user_id, ProfileFact.deleted == 0)
            .order_by(ProfileFact.id)
        ).all()
        profile_facts = [_row_export_dict(f) for f in facts]

        sessions_rows = db.scalars(
            select(SessionRow).where(SessionRow.user_id == user_id).order_by(SessionRow.id)
        ).all()
        sessions_payload: list[dict[str, Any]] = []

        for sess in sessions_rows:
            sid = int(sess.id)
            session_dict = _row_export_dict(sess, json_cols=_SESSION_JSON_COLS)

            turns = db.scalars(select(Turn).where(Turn.session_id == sid).order_by(Turn.idx)).all()
            turn_dicts: list[dict[str, Any]] = []
            for turn in turns:
                td = _row_export_dict(turn, json_cols=_TURN_JSON_COLS)
                turn_dicts.append(td)

            observations = db.scalars(
                select(Observation).where(Observation.session_id == sid).order_by(Observation.id)
            ).all()
            obs_dicts: list[dict[str, Any]] = []
            obs_ids: list[int] = []
            for obs in observations:
                od = _row_export_dict(obs)
                od["detail"] = _parse_json_field(obs.detail_json)
                del od["detail_json"]
                obs_dicts.append(od)
                obs_ids.append(int(obs.id))

            disputes: list[dict[str, Any]] = []
            if obs_ids:
                dispute_rows = db.scalars(
                    select(Dispute)
                    .where(Dispute.observation_id.in_(obs_ids))
                    .order_by(Dispute.id)
                ).all()
                disputes = [_row_export_dict(d) for d in dispute_rows]

            review_row = db.scalars(select(Review).where(Review.session_id == sid)).first()
            if review_row is None:
                review_export: dict[str, Any] | None = None
            else:
                review_export = {
                    "content": _parse_json_field(review_row.content_json),
                    "generated_at": review_row.generated_at,
                    "prompt_version": review_row.prompt_version,
                    "model_name": review_row.model_name,
                }

            sessions_payload.append(
                {
                    **session_dict,
                    "turns": turn_dicts,
                    "observations": obs_dicts,
                    "disputes": disputes,
                    "review": review_export,
                }
            )

        lexicon_items = [
            _row_export_dict(row)
            for row in db.scalars(
                select(LexiconItem)
                .where(LexiconItem.user_id == user_id)
                .order_by(LexiconItem.id),
            ).all()
        ]
        lexicon_events = [
            _row_export_dict(row)
            for row in db.scalars(
                select(LexiconEvent)
                .where(LexiconEvent.user_id == user_id)
                .order_by(LexiconEvent.id),
            ).all()
        ]
        scenario_results = [
            _row_export_dict(row)
            for row in db.scalars(
                select(ScenarioResult)
                .where(ScenarioResult.user_id == user_id)
                .order_by(ScenarioResult.id),
            ).all()
        ]
        timed_talks = [
            _row_export_dict(row)
            for row in db.scalars(
                select(TimedTalk)
                .where(TimedTalk.user_id == user_id)
                .order_by(TimedTalk.id),
            ).all()
        ]
        weekly_summaries = [
            _row_export_dict(row)
            for row in db.scalars(
                select(WeeklySummary)
                .where(WeeklySummary.user_id == user_id)
                .order_by(WeeklySummary.id),
            ).all()
        ]

    payload = {
        "format": _EXPORT_FORMAT,
        "exported_at": instant.astimezone(UTC).isoformat().replace("+00:00", "Z"),
        "profile": profile,
        "profile_facts": profile_facts,
        "sessions": sessions_payload,
        "lexicon_item": lexicon_items,
        "lexicon_event": lexicon_events,
        "scenario_result": scenario_results,
        "timed_talk": timed_talks,
        "weekly_summary": weekly_summaries,
    }
    data_bytes = json.dumps(payload, separators=(",", ":"), ensure_ascii=False).encode("utf-8")

    with zipfile.ZipFile(zip_path, mode="w") as zf:
        zf.writestr(
            zipfile.ZipInfo("data.json", date_time=(1980, 1, 1, 0, 0, 0)),
            data_bytes,
            compress_type=zipfile.ZIP_DEFLATED,
        )
    byte_size = zip_path.stat().st_size
    _LOG.info(
        "export built sessions=%s bytes=%s",
        len(sessions_payload),
        byte_size,
    )
    return zip_path, len(sessions_payload), byte_size


def clear_exports_dir(data_dir: Path) -> None:
    exports_dir = data_dir / "exports"
    if not exports_dir.is_dir():
        exports_dir.mkdir(parents=True, exist_ok=True)
        return
    for child in exports_dir.iterdir():
        if child.is_file():
            child.unlink()
        elif child.is_dir():
            shutil.rmtree(child)
