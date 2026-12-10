from __future__ import annotations

import contextlib
import json
import logging
import shutil
from collections.abc import Callable
from datetime import UTC, datetime, timedelta
from pathlib import Path

from sqlalchemy import select, update
from sqlalchemy.orm import Session, sessionmaker

from backend.storage.blobs import BlobStore
from backend.storage.models import Job, Turn
from backend.storage.models import Session as SessionRow

_LOG = logging.getLogger(__name__)

_LEGACY_MARKER = ".legacy_learner_audio_cleared"
_TEMP_AUDIO_DIR = "tmp/audio"
_LEGACY_AUDIO_DIR = "audio"


def learner_temp_audio_relpath(session_id: int, turn_idx: int) -> str:
    return f"{_TEMP_AUDIO_DIR}/{session_id}/{turn_idx}.wav"


def hosted_learner_temp_audio_key(user_id: int, session_id: int, turn_idx: int) -> str:
    return f"{_TEMP_AUDIO_DIR}/{user_id}/{session_id}/{turn_idx}.wav"


def practice_attempt_audio_relpath(run_id: int, item_id: int, try_no: int) -> str:
    """Temp clip for a spoken practice attempt (ADR-024; doc 09 §3)."""
    return f"{_TEMP_AUDIO_DIR}/practice/{run_id}/{item_id}_{try_no}.wav"


def delete_practice_attempt_clip(
    data_dir: Path,
    audio_relpath: str,
    *,
    blobs: BlobStore | None = None,
) -> bool:
    """Delete one practice temp clip (success or error path)."""
    return delete_audio_blob(data_dir, audio_relpath, blobs=blobs)


def resolve_learner_audio_file(data_dir: Path, audio_path: str) -> Path | None:
    raw = Path(audio_path)
    candidate = raw if raw.is_absolute() else data_dir / raw
    try:
        resolved = candidate.resolve()
    except OSError:
        return None
    data_root = data_dir.resolve()
    if not resolved.is_file():
        return None
    try:
        resolved.relative_to(data_root)
    except ValueError:
        return None
    rel = resolved.relative_to(data_root).as_posix()
    if not (rel.startswith(f"{_TEMP_AUDIO_DIR}/") or rel.startswith(f"{_LEGACY_AUDIO_DIR}/")):
        return None
    return resolved


def _parse_payload(raw: str | None) -> dict:
    if not raw:
        return {}
    data = json.loads(raw)
    return data if isinstance(data, dict) else {}


def session_has_active_analyze_job(session_factory: sessionmaker[Session], session_id: int) -> bool:
    with session_factory() as db:
        rows = db.scalars(
            select(Job).where(
                Job.type == "analyze_session",
                Job.status.in_(("queued", "running")),
            )
        ).all()
        for row in rows:
            payload = _parse_payload(row.payload_json)
            if int(payload.get("session_id", -1)) == session_id:
                return True
    return False


def _delete_file_quiet(path: Path) -> bool:
    try:
        path.unlink()
    except OSError:
        return False
    return True


def delete_audio_blob(
    data_dir: Path,
    audio_path: str,
    *,
    blobs: BlobStore | None = None,
) -> bool:
    legacy = audio_path.startswith(f"{_LEGACY_AUDIO_DIR}/")
    temp = audio_path.startswith(f"{_TEMP_AUDIO_DIR}/")
    if temp or legacy:
        resolved = resolve_learner_audio_file(data_dir, audio_path)
        if resolved is not None:
            return _delete_file_quiet(resolved)
        if blobs is not None:
            return blobs.delete(audio_path)
    return False


def _rmtree_session_audio_dirs(
    data_dir: Path,
    session_id: int,
    user_id: int | None,
) -> None:
    roots = (
        data_dir / _TEMP_AUDIO_DIR,
        data_dir / _LEGACY_AUDIO_DIR,
    )
    candidates = [
        roots[0] / str(session_id),
        roots[1] / str(session_id),
    ]
    if user_id is not None:
        candidates.extend(
            [
                roots[0] / str(user_id) / str(session_id),
                roots[1] / str(user_id) / str(session_id),
            ]
        )
    data_root = data_dir.resolve()
    for session_dir in candidates:
        try:
            resolved = session_dir.resolve()
        except OSError:
            continue
        if not session_dir.is_dir():
            continue
        try:
            resolved.relative_to(data_root)
        except ValueError:
            continue
        with contextlib.suppress(OSError):
            shutil.rmtree(session_dir)


def collect_learner_audio_paths_for_session(
    session_factory: sessionmaker[Session],
    session_id: int,
    *,
    user_id: int | None = None,
) -> tuple[int | None, list[str]]:
    with session_factory() as db:
        sess = db.get(SessionRow, session_id)
        if sess is None:
            return None, []
        owner_id = int(sess.user_id)
        if user_id is not None and owner_id != user_id:
            return None, []
        paths = list(
            db.scalars(
                select(Turn.audio_path).where(
                    Turn.session_id == session_id,
                    Turn.speaker == "learner",
                    Turn.audio_path.is_not(None),
                )
            ).all()
        )
    return owner_id, [p for p in paths if p]


def collect_user_learner_audio_paths(
    session_factory: sessionmaker[Session],
    user_id: int,
) -> dict[int, list[str]]:
    with session_factory() as db:
        session_ids = list(
            db.scalars(select(SessionRow.id).where(SessionRow.user_id == user_id)).all()
        )
        if not session_ids:
            return {}
        rows = db.execute(
            select(Turn.session_id, Turn.audio_path).where(
                Turn.session_id.in_(session_ids),
                Turn.speaker == "learner",
                Turn.audio_path.is_not(None),
            )
        ).all()
    by_session: dict[int, list[str]] = {}
    for sid, path in rows:
        if path:
            by_session.setdefault(int(sid), []).append(path)
    return by_session


