# HANDOFF

> **Updated:** 2026-12-11 · **Phase:** P2 (**T-081** open, not closed) + **PL** (T-055 open) · **Next code:** none queued · **Next phase:** P4 planned (gate 1 pending)

## Project in one paragraph
Voice-first English coach; default `local-offline` profile is offline and free, `hosted` profile (D-14) serves web + Flutter Android. **Learner Model** is the only writer of observations, mastery, and profile memory (ADR-002). Stack: Ollama, local ASR/TTS, Postgres 16 (D-18), FastAPI + Next.js + Flutter (`mobile/`). Personal data in `~/.local/share/english_coach/` only.

## Where we are
**T-082 done:** `backend/main.py` lifespan runs `sync_concepts` only when `schema_at_head`, so a hosted DB behind Alembic head no longer hits `concept.card_path` at startup; `test_hosted_ready_requires_migrations` passed `[M]` 2026-12-11. **T-081** evidence remains `evals/reports/t081-p2-exit-2026-12-10.md`; phase not closed. Eight cards still `reviewed_by_owner: false`. Two weeks of real use have no owner report. Playwright is absent. **T-083** single-writer scan is done.

## Read order
1. `PROJECT_STATUS.md` → 2. this file → 3. `TASKS.md` (**T-081** owner exit, **T-055** PL).

## Decisions that matter now
- **P2:** approved. T-081 adds no features and is not done.
- **Hosted migrate:** API does not migrate on start; `GET /api/health/ready` is 503 until head; concept mirror sync waits for head too.
- **Cards:** mastery fold still ignores card-derived evidence until the owner sets `reviewed_by_owner`.

## Gotchas
- Do not flip `reviewed_by_owner` in code.
- Do not render card `incorrect`, `fix`, or `keyed` in the client.
- Do not stage `mobile/android/build.gradle.kts`, `Untitled`, or stray `evals/reports/p1-eval-*` dumps.
- Flutter SDK: `/home/ahmed-asif/develop/flutter/bin/flutter`.

## Next phase (planned 2026-12-11, not approved)
**P4 — Vocabulary · Expression · Scenarios**, before P3 (S5 failed). Plan: ROADMAP P4 section; TASKS "Phase P4" (T-084…T-099, briefs for T-084…T-087); DECISIONS 2026-12-11. Gate 1 = owner approves the plan → T-084 (learning design), T-086 (spike S8), T-087 (spike S5b) may start. Gate 2 after T-085 → code. T-091/T-092 wait for the end of the T-081 two-week trial. Spike recordings for S5b stay in `~/.local/share/english_coach/recordings/s5/`; reports aggregate only.

## Immediate next steps
1. **Owner (T-081):** read the eight cards, set `reviewed_by_owner`; two weeks of Practice; optional full `uv run pytest -q`.
2. **Owner (T-055):** device Talk → Review; Compose smoke when Docker is up.
3. **Owner (P4 gate 1):** approve, trim, or veto the P4 plan.