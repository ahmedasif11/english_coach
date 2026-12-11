#!/usr/bin/env python3
"""Fetch CEFR-J vocabulary profiles and build lemma_band.tsv in the data dir. Idempotent."""

from __future__ import annotations

import argparse
import csv
import hashlib
import os
import shutil
import sys
import urllib.request
from pathlib import Path

_REPO_ROOT = Path(__file__).resolve().parent.parent
_DEFAULT_DATA_DIR = Path.home() / ".local/share" / "english_coach"

_RAW_BASE = "https://raw.githubusercontent.com/openlanguageprofiles/olp-en-cefrj/master"
_VOCAB_CSV = "cefrj-vocabulary-profile-1.5.csv"
_OCTANOVE_CSV = "octanove-vocabulary-profile-c1c2-1.0.csv"

_BANDS = ("A1", "A2", "B1", "B2", "C1", "C2")
_BAND_RANK = {band: i for i, band in enumerate(_BANDS)}

_OUT_DIR_NAME = Path("resources") / "cefrj"
_LEMMA_BAND_NAME = "lemma_band.tsv"
_SHA256SUMS_NAME = "SHA256SUMS"


def default_data_dir() -> Path:
    return Path(os.environ.get("ENGLISH_COACH_DATA_DIR", _DEFAULT_DATA_DIR))


def path_inside_repo(target: Path, repo_root: Path | None = None) -> bool:
    root = (repo_root or _REPO_ROOT).resolve()
    try:
        target.resolve().relative_to(root)
    except ValueError:
        return False
    return True


def refuse_destination_inside_repo(dest: Path, repo_root: Path | None = None) -> None:
    if path_inside_repo(dest, repo_root):
        msg = f"refuse destination inside the git repo: {dest}"
        raise SystemExit(msg)


def _lemmas_from_headword(headword: str) -> list[str]:
    raw = headword.strip().lower()
    if not raw:
        return []
    out: list[str] = []
    for token in raw.split("/"):
        token = token.strip()
        if not token:
            continue
        if any(ch.isspace() for ch in token):
            continue
        out.append(token)
    return out


def _merge_band(existing: str | None, new: str) -> str:
    if existing is None:
        return new
    if _BAND_RANK[new] < _BAND_RANK[existing]:
        return new
    return existing


def lemma_bands_from_csv_paths(vocab_csv: Path, octanove_csv: Path) -> dict[str, str]:
    lemma_to_band: dict[str, str] = {}
    for path in (vocab_csv, octanove_csv):
        with path.open(newline="", encoding="utf-8") as fh:
            reader = csv.DictReader(fh)
            if reader.fieldnames is None or "headword" not in reader.fieldnames:
                raise ValueError(f"missing headword column in {path}")
            if "CEFR" not in reader.fieldnames:
                raise ValueError(f"missing CEFR column in {path}")
            for row in reader:
                band = (row.get("CEFR") or "").strip()
                if band not in _BAND_RANK:
                    continue
                for lemma in _lemmas_from_headword(row.get("headword") or ""):
                    lemma_to_band[lemma] = _merge_band(lemma_to_band.get(lemma), band)
    return lemma_to_band


def render_lemma_band_tsv(lemma_to_band: dict[str, str]) -> str:
    lines = ["lemma\tband"]
    for lemma in sorted(lemma_to_band):
        lines.append(f"{lemma}\t{lemma_to_band[lemma]}")
    return "\n".join(lines) + "\n"


def write_lemma_band_tsv(vocab_csv: Path, octanove_csv: Path, out_dir: Path) -> Path:
    """Pure builder: read two CSVs, write lemma_band.tsv under out_dir."""
    out_dir.mkdir(parents=True, exist_ok=True)
    content = render_lemma_band_tsv(lemma_bands_from_csv_paths(vocab_csv, octanove_csv))
    dest = out_dir / _LEMMA_BAND_NAME
    dest.write_text(content, encoding="utf-8", newline="\n")
    return dest


def file_sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as fh:
        for chunk in iter(lambda: fh.read(1024 * 256), b""):
            digest.update(chunk)
    return digest.hexdigest()


def write_sha256sums(out_dir: Path) -> None:
    names = (_VOCAB_CSV, _OCTANOVE_CSV, _LEMMA_BAND_NAME)
    lines: list[str] = []
    for name in names:
        path = out_dir / name
        lines.append(f"{file_sha256(path)}  {name}")
    (out_dir / _SHA256SUMS_NAME).write_text("\n".join(lines) + "\n", encoding="utf-8")


def sha256sums_match(out_dir: Path) -> bool:
    sums_path = out_dir / _SHA256SUMS_NAME
    if not sums_path.is_file():
        return False
    expected: dict[str, str] = {}
    for line in sums_path.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line:
            continue
        parts = line.split("  ", 1)
        if len(parts) != 2:
            return False
        expected[parts[1]] = parts[0]
    required = (_VOCAB_CSV, _OCTANOVE_CSV, _LEMMA_BAND_NAME)
    for name in required:
        path = out_dir / name
        if not path.is_file():
            return False
        if file_sha256(path) != expected.get(name):
            return False
    return True


def _download(url: str, dest: Path) -> None:
    dest.parent.mkdir(parents=True, exist_ok=True)
    if dest.is_file() and dest.stat().st_size > 0:
        print(f"skip (exists) {dest}")
        return
    tmp = dest.with_suffix(dest.suffix + ".part")
    print(f"download {url} -> {dest}")
    with urllib.request.urlopen(url, timeout=120) as resp, tmp.open("wb") as out:
        shutil.copyfileobj(resp, out, length=1024 * 256)
    tmp.replace(dest)
    print(f"done {dest}")


def fetch_csvs(out_dir: Path) -> tuple[Path, Path]:
    vocab = out_dir / _VOCAB_CSV
    octanove = out_dir / _OCTANOVE_CSV
    _download(f"{_RAW_BASE}/{_VOCAB_CSV}", vocab)
    _download(f"{_RAW_BASE}/{_OCTANOVE_CSV}", octanove)
    return vocab, octanove


def build_cefrj_resources(data_dir: Path, *, repo_root: Path | None = None) -> None:
    refuse_destination_inside_repo(data_dir, repo_root)
    out_dir = data_dir / _OUT_DIR_NAME
    refuse_destination_inside_repo(out_dir, repo_root)
    out_dir.mkdir(parents=True, exist_ok=True)

    if sha256sums_match(out_dir):
        print(f"skip (checksums ok) {out_dir}")
        return

    vocab, octanove = fetch_csvs(out_dir)
    write_lemma_band_tsv(vocab, octanove, out_dir)
    write_sha256sums(out_dir)
    print(f"wrote {_LEMMA_BAND_NAME} ({(out_dir / _LEMMA_BAND_NAME).stat().st_size} bytes)")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--data-dir",
        type=Path,
        default=None,
        help="Data directory (default: ENGLISH_COACH_DATA_DIR or ~/.local/share/english_coach)",
    )
    args = parser.parse_args(argv)
    data_dir = args.data_dir if args.data_dir is not None else default_data_dir()
    try:
        build_cefrj_resources(data_dir.resolve())
    except SystemExit as exc:
        print(exc, file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    raise SystemExit(main())