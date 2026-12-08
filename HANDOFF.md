# HANDOFF

> **Updated:** 2026-12-08 · **Phase:** P1 (owner exit open) + **PL Platform** (D-14, T-055 open) · **P0 exit:** D-13

## Project in one paragraph
Voice-first English coach; default `local-offline` profile is offline and free, `hosted` profile (D-14, phase PL) serves web + Flutter Android with per-role providers (local or paid API). **Learner Model** (evidence → mastery) is the only state writer. **Conversation** (no live correction) + **Practice** (P2). Stack: Ollama, local ASR/TTS, Postgres 16 (D-18), FastAPI + Next.js static export (D-11/ADR-014) + Flutter Android (`mobile/`). Personal data in `~/.local/share/english_coach/` only. HW: i5-11320H, 14 GB RAM, CPU.

## Where we are
**T-060 is done.** Hosted `DELETE /api/me` and `/api/v1/me` are covered in `backend/tests/unit/test_auth.py`: **14** passed `[M]` 2026-12-08, ruff clean. No product change. **T-055 is not closed.** Evidence: `evals/reports/t055-pl-exit-2026-12-08.md`. Full suite was **599** passed, **1** skipped `[M]` before these six cases; this session re-ran `test_auth.py` only. Locked evals PASS (precision **0.8795**). Frontend **79**, Flutter **14**.

Session 18 (2026-11-24, offline **owner-stated**): first-audio p50 **5114 ms** `[M]` (n=17). Job 7 **579 s**.

## Read order
1. `PROJECT_STATUS.md` → 2. this file → 3. `TASKS.md` **T-061** → 4. `evals/reports/t055-pl-exit-2026-12-08.md`.

## Decisions that matter now
- **D-14:** `local-offline` stays free, local, and loopback. D-15, D-16, D-17 accepted. **D-18:** local Postgres.
- **T-055:** do not mark PL exited. Next code: **T-061**. Still open after that: device Talk → Review over TLS, load test, scripted Compose session, usage metering and spend alerts, Play Store submission.
- **T-034:** the 20-flag week and delete-all are still open. **D-13:** no pronunciation stage 9 in P1.

## Gotchas
- **DB (D-18):** `english-coach-pg` on `127.0.0.1:5433`. Hosted Compose uses **5434**.
- `backend/app/` is stale. Edit `backend/` only. Do not commit `deploy/env`, backup files, or `mobile/build/`.
- Untracked eval reports from 2026-12-07 (14-04 and 14-05) and an untracked `Untitled` file were already in the tree. Leave them out of commits.
- Flutter is at `/home/ahmed-asif/develop/flutter/bin/flutter`. Empty `API_BASE` shows an error.

## Immediate next steps
1. **T-061** (Composer) — two-user HTTP tests for review, jobs, audio, turn upload, and facts. Scope a handler only if the new test shows a leak (`JobRunner.get` is unscoped today).
2. **T-055** stays open after that: device Talk → Review over TLS, load test, scripted Compose session, usage metering, Play Store. Owner: T-034 week audit.
