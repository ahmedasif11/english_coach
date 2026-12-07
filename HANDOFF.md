# HANDOFF

> **Updated:** 2026-12-07 · **Phase:** P1 (owner exit open) + **PL Platform** (D-14, in progress) · **P0 exit:** D-13 · **T-050:** done (`a26ef8c`, `dc0440b`)

## Project in one paragraph
Voice-first English coach; default `local-offline` profile is offline and free, `hosted` profile (D-14, phase PL) serves web + Flutter Android with per-role providers (local or paid API). **Learner Model** (evidence → mastery) is the only state writer. **Conversation** (no live correction) + **Practice** (P2). Stack: Ollama, local ASR/TTS, Postgres 16 (D-18), FastAPI + Next.js static export (D-11/ADR-014). Personal data in `~/.local/share/english_coach/` only. HW: i5-11320H, 14 GB RAM, CPU.

## Where we are
**T-050 done** (`a26ef8c`, `dc0440b`): `python -m backend.worker` claims jobs (`FOR UPDATE SKIP LOCKED`). `python -m backend.migrate` upgrades to head. `hosted` does not migrate on API start; `GET /api/health/ready` is 503 until head. `local-offline` still embeds the worker (`ENGLISH_COACH_EMBED_WORKER` default true) and migrates on start. One live socket per user (advisory lock class 8401 + `live_slot`); same user again is `SESSION_BUSY`. Idempotency is `idempotency_record` (migration 005). Retention interval default 86400 s `[E]`, and still sweeps after analysis. Suite **589** passed + 1 skipped `[M]`; ruff clean.

Session 18 (2026-11-24, offline **owner-stated**): first-audio p50 **5114 ms** `[M]` (n=17). Job 7 **579 s**. Numbers: `evals/reports/t034-session18-2026-11-24.md`.

## Read order
1. `PROJECT_STATUS.md` → 2. this file → 3. `TASKS.md` **T-051** → 4. ADR-019 → 5. doc 09 §7 storage and doc 07 §9 process row.

## Decisions that matter now
- **D-14:** `local-offline` must stay free, local, and loopback. D-15, D-16, D-17 accepted. **D-18:** local Postgres.
- **D-10:** application code is written by a Cursor Composer model.
- **T-050:** set `ENGLISH_COACH_EMBED_WORKER=0` on hosted API processes and run `backend.worker` beside them. Containers are T-053.
- **T-034:** the 20-flag week and delete-all are still open. **T-031:** do not invent model SHA-256 hashes.
- **D-13:** no pronunciation stage 9 in P1.

## Gotchas
- **DB (D-18):** Postgres 16 container `english-coach-pg` on `127.0.0.1:5433`. `app.sqlite` is a read-only archive. Apply migration 005 before a hosted worker (`python -m backend.migrate`).
- `backend/app/` is stale. Edit `backend/` only. Next.js still uses unversioned `/api` (T-052).
- A hosted API booted on an empty database still runs lifespan queries and will fail before `/health/ready`. Migrate first, or boot only when revision 004+ exists (ready stays 503 until 005).
- Contract tests fail if `app.openapi()` or `contracts/ws.v1.json` drift.
- Root `.gitignore` uses `/audio/` so `backend/audio/` (ingest package) is tracked; the privacy test allows that prefix. Data-dir `audio/` stays ignored.
- Multipart upload uses a small in-tree parser (no `python-multipart` dependency).

## Immediate next steps
1. **T-051** per `TASKS.md` (T-052 is also unblocked).
2. Owner: rate 20 confirmed flags over the week (valid / not / ASR).
