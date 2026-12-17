# HANDOFF

> **Updated:** 2026-12-17 · **Phase:** PL account edit · **Next:** T-099 (owner) · **T-110 done**

## Project in one paragraph
Voice-first English coach; default `local-offline` profile is offline and free, `hosted` profile (D-14) serves web + Flutter Android. **Learner Model** is the only writer of observations, mastery, and profile memory (ADR-002). Stack: Ollama, local ASR/TTS, Postgres 16 (D-18), FastAPI + Next.js + Flutter (`mobile/`). Personal data in `~/.local/share/english_coach/` only.

## Where we are
**T-110 done.** Flutter follow-up: sign-out sends refresh token and always leaves the console; Settings accent dropdown no longer asserts; sign-up does not `pop` after `signedIn`. `flutter test` **62** `[M]`.

## Read order
1. `PROJECT_STATUS.md` → 2. this file → 3. `TASKS.md` (**T-099** brief) → 4. ADR-032 · docs/06 screen 8

## Decisions that matter now
- **D-22 / ADR-032:** identity on `/me`; coaching on `PUT /profile`.
- `local-offline`: GET/PATCH `/me` allowed; DELETE `/me` 404.

## Gotchas
- Display name is saved with **Save profile** (PUT `/profile`), not Update email.
- Flutter logout must POST `{refresh_token}` then always `signedOut()` (empty body was 422 and the console stayed up).
- Local backend Origin checks may block Flutter/web cross-origin unless origins match `run-dev.md`.

## Immediate next steps
1. **T-099** — owner weekly review / P4 exit (see `TASKS.md`).
2. Optional: open `http://127.0.0.1:8765/settings/` after `./scripts/run` to spot-check UI.