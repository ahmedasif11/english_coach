---
name: coach-requirements
description: Develop and maintain the English Coach product vision, scope, functional/non-functional requirements (FR/NFR IDs), user journeys, MVP definition, feature priorities, and acceptance criteria. Use when adding, changing, prioritising, or tracing requirements, journeys, or scope, or when a request conflicts with the approved scope. Does not choose technologies or write code.
---

# Coach Requirements

Owns **what** and **why** (docs 01, 04, 06). Technology belongs to `coach-architecture`; teaching rules belong to `coach-learning-design`.

## Read first
`DECISIONS.md` (approved scope/decisions) → `docs/04-requirements.md` (affected IDs only) → `docs/01-vision.md` §2, §5 → `docs/06-product-design.md` §7–8 if scope/priority changes → `ROADMAP.md` phase table.

## Workflow
1. **Classify the request**: new requirement · change · priority/phase move · removal · clarification. If it conflicts with DECISIONS or the vision principles (P1–P8), stop and ask the owner.
2. **Challenge it**: does it improve learning outcomes, reliability, or feasibility? What is the cheapest version? What does it displace? (Reject "impressive but not useful".)
3. **Write the requirement**: next free ID (`FR-0xx`/`NFR-0xx`; never reuse), one testable sentence, MoSCoW priority, target phase. NFRs need a numeric target and verification method.
4. **Trace impact**: list affected docs (05 methodology, 06 journeys, 07–10 design), ROADMAP phase features, TASKS, tests. Add/adjust **acceptance criteria** (`AC-n`) if MVP behaviour changes.
5. **Record**: update docs 04 (+01/06 if needed) and ROADMAP; add a DECISIONS entry for any scope/priority change of a *Must* item or phase boundary; mark new decisions `NEEDS-OWNER`.
6. **Hand off** to `coach-architecture` (design impact) and `coach-plan-tasks` (task impact) — don't do their work.

## Output
Updated requirement rows (+ AC), journey/screen edits if needed, impact list, DECISIONS entry (when applicable).

## Quality checks
- Each requirement is testable, singular, and traceable to an objective (doc 01 §4).
- IDs unique and stable; every referenced ID exists (`python3 scripts/docs_check.py`).
- Phase assignment respects ROADMAP dependencies; MVP stays minimal (P0–P2).
- No technology names unless they are a *constraint* (e.g. Ollama preference).

## Boundaries
No architecture, DB, or API design. No code. Do not silently re-scope approved phases. Do not edit doc 05 mastery numbers (that is `coach-learning-design` + D-09).
