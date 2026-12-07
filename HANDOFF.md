# HANDOFF

> **Updated:** 2026-12-07 · **Phase:** P1 (owner exit open) + **PL Platform** (D-14, in progress) · **P0 exit:** D-13 · **T-051:** done (`cbc7dce`)

## Project in one paragraph
Voice-first English coach; default `local-offline` profile is offline and free, `hosted` profile (D-14, phase PL) serves web + Flutter Android with per-role providers (local or paid API). **Learner Model** (evidence → mastery) is the only state writer. **Conversation** (no live correction) + **Practice** (P2). Stack: Ollama, local ASR/TTS, Postgres 16 (D-18), FastAPI + Next.js static export (D-11/ADR-014). Personal data in `~/.local/share/english_coach/` only. HW: i5-11320H, 14 GB RAM, CPU.

## Where we are
**T-051 done** (`cbc7dce`): hosted HTTP turn audio uses path-style S3 (`httpx` + SigV4) when `ENGLISH_COACH_BLOB_ENDPOINT`, bucket, and both keys are set. Keys are `audio/<user>/<session>/<idx>.wav`. `GET /audio/{id}` returns a 120 s presigned URL. `local-offline` stays on files and rejects a non-loopback blob host. Hosted with no blob endpoint still uses `FileBlobStore` and the HMAC `/file` URL. WebSocket audio, retention, and export still use data-dir files. Suite **598** passed + 1 skipped `[M]`; ruff clean.

Session 18 (2026-11-24, offline **owner-stated**): first-audio p50 **5114 ms** `[M]` (n=17). Job 7 **579 s**. Numbers: `evals/reports/t034-session18-2026-11-24.md`.

## Read order
1. `PROJECT_STATUS.md` → 2. this file → 3. `TASKS.md` **T-052** → 4. ADR-017 → 5. doc 10 API v1 paragraph and `frontend/` session client.

## Decisions that matter now
- **D-14:** `local-offline` must stay free, local, and loopback. D-15, D-16, D-17 accepted. **D-18:** local Postgres.
- **D-10:** application code is written by a Cursor Composer model.
- **T-051:** blob secrets are env only. No endpoint means files, including on hosted. Live Talk audio is still a file.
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
- Do not log `ENGLISH_COACH_BLOB_SECRET_ACCESS_KEY`. Tests must mock `httpx`; do not call a real bucket.

## Immediate next steps
1. **T-052** per `TASKS.md` (T-053 and T-054 are also unblocked).
2. Owner: rate 20 confirmed flags over the week (valid / not / ASR).
