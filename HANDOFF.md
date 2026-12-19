# HANDOFF

> **Updated:** 2026-12-19 · **Phase:** PL · **Next:** T-099 (owner) · **T-118 done** · transform + retry submit

## Project in one paragraph
Voice-first English coach; default `local-offline` profile is offline and free, `hosted` profile (D-14) serves web + Flutter Android. **Learner Model** is the only writer of observations, mastery, and profile memory (ADR-002). Stack: Ollama, local ASR/TTS, Postgres 16 (D-18), FastAPI + Next.js + Flutter (`mobile/`). Personal data in `~/.local/share/english_coach/` only.

## Where we are
**T-118 done.** Transform practice items that implied a hidden source line now ship `incorrect_sentence` on `GET …/next` (with G3 category in seeds only). Retry no longer hides Submit on Flutter; try ladder survives `get_step` for the same item. Labelled “Fix this sentence” on error-spot and transform in Flutter + web.

## Read order
1. `PROJECT_STATUS.md` → 2. this file → 3. `TASKS.md` (**T-099** brief)

## Decisions that matter now
- **D-23 / ADR-033:** pause / continue / abandon; no concurrent sessions; no “abandoned” in UI copy.
- **D-21:** Google Sign-In; logout must use the same `GoogleSignIn` as the GIS button.
- **D-22 / ADR-032:** identity on `/me`; coaching on `PUT /profile`.

## Gotchas
- Flutter Chrome must **hot-restart** (`R`) after practice/Talk changes.
- Restart `./scripts/run` after session-handoff API changes or `replace_active` is 422.
- Long practice item + feedback may push Submit below the fold (scroll in UI).

## Immediate next steps
1. **T-099** — owner weekly review / P4 exit.
2. Smoke SVA **transform** on Flutter: see labelled source sentence; wrong twice → hint; correct submit on retry without Clear.