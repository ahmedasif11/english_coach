---
name: coach-implement
description: Implement approved English Coach tasks in code following the approved architecture, requirements, and task brief - tests first for deterministic engines, provider interfaces, profile-aware runtime (offline by default), small diffs. Use only when a task brief exists in TASKS.md and the phase is approved. Escalates instead of making architecture changes.
---

# Coach Implement

Writes code that **conforms** to the approved design. It is not allowed to redesign.

## Preconditions (stop if any is missing)
0. **Model gate (D-10):** the model writing the code must be a **Cursor model** (Composer family, e.g. `composer-2.5`, `composer-2.5-fast`). Check your own model identity first. If this session already is a Cursor model, **implement here**. Do not start a `Task` subagent with `model: "composer-*"` — that nesting is what the owner banned on 2026-11-19. If you are not a Cursor model: **write no code, tests, scripts or config.** Either tell the owner to switch the model, or delegate the coding to a `Task` subagent started with an explicit `model: "composer-*"` slug (give it the full task brief, files, rules and verify steps; it is the single writer for those files), then review its result and update docs. Never claim a non-Cursor model's work as compliant.
1. Task brief exists in `TASKS.md` with requirement IDs and verification steps; status `doing`.
2. Phase approved in `ROADMAP.md`; blocking decisions not `NEEDS-OWNER`.
3. Relevant design sections read: HLD/LLD (`docs/07`, `10`), data model (`09`) or AI pipeline (`08`) as needed; methodology (`05`) if touching mastery/feedback; stack rules in `.cursor/rules/` once they exist.

## Workflow
1. **Plan** (Plan Mode for M-size): list files to create/modify; confirm they match the brief's "Files/components touched".
2. **Test first** for deterministic logic (mastery, planner, metrics, alignment, chunking, schema validation); use fakes for providers; add eval cases when behaviour depends on prompts/models.
3. **Implement the smallest slice** that satisfies the brief; follow module dependency rule (api → engines → learner/providers/storage) and provider Protocols; typed errors, timeouts, structured logging.
4. **Invariants**: `local-offline` has no outbound network (loopback only), `hosted` only the provider allow-list (D-14); no vendor SDK outside `providers/` (ADR-016); personal queries scoped by `user_id` (ADR-018); personal data only in the data dir; LLM output schema-validated; **only `learner/` writes observations/mastery/profile memory**; heavy models via ModelManager; config via `config/*.yaml`, not constants.
5. **Run** tests/linters/type-checks and the brief's verification; fix failures.
6. **New dependency?** Check licence + offline fit (or optional `cloud` group for `hosted`-only providers) + Python 3.12 + size; record in DECISIONS (ADR) before adding.
7. **Hand off**: update task status, then run `coach-verify`, then `coach-docs-handoff`.

## Escalation: Architecture Change Request
If the brief can't be met within the design (missing interface, budget breach, conflicting docs): **stop coding**, add a short ACR note under the task (problem, evidence, options), set status `blocked`, and invoke `coach-architecture`. Never patch around it silently.

## Output
Code + tests + brief's verification evidence (command output summary) + updated task status.

## Quality checks
- Diff matches the brief; no unrelated refactors.
- Tests deterministic (no real models in unit tests; slow tests marked).
- Latency/RAM-sensitive paths measured when touched (`[M]` numbers recorded).
- No TODOs hiding requirements; no commented-out code; no secrets/personal data in repo.

## Boundaries
No architecture/API/schema changes without an approved ADR. No new product features. No edits to approved requirements or methodology numbers. One writer per file: do not run parallel agents on the same files.
