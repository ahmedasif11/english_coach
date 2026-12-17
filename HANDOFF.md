# HANDOFF

> **Updated:** 2026-12-17 · **Phase:** PL account edit · **Next:** T-110 · **T-109 done**

## Project in one paragraph
Voice-first English coach; default `local-offline` profile is offline and free, `hosted` profile (D-14) serves web + Flutter Android. **Learner Model** is the only writer of observations, mastery, and profile memory (ADR-002). Stack: Ollama, local ASR/TTS, Postgres 16 (D-18), FastAPI + Next.js + Flutter (`mobile/`). Personal data in `~/.local/share/english_coach/` only.

## Where we are
**T-109 done:** Flutter Settings shows You (name, email, password) and Learning (L1, goal, accent, level, minutes, interests). Password accounts PATCH `/me` and POST `/auth/password`; Google email is read-only. Sign-out and typed DELETE stay. `flutter test` **57** `[M]`. No device run. **T-110** web Settings still open.

## Read order
1. `PROJECT_STATUS.md` → 2. this file → 3. `TASKS.md` (T-110 brief) → 4. ADR-032 · docs/06 screen 8

## Decisions that matter now
- **D-22 / ADR-032:** identity on `/me`; coaching on `PUT /profile`.
- `local-offline`: GET/PATCH `/me` allowed; DELETE `/me` 404.

## Gotchas
- Display name is saved with **Save profile** (PUT `/profile`), not Update email.
- Flutter SDK: `/home/ahmed-asif/develop/flutter/bin/flutter`. Hot-restart Settings to see T-109.

## Immediate next steps
1. **T-110** web `/settings/` You + Learning (same fields as Flutter).
2. Owner: open Settings in the running Flutter Chrome app.
