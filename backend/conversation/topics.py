from __future__ import annotations

import re
from functools import lru_cache
from pathlib import Path

import yaml
from pydantic import BaseModel, Field, field_validator

from backend.core.errors import ConfigError

_REPO_ROOT = Path(__file__).resolve().parents[2]
_DEFAULT_PACKS_PATH = _REPO_ROOT / "content" / "topics" / "packs.yaml"
_SLUG_RE = re.compile(r"^[a-z][a-z0-9_]{0,31}$")


class TopicPack(BaseModel):
    id: str
    title: str = Field(min_length=1)
    steer: str = Field(min_length=1)

    @field_validator("id")
    @classmethod
    def _valid_slug(cls, value: str) -> str:
        if not _SLUG_RE.match(value):
            msg = f"invalid topic id slug: {value!r}"
            raise ValueError(msg)
        return value


class TopicCatalog(BaseModel):
    version: int
    packs: list[TopicPack]


def default_topics_path() -> Path:
    return _DEFAULT_PACKS_PATH


def load_topic_catalog(path: Path | None = None) -> TopicCatalog:
    resolved = path or default_topics_path()
    if not resolved.is_file():
        raise ConfigError(f"topic packs not found: {resolved}")
    with resolved.open(encoding="utf-8") as fh:
        raw = yaml.safe_load(fh)
    if not isinstance(raw, dict):
        raise ConfigError("topic packs must be a YAML mapping")
    try:
        catalog = TopicCatalog.model_validate(raw)
    except Exception as exc:
        raise ConfigError(f"topic packs invalid: {exc}") from exc
    seen: set[str] = set()
    for pack in catalog.packs:
        if pack.id in seen:
            raise ConfigError(f"duplicate topic id: {pack.id!r}")
        seen.add(pack.id)
    return catalog


@lru_cache(maxsize=1)
def _catalog_by_id() -> dict[str, TopicPack]:
    catalog = load_topic_catalog()
    return {pack.id: pack for pack in catalog.packs}


def lookup_topic(topic_id: str) -> TopicPack | None:
    return _catalog_by_id().get(topic_id)


def clear_topic_catalog_cache() -> None:
    _catalog_by_id.cache_clear()