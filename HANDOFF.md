# HANDOFF

> **Updated:** 2026-12-08 · **Phase:** P1 (owner exit open) + **PL Platform** (D-14, T-055 open) · **P0 exit:** D-13

## Project in one paragraph
Voice-first English coach; default `local-offline` profile is offline and free, `hosted` profile (D-14, phase PL) serves web + Flutter Android with per-role providers (local or paid API). **Learner Model** (evidence → mastery) is the only state writer. **Conversation** (no live correction) + **Practice** (P2). Stack: Ollama, local ASR/TTS, Postgres 16 (D-18), FastAPI + Next.js static export (D-11/ADR-014) + Flutter Android (`mobile/`). Personal data in `~/.local/share/english_coach/` only. HW: i5-11320H, 14 GB RAM, CPU.

## Where we are
**T-061 is done.** `test_user_a_cross_user_review_jobs_audio_turns_facts` covers review, jobs, audio, v1 turn upload, and profile facts. **15** tests in `test_auth.py` passed `[M]` 2026-12-08; ruff clean. Product fix: `GET /api/jobs/{job_id}` scopes via `JobRunner.get(..., user_id=...)`. **T-055 is not closed.** Evidence: `evals/reports/t055-pl-exit-2026-12-08.md`.

## Read order
1. `PROJECT_STATUS.md` → 2. this file → 3. `TASKS.md` **T-055** exit gaps → 4. `evals/reports/t055-pl-exit-2026-12-08.md`.

## Decisions that matter now
- **D-14:** `local-offline` stays free, local, and loopback. D-15, D-16, D-17 accepted. **D-18:** local Postgres.
- **T-055:** do not mark PL exited. Still open: device Talk → Review over TLS, load test, scripted Compose session, usage metering and spend alerts, Play Store submission.
- **T-034:** the 20-flag week and delete-all are still open. **D-13:** no pronunciation stage 9 in P1.

## Gotchas
- **DB (D-18):** `english-coach-pg` on `127.0.0.1:5433`. Hosted Compose uses **5434**.
- `backend/app/` is stale. Edit `backend/` only. Do not commit `deploy/env`, backup files, or `mobile/build/`.
- Untracked eval reports from 2026-12-07 and an untracked `Untitled` file stay out of commits.
- `JobRunner.get` optional `user_id` is for HTTP only; internal WS polling still calls without it.

## Immediate next steps
1. **T-055** (owner + agent): device Talk → Review over TLS, load test, scripted Compose, metering, Play Store. No further T-061/T-060 code tasks.
2. Owner: T-034 week audit.