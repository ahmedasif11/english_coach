from __future__ import annotations

import re
from pathlib import Path

_REPO_ROOT = Path(__file__).resolve().parents[3]
_APP_ROOT = _REPO_ROOT / "backend" / "app"

_FORBIDDEN_PATTERNS = (
    re.compile(r"\bObservation\s*\("),
    re.compile(r"\bDispute\s*\("),
    re.compile(r"\bProfileFact\s*\("),
    re.compile(r"\bupdate\s*\(\s*Observation\b"),
    re.compile(r"\bupdate\s*\(\s*ProfileFact\b"),
)

_ALLOWED_PREFIXES = (
    _APP_ROOT / "learner",
    _APP_ROOT / "storage",
)


def _is_allowed(path: Path) -> bool:
    for prefix in _ALLOWED_PREFIXES:
        try:
            path.relative_to(prefix)
            return True
        except ValueError:
            continue
    return False


def test_single_writer_no_direct_observation_fact_mutations() -> None:
    violations: list[str] = []
    for py_file in _APP_ROOT.rglob("*.py"):
        if _is_allowed(py_file):
            continue
        text = py_file.read_text(encoding="utf-8")
        for pattern in _FORBIDDEN_PATTERNS:
            if pattern.search(text):
                rel = py_file.relative_to(_REPO_ROOT)
                violations.append(f"{rel}: {pattern.pattern}")
    assert violations == []
