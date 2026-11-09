#!/usr/bin/env python3
"""Project docs/Cursor-config checker (stdlib only). Dev tooling, not application code.

Usage:
  python3 scripts/docs_check.py            # run all checks, exit 1 on errors
  python3 scripts/docs_check.py --tokens   # also print size table (ESTIMATED tokens = chars/4)

Checks: skill/rule/subagent frontmatter, SKILL.md size, relative links, doc headers,
and cross-references of FR/NFR/AC (docs/04), D-/ADR- (DECISIONS.md), T- (TASKS.md) IDs.
"""
from __future__ import annotations

import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
errors: list[str] = []
warnings: list[str] = []


def err(msg: str) -> None:
    errors.append(msg)


def warn(msg: str) -> None:
    warnings.append(msg)


def rel(p: Path) -> str:
    return str(p.relative_to(ROOT))


def parse_frontmatter(text: str) -> tuple[dict[str, str], str] | None:
    if not text.startswith("---\n"):
        return None
    end = text.find("\n---", 4)
    if end == -1:
        return None
    block, body = text[4:end], text[end + 4:]
    data: dict[str, str] = {}
    key = None
    for line in block.splitlines():
        m = re.match(r"^([A-Za-z_-]+):\s*(.*)$", line)
        if m and not line.startswith(" "):
            key, val = m.group(1), m.group(2).strip()
            data[key] = "" if val in (">-", ">", "|", "|-") else val
        elif key and line.startswith(" "):
            data[key] = (data[key] + " " + line.strip()).strip()
    return data, body


def check_skills() -> None:
    for skill_md in sorted((ROOT / ".cursor/skills").glob("*/SKILL.md")):
        d = skill_md.parent
        text = skill_md.read_text()
        fm = parse_frontmatter(text)
        if not fm:
            err(f"{rel(skill_md)}: missing/invalid YAML frontmatter")
            continue
        meta, body = fm
        name, desc = meta.get("name", ""), meta.get("description", "")
        if name != d.name:
            err(f"{rel(skill_md)}: name '{name}' != folder '{d.name}'")
        if not re.fullmatch(r"[a-z0-9-]{1,64}", name):
            err(f"{rel(skill_md)}: invalid name '{name}'")
        if not desc or len(desc) > 1024:
            err(f"{rel(skill_md)}: description empty or >1024 chars ({len(desc)})")
        lines = len(text.splitlines())
        if lines > 500:
            err(f"{rel(skill_md)}: {lines} lines (>500)")
        elif lines > 150:
            warn(f"{rel(skill_md)}: {lines} lines; consider moving detail to references/")
        # references must be one level deep
        for ref in re.findall(r"\]\((references/[^)#]+)\)", text):
            if ref.count("/") != 1:
                err(f"{rel(skill_md)}: reference not one level deep: {ref}")


def check_rules() -> None:
    for f in sorted((ROOT / ".cursor/rules").glob("*")):
        if f.suffix != ".mdc":
            err(f"{rel(f)}: rules must be .mdc")
            continue
        text = f.read_text()
        fm = parse_frontmatter(text)
        if not fm:
            err(f"{rel(f)}: missing frontmatter")
            continue
        meta, _ = fm
        if "description" not in meta:
            err(f"{rel(f)}: missing description")
        if len(text.splitlines()) > 50:
            warn(f"{rel(f)}: {len(text.splitlines())} lines (guideline <50)")


def check_agents() -> None:
    for f in sorted((ROOT / ".cursor/agents").glob("*.md")):
        fm = parse_frontmatter(f.read_text())
        if not fm or not fm[0].get("name") or not fm[0].get("description"):
            err(f"{rel(f)}: subagent needs name + description")
        elif fm[0]["name"] != f.stem:
            err(f"{rel(f)}: name '{fm[0]['name']}' != filename '{f.stem}'")


def md_files() -> list[Path]:
    files = [p for p in ROOT.glob("*.md")]
    files += list((ROOT / "docs").rglob("*.md"))
    files += list((ROOT / ".cursor").rglob("*.md"))
    return sorted(set(files))


