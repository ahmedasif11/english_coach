# HANDOFF

> **Updated:** 2026-12-18 · **Phase:** PL · **Next:** T-099 (owner) · **T-117 done** · error-spot stimulus

## Project in one paragraph
Voice-first English coach; default `local-offline` profile is offline and free, `hosted` profile (D-14) serves web + Flutter Android. **Learner Model** is the only writer of observations, mastery, and profile memory (ADR-002). Stack: Ollama, local ASR/TTS, Postgres 16 (D-18), FastAPI + Next.js + Flutter (`mobile/`). Personal data in `~/.local/share/english_coach/` only.

## Where we are
**T-117 done.** Error-spot practice items now expose `incorrect_sentence` and `instructions` on `GET /practice/runs/{id}/next` (never hint or correct answers). Flutter and web render prompt → sentence → instructions → input. All sixteen P2 error-spot seeds have G4-safe hints for ladder rung 2.

## Read order
1. `PROJECT_STATUS.md` → 2. this file → 3. `TASKS.md` (**T-099** brief)

## Decisions that matter now
- **D-23 / ADR-033:** pause / continue / abandon; no concurrent sessions; no “abandoned” in UI copy.
- **D-21:** Google Sign-In; logout must use the same `GoogleSignIn` as the GIS button.
- **D-22 / ADR-032:** identity on `/me`; coaching on `PUT /profile`.

## Gotchas
- Flutter Chrome must **hot-restart** (`R`) after practice/Talk changes.
- Restart `./scripts/run` after session-handoff API changes or `replace_active` is 422.

## Immediate next steps
1. **T-099** — owner weekly review / P4 exit.
2. Smoke SVA practice on Flutter Chrome: after MCQ, see the incorrect sentence and instructions; wrong twice should show item hint.