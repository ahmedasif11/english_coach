# HANDOFF

> **Updated:** 2026-12-07 · **Phase:** P1 (owner exit open) + **PL Platform** (D-14, in progress) · **P0 exit:** D-13 · **T-052:** done (`1fbc0f4`)

## Project in one paragraph
Voice-first English coach; default `local-offline` profile is offline and free, `hosted` profile (D-14, phase PL) serves web + Flutter Android with per-role providers (local or paid API). **Learner Model** (evidence → mastery) is the only state writer. **Conversation** (no live correction) + **Practice** (P2). Stack: Ollama, local ASR/TTS, Postgres 16 (D-18), FastAPI + Next.js static export (D-11/ADR-014). Personal data in `~/.local/share/english_coach/` only. HW: i5-11320H, 14 GB RAM, CPU.

## Where we are
**T-052 done** (`1fbc0f4`): the Next.js app calls `/api/v1` and `/ws/v1` (hello, then mode; TTS audio is PCM after a 9-byte header). Empty `NEXT_PUBLIC_API_BASE` is the local build: launch token, same origin, FastAPI still serves `frontend/out`. A set base is the hosted build: bearer access token, refresh in `sessionStorage`, sign-in posts an ID token (no Google script). `hosted` `GET /` is 404. Suite **599** passed + 1 skipped `[M]`; frontend **79** tests `[M]`.

Session 18 (2026-11-24, offline **owner-stated**): first-audio p50 **5114 ms** `[M]` (n=17). Job 7 **579 s**. Numbers: `evals/reports/t034-session18-2026-11-24.md`.

## Read order
1. `PROJECT_STATUS.md` → 2. this file → 3. `TASKS.md` **T-053** brief → 4. D-15 and D-18 → 5. doc 07 §9 hosting row.

## Decisions that matter now
- **D-14:** `local-offline` must stay free, local, and loopback. D-15, D-16, D-17 accepted. **D-18:** local Postgres.
- **D-10:** application code is written by a Cursor Composer model.
- **T-052:** do not load Google's script. Hosted UI is a separate static build (`NEXT_PUBLIC_API_BASE`). Unversioned `/api` and `/ws/session/{id}` stay for old clients.
- **T-051:** blob secrets are env only. No endpoint means files, including on hosted. Live Talk audio is still a file.
- **T-050:** set `ENGLISH_COACH_EMBED_WORKER=0` on hosted API processes and run `backend.worker` beside them. Containers are T-053.
- **T-034:** the 20-flag week and delete-all are still open. **T-031:** do not invent model SHA-256 hashes.
- **D-13:** no pronunciation stage 9 in P1.

## Gotchas
- **DB (D-18):** Postgres 16 container `english-coach-pg` on `127.0.0.1:5433`. `database_url` must stay loopback in both profiles. `app.sqlite` is a read-only archive. Apply migration 005 before a hosted worker (`python -m backend.migrate`).
- `backend/app/` is stale. Edit `backend/` only. The web client imports path constants from `clients/ts/api_v1.ts`. `scripts/gen_api_clients.py` now emits `PATH_API_V1_AUTH_WS_TICKET` (the old `ws-ticket` identifier was invalid TS).
- A hosted API booted on an empty database still runs lifespan queries and will fail before `/health/ready`. Migrate first, or boot only when revision 004+ exists (ready stays 503 until 005).
- Contract tests fail if `app.openapi()` or `contracts/ws.v1.json` drift, or if the generated clients drift from `scripts/gen_api_clients.py`.
- Root `.gitignore` uses `/audio/` so `backend/audio/` (ingest package) is tracked; the privacy test allows that prefix. Data-dir `audio/` stays ignored.
- Multipart upload uses a small in-tree parser (no `python-multipart` dependency).
- Do not log `ENGLISH_COACH_BLOB_SECRET_ACCESS_KEY` or auth tokens. Tests must mock `httpx`; do not call a real bucket or Google.

## Immediate next steps
1. Composer implements **T-053** from the brief. The database host stays loopback (`network_mode: host`, Postgres on `127.0.0.1:5434`). Do not change `backend/`.
2. **T-058** after that smoke passes. **T-054** is also unblocked.
3. Owner: rate 20 confirmed flags over the week (valid / not / ASR).