def check_links() -> None:
    link = re.compile(r"\[[^\]]*\]\(([^)\s]+)\)")
    for f in md_files():
        text = re.sub(r"```.*?```", "", f.read_text(), flags=re.S)
        for target in link.findall(text):
            if re.match(r"^(https?:|mailto:|#)", target):
                continue
            path = target.split("#")[0]
            if path and not (f.parent / path).resolve().exists():
                err(f"{rel(f)}: broken link -> {target}")


def check_doc_headers() -> None:
    for f in sorted((ROOT / "docs").glob("[0-9][0-9]-*.md")):
        head = "\n".join(f.read_text().splitlines()[:8])
        if "**Status:**" not in head or "**Summary:**" not in head:
            err(f"{rel(f)}: first lines must contain **Status:** and **Summary:**")


def check_ids() -> None:
    def read(p: str) -> str:
        fp = ROOT / p
        return fp.read_text() if fp.exists() else ""

    req = read("docs/04-requirements.md")
    dec = read("DECISIONS.md")
    tasks = read("TASKS.md")
    defined = {
        "req": set(re.findall(r"\b(?:FR|NFR|AC)-\d+\b", req)),
        "dec": set(re.findall(r"\b(?:D-\d{2}|ADR-\d{3})\b", dec)),
        "task": set(re.findall(r"\bT-\d{3}\b", tasks)),
    }
    pats = {
        "req": r"\b(?:FR|NFR|AC)-\d+\b",
        "dec": r"\b(?:D-\d{2}|ADR-\d{3})\b",
        "task": r"\bT-\d{3}\b",
    }
    for f in md_files():
        text = f.read_text()
        for kind, pat in pats.items():
            for ident in set(re.findall(pat, text)):
                if ident not in defined[kind]:
                    err(f"{rel(f)}: undefined {kind} id {ident}")


def est_tokens(chars: int) -> int:
    return round(chars / 4)


def size_table() -> None:
    print("\nSize table — tokens are ESTIMATES (chars/4), not exact counts")
    print(f"{'file':52} {'lines':>6} {'chars':>8} {'~tokens':>8}")
    total = 0
    for f in md_files() + sorted((ROOT / ".cursor/rules").glob("*.mdc")):
        t = f.read_text()
        total += est_tokens(len(t))
        print(f"{rel(f):52} {len(t.splitlines()):>6} {len(t):>8} {est_tokens(len(t)):>8}")
    print(f"{'TOTAL (all docs+rules+skills md)':52} {'':>6} {'':>8} {total:>8}")
    always = 0
    for f in (ROOT / ".cursor/rules").glob("*.mdc"):
        t = f.read_text()
        if re.search(r"^alwaysApply:\s*true", t, re.M):
            always += est_tokens(len(t))
    catalog = 0
    for s in (ROOT / ".cursor/skills").glob("*/SKILL.md"):
        fm = parse_frontmatter(s.read_text())
        if fm:
            catalog += est_tokens(len(fm[0].get("name", "") + fm[0].get("description", "")) + 40)
    total_always = always + catalog
    print(
        f"\nAlways-loaded project context (est.): rules ~{always} tok "
        f"+ skill catalog ~{catalog} tok = ~{total_always} tok"
    )
    start_tok = sum(
        est_tokens(len((ROOT / n).read_text()))
        for n in ("PROJECT_STATUS.md", "HANDOFF.md", "TASKS.md")
    )
    print("Typical session start (PROJECT_STATUS+HANDOFF+TASKS) est.:", start_tok, "tok")


def main() -> int:
    check_skills()
    check_rules()
    check_agents()
    check_links()
    check_doc_headers()
    check_ids()
    for w in warnings:
        print("WARN ", w)
    for e in errors:
        print("ERROR", e)
    print(f"\n{len(errors)} error(s), {len(warnings)} warning(s)")
    if "--tokens" in sys.argv:
        size_table()
    return 1 if errors else 0


if __name__ == "__main__":
    sys.exit(main())
