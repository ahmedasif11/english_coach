from __future__ import annotations

import re
from pathlib import Path

_REPO_ROOT = Path(__file__).resolve().parents[3]
_BACKEND_ROOT = _REPO_ROOT / "backend"

_LEARNER_AND_STORAGE = (
    _BACKEND_ROOT / "learner",
    _BACKEND_ROOT / "storage",
)

# Each rule: (pattern, tuple of path prefixes where the pattern is allowed)
_PATTERN_RULES: list[tuple[re.Pattern[str], tuple[Path, ...]]] = [
    (re.compile(r"\bObservation\s*\("), _LEARNER_AND_STORAGE),
    (re.compile(r"\bDispute\s*\("), _LEARNER_AND_STORAGE),
    (re.compile(r"\bProfileFact\s*\("), _LEARNER_AND_STORAGE),
    (re.compile(r"\bMasteryState\s*\("), _LEARNER_AND_STORAGE),
    (re.compile(r"\bMasteryHistory\s*\("), _LEARNER_AND_STORAGE),
    (
        re.compile(r"\bPracticeRun\s*\("),
        _LEARNER_AND_STORAGE + (_BACKEND_ROOT / "practice",),
    ),
    (re.compile(r"\bAttempt\s*\("), _LEARNER_AND_STORAGE),
    (re.compile(r"\bExerciseItem\s*\("), _LEARNER_AND_STORAGE),
    (
        re.compile(r"\bRecommendation\s*\("),
        _LEARNER_AND_STORAGE + (_BACKEND_ROOT / "planner",),
    ),
    (re.compile(r"\bLexiconItem\s*\("), _LEARNER_AND_STORAGE),
    (re.compile(r"\bLexiconEvent\s*\("), _LEARNER_AND_STORAGE),
    (re.compile(r"\bScenarioResult\s*\("), _LEARNER_AND_STORAGE),
    (re.compile(r"\bTimedTalk\s*\("), _LEARNER_AND_STORAGE),
    (re.compile(r"\bWeeklySummary\s*\("), _LEARNER_AND_STORAGE),
    (re.compile(r"\bupdate\s*\(\s*Observation\b"), _LEARNER_AND_STORAGE),
    (re.compile(r"\bupdate\s*\(\s*ProfileFact\b"), _LEARNER_AND_STORAGE),
    (re.compile(r"\bupdate\s*\(\s*MasteryState\b"), _LEARNER_AND_STORAGE),
    (re.compile(r"\bupdate\s*\(\s*PracticeRun\b"), _LEARNER_AND_STORAGE),
]

_TESTS_DIR = _BACKEND_ROOT / "tests"


def _is_under_prefix(path: Path, prefixes: tuple[Path, ...]) -> bool:
    for prefix in prefixes:
        try:
            path.relative_to(prefix)
            return True
        except ValueError:
            continue
    return False


def test_single_writer_no_direct_observation_fact_mutations() -> None:
    violations: list[str] = []
    for py_file in _BACKEND_ROOT.rglob("*.py"):
        try:
            py_file.relative_to(_TESTS_DIR)
            continue
        except ValueError:
            pass
        text = py_file.read_text(encoding="utf-8")
        for pattern, allowed_prefixes in _PATTERN_RULES:
            if not pattern.search(text):
                continue
            if _is_under_prefix(py_file, allowed_prefixes):
                continue
            rel = py_file.relative_to(_REPO_ROOT)
            violations.append(f"{rel}: {pattern.pattern}")
    assert violations == []
