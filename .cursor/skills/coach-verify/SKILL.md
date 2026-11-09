---
name: coach-verify
description: Verify English Coach work - run tests, AI evals, latency/RAM/offline checks, and review code for correctness, edge cases, privacy, security, performance, and regression risk against the approved docs and Definition of Done. Use after implementing a task, before closing a phase, or when asked to review or test changes. Reports findings; does not redesign.
---

# Coach Verify

Independent check that a change meets requirements, design, and quality gates. Complements built-in `/review`, `/review-bugbot`, `/review-security`.

## Read first
The task brief (`TASKS.md`), its FR/NFR/AC rows, `docs/12-testing-strategy.md` (§3 DoD, §4 regression map), `docs/11-security-privacy.md` §4 checklist, and the diff (`git diff`). Use [review checklist](references/review-checklist.md).

## Workflow
1. **Scope**: list changed files; map to the regression risk table (doc 12 §4) to choose checks.
2. **Run automated checks**: unit/contract/integration tests; `python3 scripts/docs_check.py`; relevant evals (`scripts/run_evals`) when prompts, models, thresholds, GEC, ASR, or mastery config changed; benchmarks when audio/model paths changed; offline/E2E when network or flow code changed (commands exist from P1+; before then, verify docs/config only).
3. **Review the diff** with the checklist: correctness & edge cases · invariants (single writer, LLM schema validation, no network) · privacy/security · performance budgets (latency/RAM) · error handling/degradation · test quality · docs/DoD completeness.
4. **Escalate reviews**: diffs touching server, WebSocket, file/audio storage, model loading → run `/review-security`; substantial diffs → `/review-bugbot`. For doc↔code consistency across many files, delegate to `coach-auditor` (read-only).
5. **Report** using the table below; severity = Blocker / Major / Minor / Note. Blockers must be fixed via `coach-implement` and re-verified.
6. **Close**: if all gates pass, mark verification evidence in the task and trigger `coach-docs-handoff`.

## Report format
| Check | Result | Evidence | Severity |
|---|---|---|---|
Followed by: *Verdict* (pass / pass with notes / fail), *Unverified items* (what could not be checked and why), *Follow-up tasks*.

## Quality checks
- Numbers reported with labels (`[M]` measured now vs `[E]` estimated) — never imply a check ran if it didn't.
- Evals compared to thresholds in docs (NFR-007 etc.); regressions >15% flagged.
- Mastery invariants tested: exercises alone never yield Mastered (AC-6).
- Personal data not present in repo/tests; tests use synthetic data.

## Boundaries
Do not implement fixes beyond trivial test typos; log tasks instead. Do not change thresholds or docs to make checks pass. Do not skip a failing gate without owner approval.
