---
name: coach-plan-tasks
description: Break approved English Coach requirements and architecture into small implementation tasks with task briefs, dependencies, file ownership, verification steps, and completion criteria in TASKS.md. Use when starting a phase, preparing a significant implementation task, re-prioritising after a phase review, or deciding which agent mode or skill to use. Does not design architecture or write code.
---

# Coach Plan Tasks

Turns **approved** requirements + design into executable, low-conflict tasks. Only plans the *current or next* phase.

## Read first
`ROADMAP.md` (phase objective/exit criteria) → `TASKS.md` → requirement IDs in `docs/04-requirements.md` → affected design sections (docs 07–10) → `DECISIONS.md` (are blocking decisions approved?). If a blocking decision is `NEEDS-OWNER`, stop and list it.

## Workflow
1. **Gate**: phase approved? requirements and design for the phase exist and are consistent? If not, route to `coach-requirements` / `coach-architecture`.
2. **Slice vertically**: each task delivers a testable increment (not "all models" or "all UI"). Target ≤½ day of agent work; touch ≤~5 files; split anything larger.
3. **Write the task brief** (template at top of `TASKS.md`): What · Requirements · Decisions/ADRs · Docs to read (sections) · Workflow/skill/mode · Files/components touched · Out of scope · Verify · Depends on · Risks.
4. **Dependencies & order**: build a dependency list; put risky/unknown work first (spikes, integration seams); keep a walking skeleton working end-to-end early.
5. **File ownership**: mark which tasks edit the same files; those run **sequentially**. Parallel work only on disjoint files, and only subagents that are read-only unless ownership is explicit. Main agent coordinates.
6. **Pick the workflow per task**: Plan Mode for M-size or ambiguous tasks; Agent mode for S-size; `coach-researcher`/`coach-auditor` subagents for reading/research; `coach-implement` for code; `coach-verify` after. **D-10:** every code-writing task's brief must name a Cursor model (Composer family, e.g. `composer-2.5`) as implementer. If this session already is that model, it implements in this chat after the brief — do not launch a `composer-*` Task subagent. A non-Cursor session only plans/reviews and delegates coding via `Task` with that model.
7. **Completion criteria**: observable results (tests, eval numbers, demo steps), mapped to AC-/NFR- targets. Include a docs-sync step (`coach-docs-handoff`).
8. **Update TASKS.md** (IDs never reused; one `doing` at a time) and refresh PROJECT_STATUS next steps.

## Output
New/updated task rows + briefs in `TASKS.md`, dependency/ownership notes, recommended first task.

## Quality checks
- Every task cites requirement IDs and has a runnable verification.
- No task depends on an unapproved decision; no hidden architecture decisions inside tasks.
- Walking skeleton precedes breadth; risky items early.
- Sizes realistic; no task "implement module X" without sub-slices.

## Boundaries
No design changes, no code, no re-scoping. If a task reveals a design gap, create an architecture request instead of papering over it.
