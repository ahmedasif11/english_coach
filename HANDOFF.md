# HANDOFF

> **Updated:** 2026-12-17 · **Phase:** PL account edit · **Next:** T-108 · **T-107 done**

## Project in one paragraph
Voice-first English coach; default `local-offline` profile is offline and free, `hosted` profile (D-14) serves web + Flutter Android. **Learner Model** is the only writer of observations, mastery, and profile memory (ADR-002). Stack: Ollama, local ASR/TTS, Postgres 16 (D-18), FastAPI + Next.js + Flutter (`mobile/`). Personal data in `~/.local/share/english_coach/` only.

## Where we are
**D-22 / ADR-032 designed.** Settings will edit coaching profile (`PUT /profile`) and password-account email/password (`GET/PATCH /me`, `POST /auth/password`). Google email is read-only. `DELETE /me` stays 404 on `local-offline`. **T-108 doing** (API). **T-109** Flutter UI, **T-110** web UI. **T-107** Google Sign-In still stands.

## Read order
1. `PROJECT_STATUS.md` → 2. this file → 3. `TASKS.md` (T-108 brief) → 4. D-22 / ADR-032 · docs/10 account paragraph · docs/06 screen 8

## Decisions that matter now
- **D-22:** in-app name/email/profile edit; GET/PATCH `/me` on `local-offline`.
- **ADR-032:** identity on `/me`; coaching fields stay on `/profile`.
- Do not flip `reviewed_by_owner`.

## Gotchas
- `GET /me/usage` must stay 404 on `local-offline` (only DELETE `/me` and `/me/*`).
- Never log email or password. Google `auth_kind` → 409 `AUTH_KIND` on email/password change.
- Flutter SDK: `/home/ahmed-asif/develop/flutter/bin/flutter`.

## Immediate next steps
1. **T-108** implementer `composer-2.5`: tests then GET/PATCH `/me` + password route + OpenAPI.
2. **T-109** Flutter Settings You + Learning.
3. **T-110** web Settings same blocks.
