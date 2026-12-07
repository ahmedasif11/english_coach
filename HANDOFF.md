# HANDOFF

> **Updated:** 2026-12-07 · **Phase:** P1 (owner exit open) + **PL Platform** (D-14, in progress) · **P0 exit:** D-13 · **T-049:** done (`f86154b`)

## Project in one paragraph
Voice-first English coach; default `local-offline` profile is offline and free, `hosted` profile (D-14, phase PL) serves web + Flutter Android with per-role providers (local or paid API). **Learner Model** (evidence → mastery) is the only state writer. **Conversation** (no live correction) + **Practice** (P2). Stack: Ollama, local ASR/TTS, Postgres 16 (D-18), FastAPI + Next.js static export (D-11/ADR-014). Personal data in `~/.local/share/english_coach/` only. HW: i5-11320H, 14 GB RAM, CPU.

## Where we are
**T-049 done** (`f86154b`): `POST /api/v1/sessions/{id}/turns` decodes uploads to 16 kHz mono WAV (`FileBlobStore`); hosted `GET /api(/v1)/audio/{id}` returns a 120 s HMAC URL; `/api/v1/audio/{id}/file` serves bytes (no bearer). Unversioned turn POST is 404. WebSocket loop unchanged. Suite **581** passed + 1 skipped `[M]`; ruff clean. Real S3 stays **T-051**.

Session 18 (2026-11-24, offline **owner-stated**): first-audio p50 **5114 ms** `[M]` (n=17). Job 7 **579 s**. Numbers: `evals/reports/t034-session18-2026-11-24.md`.

## Read order
1. `PROJECT_STATUS.md` → 2. this file → 3. `TASKS.md` **T-050** → 4. ADR-017 → 5. doc 10 §10 API v1 and doc 09 §3/§7 storage.

## Decisions that matter now
- **D-14:** `local-offline` must stay free, local, and loopback. D-15, D-16, D-17 accepted. **D-18:** local Postgres.
- **D-10:** application code is written by a Cursor Composer model.
- **T-048:** only `/api/v1/meta` (not `/api/meta`). Idempotency is in-process until T-050.
- **T-034:** the 20-flag week and delete-all are still open. **T-031:** do not invent model SHA-256 hashes.
- **D-13:** no pronunciation stage 9 in P1.

## Gotchas
- **DB (D-18):** Postgres 16 container `english-coach-pg` on `127.0.0.1:5433`. `app.sqlite` is a read-only archive.
- `backend/app/` is stale. Edit `backend/` only. Next.js still uses unversioned `/api` (T-052).
- Contract tests fail if `app.openapi()` or `contracts/ws.v1.json` drift; regenerate OpenAPI with the same `create_app` path as tests.
- Root `.gitignore` uses `/audio/` so `backend/audio/` (ingest package) is tracked; data-dir `audio/` stays ignored.
- Multipart upload uses a small in-tree parser (no `python-multipart` dependency).

## Immediate next steps
1. **T-050** per `TASKS.md`.
2. Owner: rate 20 confirmed flags over the week (valid / not / ASR).