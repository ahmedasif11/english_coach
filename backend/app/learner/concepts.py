from __future__ import annotations

import re
from pathlib import Path

import yaml
from sqlalchemy import select
from sqlalchemy.orm import Session

from backend.app.core.errors import ConfigError
from backend.app.learner.schemas import ConceptSeedEntry
from backend.app.storage.models import Concept

_REPO_ROOT = Path(__file__).resolve().parents[3]
_DEFAULT_CONCEPTS_PATH = _REPO_ROOT / "content" / "concepts" / "index.yaml"

_ID_RE = re.compile(r"^(gram|vocab|flu)(\.[a-z_]+){1,2}$")
_VALID_DOMAINS = frozenset({"gram", "vocab", "flu"})


def default_concepts_path() -> Path:
    return _DEFAULT_CONCEPTS_PATH


def load_concepts(path: Path | None = None) -> list[ConceptSeedEntry]:
    resolved = path or default_concepts_path()
    if not resolved.is_file():
        raise ConfigError(f"concept index not found: {resolved}")
    with resolved.open(encoding="utf-8") as fh:
        raw = yaml.safe_load(fh)
    if not isinstance(raw, list):
        raise ConfigError("concept index must be a YAML list")
    seen: set[str] = set()
    entries: list[ConceptSeedEntry] = []
    for idx, item in enumerate(raw):
        if not isinstance(item, dict):
            raise ConfigError(f"concept entry {idx} must be a mapping")
        try:
            entry = ConceptSeedEntry.model_validate(item)
        except Exception as exc:
            raise ConfigError(f"concept entry {idx} invalid: {exc}") from exc
        if not _ID_RE.match(entry.id):
            raise ConfigError(f"concept id invalid: {entry.id!r}")
        prefix = entry.id.partition(".")[0]
        if prefix not in _VALID_DOMAINS:
            raise ConfigError(f"concept domain prefix invalid: {entry.id!r}")
        if entry.domain != prefix:
            raise ConfigError(
                f"concept domain {entry.domain!r} must match id prefix for {entry.id!r}",
            )
        if entry.id in seen:
            raise ConfigError(f"duplicate concept id: {entry.id!r}")
        seen.add(entry.id)
        entries.append(entry)
    return entries


def sync_concepts(session: Session, entries: list[ConceptSeedEntry]) -> int:
    """Upsert concepts by id; returns count of rows written (insert + update)."""
    if not entries:
        return 0
    ids = [e.id for e in entries]
    existing = {
        row.id: row
        for row in session.scalars(select(Concept).where(Concept.id.in_(ids))).all()
    }
    written = 0
    for entry in entries:
        row = existing.get(entry.id)
        if row is None:
            session.add(
                Concept(
                    id=entry.id,
                    domain=entry.domain,
                    title=entry.title,
                    level=entry.level,
                ),
            )
            written += 1
        else:
            changed = False
            if row.domain != entry.domain:
                row.domain = entry.domain
                changed = True
            if row.title != entry.title:
                row.title = entry.title
                changed = True
            if row.level != entry.level:
                row.level = entry.level
                changed = True
            if changed:
                written += 1
    session.commit()
    return written