def purge_session_temp_audio(
    data_dir: Path,
    session_id: int,
    user_id: int | None,
    audio_paths: list[str],
    *,
    blobs: BlobStore | None = None,
) -> int:
    """Delete temp audio blobs/dirs when turn rows may already be gone."""
    removed = 0
    for path_str in audio_paths:
        if delete_audio_blob(data_dir, path_str, blobs=blobs):
            removed += 1
    _rmtree_session_audio_dirs(data_dir, session_id, user_id)
    _LOG.info("session temp audio purged session_id=%s removed=%s", session_id, removed)
    return removed


def delete_session_temp_audio(
    session_factory: sessionmaker[Session],
    data_dir: Path,
    session_id: int,
    *,
    blobs: BlobStore | None = None,
    audio_paths: list[str] | None = None,
    user_id: int | None = None,
) -> int:
    """Delete learner temp audio for a session and clear ``turn.audio_path``."""
    if audio_paths is None:
        owner_id, audio_paths = collect_learner_audio_paths_for_session(
            session_factory, session_id, user_id=user_id
        )
        if user_id is None:
            user_id = owner_id
    else:
        if user_id is None:
            owner_id, _paths = collect_learner_audio_paths_for_session(session_factory, session_id)
            user_id = owner_id

    removed = purge_session_temp_audio(
        data_dir, session_id, user_id, audio_paths, blobs=blobs
    )
    with session_factory() as db:
        db.execute(
            update(Turn)
            .where(
                Turn.session_id == session_id,
                Turn.speaker == "learner",
                Turn.audio_path.is_not(None),
            )
            .values(audio_path=None)
        )
        db.commit()
    return removed


def _session_id_from_relative_path(rel: str) -> int | None:
    parts = Path(rel).parts
    if not parts:
        return None
    if parts[0] == "tmp":
        if len(parts) < 3 or parts[1] != "audio":
            return None
        tail = parts[2:]
    elif parts[0] == "audio":
        tail = parts[1:]
    else:
        return None
    if len(tail) == 2:
        try:
            return int(tail[0])
        except ValueError:
            return None
    if len(tail) == 3:
        try:
            return int(tail[1])
        except ValueError:
            return None
    return None


def _iter_audio_files(data_dir: Path, subdir: str) -> list[Path]:
    root = data_dir / subdir
    if not root.is_dir():
        return []
    return [p for p in root.rglob("*.wav") if p.is_file()]


def _legacy_marker_path(data_dir: Path) -> Path:
    return data_dir / _LEGACY_MARKER


def clear_all_learner_audio_trees(data_dir: Path) -> None:
    for name in (_TEMP_AUDIO_DIR, _LEGACY_AUDIO_DIR):
        root = data_dir / name
        if root.is_dir():
            shutil.rmtree(root)
        root.mkdir(parents=True, exist_ok=True)


def sweep_temp_audio(
    session_factory: sessionmaker[Session],
    data_dir: Path,
    ttl_s: int,
    now: datetime,
    *,
    user_id: int | None = None,
    blobs: BlobStore | None = None,
) -> int:
    """Delete expired temp audio and one-time legacy archives. Returns files removed."""
    instant = now.astimezone(UTC)
    cutoff = instant - timedelta(seconds=ttl_s)
    removed = 0
    legacy_cleared = _legacy_marker_path(data_dir).is_file()

    def _should_delete_session(session_id: int) -> bool:
        if session_has_active_analyze_job(session_factory, session_id):
            return False
        if user_id is not None:
            with session_factory() as db:
                from backend.storage.models import Session as SessionRow

                row = db.get(SessionRow, session_id)
                if row is None or int(row.user_id) != user_id:
                    return False
        return True

    scans: list[tuple[str, bool]] = [
        (_TEMP_AUDIO_DIR, False),
        (_LEGACY_AUDIO_DIR, True),
    ]
    for subdir, is_legacy in scans:
        if is_legacy and legacy_cleared:
            continue
        for path in _iter_audio_files(data_dir, subdir):
            try:
                rel = path.resolve().relative_to(data_dir.resolve()).as_posix()
            except ValueError:
                continue
            session_id = _session_id_from_relative_path(rel)
            if session_id is None:
                continue
            if not _should_delete_session(session_id):
                continue
            if is_legacy:
                delete_me = True
            else:
                mtime = datetime.fromtimestamp(path.stat().st_mtime, tz=UTC)
                delete_me = mtime <= cutoff
            if not delete_me:
                continue
            if _delete_file_quiet(path):
                removed += 1
            with session_factory() as db:
                db.execute(
                    update(Turn)
                    .where(
                        Turn.session_id == session_id,
                        Turn.speaker == "learner",
                        Turn.audio_path == rel,
                    )
                    .values(audio_path=None)
                )
                db.commit()

    if not legacy_cleared:
        _legacy_marker_path(data_dir).write_text("1", encoding="utf-8")

    _LOG.info(
        "temp audio sweep removed_files=%s ttl_s=%s legacy_first=%s",
        removed,
        ttl_s,
        not legacy_cleared,
    )
    return removed


SessionAudioCleanup = Callable[[int], None]


def make_session_audio_cleanup(
    session_factory: sessionmaker[Session],
    data_dir: Path,
    *,
    blobs: BlobStore | None = None,
) -> SessionAudioCleanup:
    def _cleanup(session_id: int) -> None:
        delete_session_temp_audio(session_factory, data_dir, session_id, blobs=blobs)

    return _cleanup