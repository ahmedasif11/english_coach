# HANDOFF

> **Updated:** 2026-12-17 · **Phase:** PL account edit · **Next:** T-109 · **T-108 done**

## Project in one paragraph
Voice-first English coach; default `local-offline` profile is offline and free, `hosted` profile (D-14) serves web + Flutter Android. **Learner Model** is the only writer of observations, mastery, and profile memory (ADR-002). Stack: Ollama, local ASR/TTS, Postgres 16 (D-18), FastAPI + Next.js + Flutter (`mobile/`). Personal data in `~/.local/share/english_coach/` only.

## Where we are
**T-108 done:** account identity API — `GET/PATCH /me` (`display_email`, `auth_kind`, `created_at`), `POST /auth/password`. Coaching fields unchanged on `PUT /profile`. **T-109** Flutter Settings (You + Learning), **T-110** web Settings.

## Read order
1. `PROJECT_STATUS.md` → 2. this file → 3. `TASKS.md` (T-109 brief) → 4. ADR-032 · docs/06 screen 8

## Decisions that matter now
- **D-22 / ADR-032:** password accounts edit email (with current password) and password; Google read-only (`409 AUTH_KIND`).
- `local-offline`: GET/PATCH `/me` allowed; `DELETE /me` and `/me/*` stay 404.

## Gotchas
- Never log email or password. Wrong current password → same 401 message as login.
- Flutter SDK: `/home/ahmed-asif/develop/flutter/bin/flutter`.

## Immediate next steps
1. **T-109** Flutter `AccountScreen`: load GET `/me` + `/profile`; You + Learning sections; save via PATCH/PUT.
2. **T-110** web Settings same blocks above facts/export/delete.