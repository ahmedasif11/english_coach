# HANDOFF

> **Updated:** 2026-12-17 · **Phase:** P4 code in, exit open · **Next:** T-099 · **T-107 done** (Flutter defaults baked)

## Project in one paragraph
Voice-first English coach; default `local-offline` profile is offline and free, `hosted` profile (D-14) serves web + Flutter Android. **Learner Model** is the only writer of observations, mastery, and profile memory (ADR-002). Stack: Ollama, local ASR/TTS, Postgres 16 (D-18), FastAPI + Next.js + Flutter (`mobile/`). Personal data in `~/.local/share/english_coach/` only.

## Where we are
**T-107 done:** Continue/Sign up with Google posts an ID token to `/api/v1/auth/google`. Flutter bakes `API_BASE=http://127.0.0.1:8765` and the Web OAuth client id (GIS meta in `mobile/web/index.html`). `--dart-define` still overrides. Tests `[M]`: pytest **37** (auth/offline/jwks), `flutter test` **49**. No live Google pass. **T-106** keystore restore still stands.

## Read order
1. `PROJECT_STATUS.md` → 2. this file → 3. `TASKS.md` (T-107) → 4. DECISIONS D-21 / ADR-031

## Decisions that matter now
- **D-21:** Google Sign-In is wired; D-19 dead-button clause amended. `/api/me` stays 404 on `local-offline`.
- **D-20:** Android refresh token in the OS keystore.
- Do not flip `reviewed_by_owner`.

## Gotchas
- API Google `aud` is `ENGLISH_COACH_GOOGLE_CLIENT_ID` from gitignored `.env` (`scripts/run` sources it). Flutter Web client id is compiled in `ApiConfig` (not the client secret).
- Chrome GIS: add **Authorized JavaScript origins** `http://127.0.0.1:8080` (and `http://localhost:8080`) on the Web OAuth client. Full Flutter restart (not hot reload) after `web/index.html` changes. Web must not pass `serverClientId` (plugin assert).
- Android OAuth client: package `com.example.english_coach_mobile` + debug SHA-1. Flutter SDK: `/home/ahmed-asif/develop/flutter/bin/flutter`.

## Immediate next steps
1. Google Cloud JS origins for `:8080`; full restart of the Chrome Flutter run.
2. **T-099 / owner:** Words, Scenarios, Timed talk, Week.
3. **T-081** card review. **T-055** device Talk over TLS.
