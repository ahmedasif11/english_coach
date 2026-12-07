# HANDOFF

> **Updated:** 2026-12-07 · **Phase:** P1 (owner exit open) + **PL Platform** (D-14, in progress) · **P0 exit:** D-13 · **T-053:** done (`b9f712a`)

## Project in one paragraph
Voice-first English coach; default `local-offline` profile is offline and free, `hosted` profile (D-14, phase PL) serves web + Flutter Android with per-role providers (local or paid API). **Learner Model** (evidence → mastery) is the only state writer. **Conversation** (no live correction) + **Practice** (P2). Stack: Ollama, local ASR/TTS, Postgres 16 (D-18), FastAPI + Next.js static export (D-11/ADR-014). Personal data in `~/.local/share/english_coach/` only. HW: i5-11320H, 14 GB RAM, CPU.

## Where we are
**T-053 done** (`b9f712a`): `bash scripts/compose_smoke` exits 0 `[M]`. One app image, Postgres on `127.0.0.1:5434`, MinIO, and Caddy on `https://127.0.0.1:8443`. Migrate exits 0, then `/api/v1/health` is `profile` `hosted` and `/api/v1/health/ready` is ready, on HTTP and HTTPS. No application code change. Dev database `english-coach-pg` on 5433 was left running.

Session 18 (2026-11-24, offline **owner-stated**): first-audio p50 **5114 ms** `[M]` (n=17). Job 7 **579 s**. Numbers: `evals/reports/t034-session18-2026-11-24.md`.

## Read order
1. `PROJECT_STATUS.md` → 2. this file → 3. `TASKS.md` **T-058** brief → 4. D-15 and D-18 → 5. doc 07 §9 hosting row and doc 11 §6.

## Decisions that matter now
- **D-14:** `local-offline` must stay free, local, and loopback. D-15, D-16, D-17 accepted. **D-18:** local Postgres.
- **D-10:** application code is written by a Cursor Composer model.
- **T-053:** database host stays loopback (`network_mode: host`, Postgres published on `127.0.0.1:5434`). Do not `compose down` the dev container `english-coach-pg`. Official `minio/minio` pull was denied; the stack uses `bitnamilegacy/minio:2024.11.7`.
- **T-052:** do not load Google's script. Hosted UI is a separate static build (`NEXT_PUBLIC_API_BASE`). Unversioned `/api` and `/ws/session/{id}` stay for old clients.
- **T-051:** blob secrets are env only. No endpoint means files, including on hosted. Live Talk audio is still a file.
- **T-050:** set `ENGLISH_COACH_EMBED_WORKER=0` on hosted API processes and run `backend.worker` beside them.
- **T-034:** the 20-flag week and delete-all are still open. **T-031:** do not invent model SHA-256 hashes.
- **D-13:** no pronunciation stage 9 in P1.

## Gotchas
- **DB (D-18):** Postgres 16 container `english-coach-pg` on `127.0.0.1:5433`. Hosted Compose uses **5434**. `database_url` must stay loopback in both profiles. `app.sqlite` is a read-only archive.
- The app image must contain `evals/gec_taxonomy.json`. Grammar imports it at startup. Speech and pron groups stay out of the image.
- Docker in this environment needs `DOCKER_CONTEXT=default` when the desktop socket is missing. `scripts/compose_smoke` falls back to that context.
- `backend/app/` is stale. Edit `backend/` only. Contract tests fail if `app.openapi()` or `contracts/ws.v1.json` drift, or if generated clients drift from `scripts/gen_api_clients.py`.
- Root `.gitignore` uses `/audio/` so `backend/audio/` is tracked. Do not commit `deploy/env`.
- Do not log blob secrets or auth tokens. Tests must mock `httpx`; do not call a real bucket or Google.

## Immediate next steps
1. Composer implements **T-058** from the brief (backup, app DB role, CI image build, `docs/deploy.md`). `bash scripts/compose_smoke` must still exit 0.
2. **T-054** (Flutter) is also unblocked.
3. Owner: rate 20 confirmed flags over the week (valid / not / ASR).
