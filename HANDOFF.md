# HANDOFF

> **Updated:** 2026-12-18 · **Phase:** PL · **Next:** T-099 (owner) · **T-112 done**

## Project in one paragraph
Voice-first English coach; default `local-offline` profile is offline and free, `hosted` profile (D-14) serves web + Flutter Android. **Learner Model** is the only writer of observations, mastery, and profile memory (ADR-002). Stack: Ollama, local ASR/TTS, Postgres 16 (D-18), FastAPI + Next.js + Flutter (`mobile/`). Personal data in `~/.local/share/english_coach/` only.

## Where we are
**T-112 done.** Flutter Chrome Talk was throwing `MissingPluginException` on `flutter_pcm_sound` (no web plugin) when starting with the microphone. Playback is now Web Audio (`WebPcmPlayback`); capture is still the `record` plugin. `flutter test` **67** `[M]`.

## Read order
1. `PROJECT_STATUS.md` → 2. this file → 3. `TASKS.md` (**T-099** brief)

## Decisions that matter now
- **D-21:** Google Sign-In; logout must `signOut`/`disconnect` the **same** `GoogleSignIn` as the GIS button.
- **D-22 / ADR-032:** identity on `/me`; coaching on `PUT /profile`.

## Gotchas
- Flutter Chrome must **hot restart** (`R`) to pick up T-112; hot reload is not enough for new playback files.
- Allow the microphone when Chrome prompts after **Start with microphone**.
- Local backend Origin allows Flutter `http://127.0.0.1:8080` for auth; other origins may still fail.

## Immediate next steps
1. Hot restart Flutter Chrome, tap Start with microphone, allow mic, confirm no `flutter_pcm_sound` error.
2. **T-099** — owner weekly review / P4 exit (see `TASKS.md`).
