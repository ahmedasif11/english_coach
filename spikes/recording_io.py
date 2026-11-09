"""Owner recording paths and resume helpers (pure)."""

from __future__ import annotations

import json
from dataclasses import asdict, dataclass
from datetime import UTC, datetime
from pathlib import Path
from typing import Literal

OWNER_DATA_ROOT = Path.home() / ".local" / "share" / "english_coach"
RECORDINGS_DIR = OWNER_DATA_ROOT / "recordings"

RecordSet = Literal["s2", "s5"]
S5Take = Literal["careful", "planted"]


@dataclass(frozen=True)
class RecordingTarget:
    item_id: str
    set_name: RecordSet
    take: S5Take | None
    wav_path: Path


def set_dir(set_name: RecordSet) -> Path:
    return RECORDINGS_DIR / set_name


def s2_wav_path(item_id: str, *, base: Path | None = None) -> Path:
    root = base or set_dir("s2")
    return root / f"{item_id}.wav"


def s5_wav_path(item_id: str, take: S5Take, *, base: Path | None = None) -> Path:
    root = base or set_dir("s5")
    return root / f"{item_id}_{take}.wav"


def manifest_path(set_name: RecordSet, *, base: Path | None = None) -> Path:
    root = base or set_dir(set_name)
    return root / "manifest.json"


@dataclass
class ManifestEntry:
    id: str
    path: str
    duration_s: float
    take: str | None
    timestamp: str

    def to_dict(self) -> dict[str, object]:
        return asdict(self)


def load_manifest(set_name: RecordSet, *, base: Path | None = None) -> list[ManifestEntry]:
    path = manifest_path(set_name, base=base)
    if not path.is_file():
        return []
    data = json.loads(path.read_text(encoding="utf-8"))
    return [ManifestEntry(**row) for row in data.get("entries", [])]


def save_manifest(
    set_name: RecordSet,
    entries: list[ManifestEntry],
    *,
    base: Path | None = None,
) -> None:
    path = manifest_path(set_name, base=base)
    path.parent.mkdir(parents=True, exist_ok=True)
    payload = {"set": set_name, "entries": [e.to_dict() for e in entries]}
    path.write_text(json.dumps(payload, indent=2, sort_keys=True) + "\n", encoding="utf-8")


def append_manifest_entry(
    set_name: RecordSet,
    entry: ManifestEntry,
    *,
    base: Path | None = None,
) -> None:
    entries = load_manifest(set_name, base=base)
    entries = [e for e in entries if not (e.id == entry.id and e.take == entry.take)]
    entries.append(entry)
    save_manifest(set_name, entries, base=base)


def utc_now_iso() -> str:
    return datetime.now(UTC).isoformat()


def list_pending_s2(item_ids: list[str], *, base: Path | None = None) -> list[str]:
    pending: list[str] = []
    for item_id in item_ids:
        if not s2_wav_path(item_id, base=base).is_file():
            pending.append(item_id)
    return pending


def list_pending_s5(item_ids: list[str], *, base: Path | None = None) -> list[tuple[str, S5Take]]:
    pending: list[tuple[str, S5Take]] = []
    for item_id in item_ids:
        for take in ("careful", "planted"):
            if not s5_wav_path(item_id, take, base=base).is_file():
                pending.append((item_id, take))
    return pending


def count_existing_s2(item_ids: list[str], *, base: Path | None = None) -> int:
    return sum(1 for i in item_ids if s2_wav_path(i, base=base).is_file())


def count_existing_s5(item_ids: list[str], *, base: Path | None = None) -> int:
    total = 0
    for i in item_ids:
        for take in ("careful", "planted"):
            if s5_wav_path(i, take, base=base).is_file():
                total += 1
    return total
