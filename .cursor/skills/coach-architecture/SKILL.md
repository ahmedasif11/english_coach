---
name: coach-architecture
description: Design and review English Coach system architecture - HLD, LLD, module boundaries, provider interfaces, database schema, REST/WebSocket API, AI and speech pipelines, model/RAM/latency budgets, security design, and ADRs. Use when designing or changing components, data model, APIs, pipelines, or when an implementation needs a design decision. Always consults approved requirements first; does not write application code.
---

# Coach Architecture

Owns **how the system is structured** (docs 07–11, ADRs in DECISIONS.md). Requirements come first; implementation follows this.

## Read first
Affected `FR-/NFR-` rows in `docs/04-requirements.md` → `DECISIONS.md` (ADRs, owner decisions) → the specific HLD/LLD section (`docs/07`, `08`, `09`, `10`) → `docs/03` §3–4 (RAM and latency budgets). If requirements are missing or unclear, hand back to `coach-requirements`.

## Workflow
1. **Frame**: restate the requirement IDs and quality drivers (profile: `local-offline` offline + RAM ≤6.5 GB live, or `hosted` multi-user/cost; latency, precision, single developer).
2. **Options**: ≥2 viable designs. For each: RAM/latency impact, offline/licence fit, complexity, testability, migration cost. Prefer the simplest that meets NFRs.
3. **Check invariants** (must hold): Learner Model is the single writer of state; LLM proposes/code disposes; provider Protocols for ASR/LLM/TTS/GEC/VAD/Pronunciation; sequential heavy-model loading via ModelManager; `local-offline` has no outbound network and `hosted` only the provider allow-list (D-14); per-user scoping (ADR-018); engines don't import each other's internals.
4. **Decide** and write an ADR ([template](references/adr-template.md)) in `DECISIONS.md`; mark `NEEDS-OWNER` if it changes a boundary, stack, or approved decision.
5. **Update docs consistently in one pass**: HLD (07) → AI/speech (08) → data model (09) → LLD/API (10) → security (11) → testing (12) as affected. Keep P2+ at *outline* level until their phase starts.
6. **Review** against the [design checklist](references/design-checklist.md).
7. **Hand off**: list implementation impacts (modules, migrations, tests) for `coach-plan-tasks`.

## Outputs
ADR entry · consistent doc updates · interface/schema/API sketches in docs (not code) · impact list.

## Quality checks
- Every design element traces to an FR/NFR/ADR.
- RAM and latency budgets recomputed when models/stages change (show numbers, label `[E]`/`[M]`).
- Migration and rollback considered; data privacy impact stated.
- Testability: how will this be verified (doc 12 layer)?
- No contradiction with docs 01/04/05 — if found, stop and escalate.

## Boundaries
No application code (interface sketches in docs only). Don't change requirements or teaching rules. Paid/cloud dependencies only as optional `hosted` providers behind ADR-016, never required by `local-offline`. Major changes need owner approval before implementation starts.
