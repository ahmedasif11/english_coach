# ADR template (append to DECISIONS.md §B)

```
| ADR-0xx | <decision in one sentence> | <reasoning: drivers, rejected alternatives, consequences> | PROPOSED / NEEDS-OWNER / ACCEPTED-AGENT |
```
For significant ADRs add a short block under §C log:
```
- YYYY-MM-DD — ADR-0xx <title>. Context: … Options: A (…), B (…). Chosen: … because … Consequences: … Revisit when: …
```
Rules: never edit an accepted ADR — add a new one that `SUPERSEDES ADR-0yy` and mark the old `SUPERSEDED`. Use the next free number; check with `python3 scripts/docs_check.py`.
