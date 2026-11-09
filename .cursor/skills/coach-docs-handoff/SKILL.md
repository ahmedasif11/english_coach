---
name: coach-docs-handoff
description: Keep English Coach documentation synchronised with reality and prepare concise session context - update PROJECT_STATUS, TASKS, ROADMAP, DECISIONS, requirement/design docs, write HANDOFF.md, run phase-exit documentation checks, and report token-efficiency estimates. Use at the end of any task or session, at phase exit, when docs may be stale, or when the user asks for a summary, handoff, status, or next steps.
---

# Coach Docs & Handoff

Single owner of **continuity**: docs say what is true; a new session can resume from ≤3 small files.

## Read first
`git status` + `git diff --stat`, `TASKS.md` (current phase), `PROJECT_STATUS.md`, `HANDOFF.md`. Read other docs only for sections affected by the change.

## End-of-task workflow
1. **What changed?** Summarise from the diff and task brief (no guessing).
2. **Map to docs** (only update what is affected):
| Change | Update |
|---|---|
| behaviour/scope | doc 04 (+AC), 06, ROADMAP |
| teaching/mastery/feedback | doc 05, `config/mastery.yaml` note |
| structure/API/schema/pipelines | docs 07–10 (+ADR in DECISIONS) |
| security/privacy | doc 11 |
| tests/evals | doc 12 |
| model/library choice or measurement | doc 03, `docs/research/` |
3. **Make minimal, accurate edits**; add measured numbers with `[M]` labels and dates; never claim completion that tests/evals don't support.
4. **Update trackers**: `TASKS.md` status; `PROJECT_STATUS.md` (now/completed/risks/next); `ROADMAP.md` progress notes; `DECISIONS.md` for any new/changed decision (never edit approved entries — supersede).
5. **Validate**: `python3 scripts/docs_check.py` → fix errors (links, IDs, headers, skill sizes).
6. **Write `HANDOFF.md`** (≤50 lines, [template](references/handoff-template.md)): where we are, read-order, key decisions, gotchas, immediate next steps.
7. **Token hygiene**: run `python3 scripts/docs_check.py --tokens` when docs grew (estimates only); advise the user to `/summarize` or start a new chat if the context ring is >70% (exact usage is visible only in Cursor's UI/CLI status line — agents can only estimate).

## Phase-exit workflow
Check ROADMAP exit criteria with evidence from `coach-verify`; list gaps; update requirement statuses; record retrospective notes; propose next-phase re-prioritisation (`coach-plan-tasks`); owner approves; tag/refresh status; rewrite HANDOFF.

## Outputs
Synchronised docs + trackers, passing `docs_check`, fresh `HANDOFF.md`, short human summary (done / next / decisions needed).

## Quality checks
- Docs match code and tests; no stale phase or task statuses.
- Every statement of progress has evidence; estimates labelled.
- Trackers ≤ target sizes (STATUS ~60 lines, HANDOFF ≤50, TASKS current phase only).
- IDs consistent and unique.

## Boundaries
Do not change approved requirements, ADRs, mastery numbers, or scope silently; propose via DECISIONS and ask the owner. Do not invent progress. Do not write application code.
