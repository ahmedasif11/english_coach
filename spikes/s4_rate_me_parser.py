"""Pure parser for owner ratings tables in spikes/out/s4/RATE_ME.md."""

from __future__ import annotations

import re
from dataclasses import dataclass
from pathlib import Path

DIALOGUE_SECTION = re.compile(r"^## Dialogue:\s*(\S+)\s*—", re.MULTILINE)
TABLE_HEADER = re.compile(
    r"^\|\s*Label\s*\|\s*Natural\s*\|\s*Keeps talking\s*\|",
    re.IGNORECASE | re.MULTILINE,
)
TABLE_ROW = re.compile(
    r"^\|\s*([ABC])\s*\|"
    r"\s*([^|]*)\|\s*([^|]*)\|\s*([^|]*)\|\s*([^|]*)\|\s*([^|]*)\|\s*([^|]*)\|\s*([^|]*)\s*\|",
    re.IGNORECASE | re.MULTILINE,
)


@dataclass(frozen=True)
class RateMeTableRow:
    dialogue: str
    label: str
    natural: str
    keeps_talking: str
    length: str
    level: str
    no_lecture: str
    rank: str
    comment: str


def parse_rate_me_md(text: str) -> list[RateMeTableRow]:
    """Extract rating table rows from RATE_ME.md (one table per dialogue section)."""
    if not text.strip():
        return []

    sections: list[tuple[str, int, int]] = []
    for match in DIALOGUE_SECTION.finditer(text):
        sections.append((match.group(1), match.start(), match.end()))

    if not sections:
        return []

    rows: list[RateMeTableRow] = []
    for idx, (dialogue_id, _start, body_start) in enumerate(sections):
        body_end = sections[idx + 1][1] if idx + 1 < len(sections) else len(text)
        body = text[body_start:body_end]
        header_match = TABLE_HEADER.search(body)
        if header_match is None:
            continue
        table_text = body[header_match.start() :]
        for row_match in TABLE_ROW.finditer(table_text):
            label = row_match.group(1).upper()
            rows.append(
                RateMeTableRow(
                    dialogue=dialogue_id,
                    label=label,
                    natural=row_match.group(2).strip(),
                    keeps_talking=row_match.group(3).strip(),
                    length=row_match.group(4).strip(),
                    level=row_match.group(5).strip(),
                    no_lecture=row_match.group(6).strip(),
                    rank=row_match.group(7).strip(),
                    comment=row_match.group(8).strip(),
                )
            )
    return rows


def load_rate_me_md(path: Path) -> list[RateMeTableRow]:
    return parse_rate_me_md(path.read_text(encoding="utf-8"))


def rate_me_rows_have_any_score(rows: list[RateMeTableRow]) -> bool:
    for row in rows:
        if row.rank.strip():
            return True
        for cell in (
            row.natural,
            row.keeps_talking,
            row.length,
            row.level,
            row.no_lecture,
        ):
            if cell.strip():
                return True
    return False
