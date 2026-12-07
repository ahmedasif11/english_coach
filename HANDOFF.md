# HANDOFF

> **Updated:** 2026-12-07 · **Phase:** P1 (owner exit open) + **PL Platform** (D-14, in progress) · **P0 exit:** D-13 · **T-049:** brief written, code not landed

## Project in one paragraph
Voice-first English coach; default `local-offline` profile is offline and free, `hosted` profile (D-14, phase PL) serves web + Flutter Android with per-role providers (local or paid API). **Learner Model** (evidence → mastery) is the only state writer. **Conversation** (no live correction) + **Practice** (P2). Stack: Ollama, local ASR/TTS, Postgres 16 (D-18), FastAPI + Next.js static export (D-11/ADR-014). Personal data in `~/.local/share/english_coach/` only. HW: i5-11320H, 14 GB RAM, CPU.

## Where we are
**T-048 done** (see git log). Suite at that commit: **572** passed + 1 skipped `[M]`. **T-049 brief is in `TASKS.md`** (doing): `POST /api/v1/sessions/{id}/turns` decodes wav/ogg-opus/m4a to 16 kHz mono WAV via a file blob store; hosted `GET /audio/{id}` returns a 120 s HMAC URL. No ASR/LLM/TTS on that route. Real S3 stays T-051. Code not landed yet.

Session 18 (2026-11-24, offline **owner-stated**): first-audio p50 **5114 ms** `[M]` (n=17). Job 7 **579 s**. Numbers: `evals/reports/t034-session18-2026-11-24.md`.

## Read order
1. `PROJECT_STATUS.md` → 2. this file → 3. `TASKS.md` brief **T-049** → 4. ADR-017 → 5. doc 10 §10 API v1 paragraph and doc 09 §7 storage paragraph.

## Decisions that matter now
- **D-14:** `local-offline` must stay free, local, and loopback. D-15, D-16, D-17 accepted. **D-18:** local Postgres.
- **D-10:** application code is written by a Cursor Composer model. A non-Composer chat delegates.
- **T-048:** only `/api/v1/meta` (not `/api/meta`). Idempotency is in-process until T-050.
- **T-034:** the 20-flag week and delete-all are still open. **T-031:** do not invent model SHA-256 hashes.
- **D-13:** no pronunciation stage 9 in P1.

## Gotchas
- **DB (D-18):** Postgres 16 container `english-coach-pg` on `127.0.0.1:5433`. `app.sqlite` is a read-only archive.
- `backend/app/` is stale. Edit `backend/` only. Next.js still uses unversioned `/api` (T-052).
- Contract tests fail if `app.openapi()` or `contracts/ws.v1.json` drift; regenerate OpenAPI with the same `create_app` path as tests.
- Hosted sign-in (T-047): HMAC Google seam; no live Google fetch. `local-offline` launch token unchanged.

## Immediate next steps
1. Implement the **T-049** brief with `composer-2.5` (D-10), then docs handoff.
2. Owner: rate 20 confirmed flags over the week (valid / not / ASR).