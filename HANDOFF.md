# HANDOFF

> **Updated:** 2026-12-08 · **Phase:** P1 (owner exit open) + **PL Platform** (D-14, in progress) · **P0 exit:** D-13 · **T-058:** done (`33c87e9`, `a800712`)

## Project in one paragraph
Voice-first English coach; default `local-offline` profile is offline and free, `hosted` profile (D-14, phase PL) serves web + Flutter Android with per-role providers (local or paid API). **Learner Model** (evidence → mastery) is the only state writer. **Conversation** (no live correction) + **Practice** (P2). Stack: Ollama, local ASR/TTS, Postgres 16 (D-18), FastAPI + Next.js static export (D-11/ADR-014). Personal data in `~/.local/share/english_coach/` only. HW: i5-11320H, 14 GB RAM, CPU.

## Where we are
**T-058 done** (`33c87e9`): `scripts/backup` encrypts a dump of hosted Postgres on `127.0.0.1:5434`. API and worker use `english_coach_app`; migrate uses superuser `coach`. CI builds the image only. Runbook: `docs/deploy.md`. `bash scripts/compose_smoke` exit 0 `[M]`. Decrypt of the smoke dump contains `alembic_version` `[M]`.

Session 18 (2026-11-24, offline **owner-stated**): first-audio p50 **5114 ms** `[M]` (n=17). Job 7 **579 s**. Numbers: `evals/reports/t034-session18-2026-11-24.md`.

## Read order
1. `PROJECT_STATUS.md` → 2. this file → 3. `TASKS.md` **Brief — T-054** → 4. D-14, D-17, ADR-017 → 5. `contracts/ws.v1.md` and doc 10 §10 API v1 / WS v1.

## Decisions that matter now
- **D-14:** `local-offline` must stay free, local, and loopback. D-15, D-16, D-17 accepted. **D-18:** local Postgres.
- **D-10:** application code is written by a Cursor Composer model.
- **T-058:** app role is created only on an empty hosted Postgres volume (`deploy/initdb/01-app-role.sh`). Passphrase is `ENGLISH_COACH_BACKUP_PASSPHRASE` and is never committed. Backup targets port **5434** only.
- **T-053:** database host stays loopback. Do not `compose down` the dev container `english-coach-pg`. Official `minio/minio` pull was denied; the stack uses `bitnamilegacy/minio:2024.11.7`.
- **T-054:** the generated Dart file does not analyze (`final required` on fields; nested schemas missing). The brief's first step fixes `_emit_dart` only. Sign-in is a pasted ID token. No Google SDK. Tokens stay in memory. Do not disable TLS checks.
- **T-052:** do not load Google's script. Hosted UI is a separate static build (`NEXT_PUBLIC_API_BASE`).
- **T-034:** the 20-flag week and delete-all are still open. **D-13:** no pronunciation stage 9 in P1.

## Gotchas
- **DB (D-18):** `english-coach-pg` on `127.0.0.1:5433`. Hosted Compose uses **5434**. An existing `english-coach-hosted` Postgres volume from T-053 has no app role until it is recreated or the role is granted by hand.
- The app image must contain `evals/gec_taxonomy.json`. Speech and pron groups stay out of the image.
- Docker needs `DOCKER_CONTEXT=default` when the desktop socket is missing. `scripts/compose_smoke` falls back to that context.
- `backend/app/` is stale. Edit `backend/` only. Do not commit `deploy/env` or backup files.
- Do not log blob secrets, auth tokens, or the backup passphrase.

## Immediate next steps
1. Composer implements **T-054** from **Brief — T-054** in `TASKS.md` (`mobile/`, Android only).
2. Owner: rate 20 confirmed flags over the week (valid / not / ASR).
