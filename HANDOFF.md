# HANDOFF

> **Updated:** 2026-12-11 · **Phase:** P2 (**T-081** open) + **PL** (T-055 open) · **P4 gate 1 approved** · **Next code:** none until gate 2

## Project in one paragraph
Voice-first English coach; default `local-offline` profile is offline and free, `hosted` profile (D-14) serves web + Flutter Android. **Learner Model** is the only writer of observations, mastery, and profile memory (ADR-002). Stack: Ollama, local ASR/TTS, Postgres 16 (D-18), FastAPI + Next.js + Flutter (`mobile/`). Personal data in `~/.local/share/english_coach/` only.

## Where we are
**P4 gate 1 approved** (owner: "approve the P4 plan"). Scope is unchanged from DECISIONS 2026-12-11. T-084 (learning design), T-086 (spike S8), and T-087 (spike S5b) may start. T-085 follows T-084 and T-086. **Gate 2** ("approve P4 for code") is still required after T-085. P2 is not closed (T-081). Eight cards still `reviewed_by_owner: false`. PL (T-055) stays open.

## Read order
1. `PROJECT_STATUS.md` → 2. this file → 3. `TASKS.md` (P4 briefs T-084, T-086, T-087; T-081 and T-055 stay open).

## Decisions that matter now
- **P4 gate 1:** ACCEPTED. Code stays blocked until gate 2.
- **P2:** T-081 adds no features and is not done. Cards count for mastery only after the owner sets `reviewed_by_owner`.
- **Hosted migrate:** API does not migrate on start; concept mirror sync waits for Alembic head.

## Gotchas
- Do not flip `reviewed_by_owner` in code.
- Do not render card `incorrect`, `fix`, or `keyed` in the client.
- Do not stage `mobile/android/build.gradle.kts`, `Untitled`, or stray `evals/reports/p1-eval-*` dumps.
- Spike recordings for S5b stay in `~/.local/share/english_coach/recordings/s5/`; reports aggregate only.
- Flutter SDK: `/home/ahmed-asif/develop/flutter/bin/flutter`. Spikes and code: `composer-2.5` (D-10).

## Immediate next steps
1. **T-084** (docs): P4 learning design in docs 05 and 04. FR-029 → P4, FR-061 → P5.
2. **T-086 / T-087** (`composer-2.5`): spike S8 (better-way rewrites) and spike S5b (re-score the 60 S5 takes).
3. **Owner (T-081):** read the eight cards; two weeks of Practice. **T-055:** device Talk → Review; Compose smoke when Docker is up.
