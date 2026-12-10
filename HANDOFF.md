# HANDOFF

> **Updated:** 2026-12-10 · **Phase:** P2 (**T-081** open, not closed) + **PL** (T-055 open) · **Next code:** T-082

## Project in one paragraph
Voice-first English coach; default `local-offline` profile is offline and free, `hosted` profile (D-14) serves web + Flutter Android. **Learner Model** is the only writer of observations, mastery, and profile memory (ADR-002). Stack: Ollama, local ASR/TTS, Postgres 16 (D-18), FastAPI + Next.js + Flutter (`mobile/`). Personal data in `~/.local/share/english_coach/` only.

## Where we are
**T-081 evidence** is `evals/reports/t081-p2-exit-2026-12-10.md`. Phase stays open. AC-6 unit test and the simulated learner passed. Locked evals replayed PASS `[M]` (precision 0.8795). Frontend 86 and Flutter 19 passed. Full pytest that run: **2 failed, 759 passed, 1 skipped**. **T-083** then cleared the single-writer failure (1 passed `[M]`). The ready-route failure remains. Eight cards still have `reviewed_by_owner: false`. Two weeks of real use have no owner report. Playwright is absent.

## Read order
1. `PROJECT_STATUS.md` → 2. this file → 3. `TASKS.md` brief **T-082** → 4. `backend/tests/unit/test_runtime_split.py` (`test_hosted_ready_requires_migrations`).

## Decisions that matter now
- **P2:** approved. Code tasks: `composer-2.5` (D-10). T-082 is the next code task. T-081 adds no features and is not done.
- **T-083:** `Recommendation(` is allowed in `planner/`; `PracticeRun(` is allowed in `practice/`. Observations, mastery, and profile memory stay in `learner/` (ADR-002, doc 10 §4 and §11.1).
- **Planner:** no LLM. Item status values are `open | accepted | skipped | done | expired`.
- **Cards:** mastery fold still ignores card-derived evidence until the owner sets `reviewed_by_owner`. That flag stays false until the owner edits it.

## Gotchas
- Do not flip `reviewed_by_owner` in code.
- Do not render card `incorrect`, `fix`, or `keyed` in the client.
- Do not stage `mobile/android/build.gradle.kts` (owner compileSdk bump), `Untitled`, or stray `evals/reports/p1-eval-*` dumps. The T-081 evidence file and the harness report it cites are the ones from this run.
- Hosted lifespan calls `sync_concepts` before the ready check, so revision 004 crashes on `concept.card_path`.
- Flutter SDK: `/home/ahmed-asif/develop/flutter/bin/flutter`.

## Immediate next steps
1. **T-082** — `composer-2.5`. Make `test_hosted_ready_requires_migrations` pass. Do not close T-081 or T-055.
2. **Owner:** read the eight cards, then set `reviewed_by_owner`; use Practice for two weeks and report whether three concepts moved Needs practice → Improving.
3. **T-055** (owner): device Talk → Review; Compose smoke when Docker is up.
