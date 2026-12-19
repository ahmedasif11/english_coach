from __future__ import annotations

import subprocess
from pathlib import Path

_REPO_ROOT = Path(__file__).resolve().parents[3]
_HOOK = _REPO_ROOT / "scripts/git-hooks/commit-msg"


def _run_hook(message: str, tmp_path: Path) -> str:
    path = tmp_path / "COMMIT_EDITMSG"
    path.write_text(message, encoding="utf-8")
    subprocess.run(
        ["sh", str(_HOOK), str(path)],
        cwd=_REPO_ROOT,
        check=True,
        capture_output=True,
        text=True,
    )
    return path.read_text(encoding="utf-8")


def test_commit_msg_hook_strips_cursor_agent_email_variants(tmp_path: Path) -> None:
    assert (
        _run_hook("feat: x\n\nCo-authored-by: Cursor <cursoragent@cursor.com>\n", tmp_path)
        == "feat: x\n\n"
    )
    assert (
        _run_hook("feat: x\n\nCo-authored-by: Grok Build <cursoragent@cursor.com>\n", tmp_path)
        == "feat: x\n\n"
    )
    assert (
        _run_hook("feat: x\n\nCo-authored-by: Cursor Agent <cursoragent@cursor.com>\n", tmp_path)
        == "feat: x\n\n"
    )


def test_commit_msg_hook_keeps_other_co_authors(tmp_path: Path) -> None:
    other = "Co-authored-by: Alice <alice@example.com>\n"
    assert _run_hook(f"feat: x\n\n{other}", tmp_path) == f"feat: x\n\n{other}"


def test_commit_msg_hook_mixed_trailers(tmp_path: Path) -> None:
    mixed = (
        "feat: x\n\n"
        "Co-authored-by: Grok Build <cursoragent@cursor.com>\n"
        "Co-authored-by: Bob <bob@example.com>\n"
    )
    assert _run_hook(mixed, tmp_path) == "feat: x\n\nCo-authored-by: Bob <bob@example.com>\n"


def test_commit_msg_hook_email_case_insensitive(tmp_path: Path) -> None:
    assert (
        _run_hook("feat: x\n\nCo-authored-by: Composer <CursorAgent@cursor.com>\n", tmp_path)
        == "feat: x\n\n"
    )