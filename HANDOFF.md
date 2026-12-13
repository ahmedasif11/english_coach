# HANDOFF

> **Updated:** 2026-12-13 · **Phase:** P4 code in, exit open · **Next:** T-099 · **P2** T-081 open · **PL** T-055 open

## Project in one paragraph
Voice-first English coach; default `local-offline` profile is offline and free, `hosted` profile (D-14) serves web + Flutter Android. **Learner Model** is the only writer of observations, mastery, and profile memory (ADR-002). Stack: Ollama, local ASR/TTS, Postgres 16 (D-18), FastAPI + Next.js + Flutter (`mobile/`). Personal data in `~/.local/share/english_coach/` only.

## Where we are
**T-103 done** (commit pending). Multi-user fix: `app.state.learner` is no longer pinned to the auto local user, so **Today** (`GET /api/v1/plan/today`) returns 200 for any signed-in account. Profile facts still use per-request `learner_for_request`. **T-102** and **T-091…T-098** stay done. **T-099** is not run.

## Read order
1. `PROJECT_STATUS.md` → 2. this file → 3. `TASKS.md` (T-103, T-099) → 4. DECISIONS section C 2026-12-13 multi-user log line

## Decisions that matter now
- **Owner 2026-12-13 (log):** product is multi-user; `local-offline` stays single-user local model runner; shared services must follow the signed-in `user_id` (T-103).
- **D-19:** email + password accounts; Google button unwired on login.
- Do not flip `reviewed_by_owner`.

## Gotchas
- Restart `./scripts/run` so migration 011 runs if the DB predates T-102.
- Second account on **Today**: if you still see 404, pull T-103 and restart the API.
- Full pytest: **890** passed, **2** failed on tests that stop Alembic before 011 (`password_hash` column) — fix those tests separately if you care about partial-migration coverage.
- Flutter SDK: `/home/ahmed-asif/develop/flutter/bin/flutter`.

## Immediate next steps
1. Sign up a second user and open **Today** — should load a plan.
2. **T-099 / owner:** Words, Scenarios, Timed talk, Week exit ratings.
3. **T-081** card review. **T-055** device Talk over TLS.