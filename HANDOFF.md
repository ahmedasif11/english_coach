# HANDOFF

> **Updated:** 2026-12-17 · **Phase:** PL · **Next:** T-099 (owner) · **T-111 done**

## Project in one paragraph
Voice-first English coach; default `local-offline` profile is offline and free, `hosted` profile (D-14) serves web + Flutter Android. **Learner Model** is the only writer of observations, mastery, and profile memory (ADR-002). Stack: Ollama, local ASR/TTS, Postgres 16 (D-18), FastAPI + Next.js + Flutter (`mobile/`). Personal data in `~/.local/share/english_coach/` only.

## Where we are
**T-111 done.** Flutter **Log out** / **Sign out** disconnects the shared GIS instance, revokes refresh, then shows SignInScreen (`flutter test` **65** `[M]`). Prior T-110 web Settings still done.

## Read order
1. `PROJECT_STATUS.md` → 2. this file → 3. `TASKS.md` (**T-099** brief)

## Decisions that matter now
- **D-21:** Google Sign-In; logout must `signOut`/`disconnect` the **same** `GoogleSignIn` as the GIS button.
- **D-22 / ADR-032:** identity on `/me`; coaching on `PUT /profile`.

## Gotchas
- Flutter Chrome must **hot restart** (`R`) to pick up T-111; hot reload may keep the old GIS instance.
- Display name is saved with **Save profile** (PUT `/profile`), not Update email.
- Local backend Origin allows Flutter `http://127.0.0.1:8080` for auth; other origins may still fail.

## Immediate next steps
1. **T-099** — owner weekly review / P4 exit (see `TASKS.md`).
2. After Flutter hot restart, Log out from Today and confirm **Log in to continue** stays up.
