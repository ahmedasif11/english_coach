# HANDOFF

> **Updated:** 2026-12-18 · **Phase:** PL · **Next:** T-099 (owner) · **T-116 done** · MCQ Continue submit

## Project in one paragraph
Voice-first English coach; default `local-offline` profile is offline and free, `hosted` profile (D-14) serves web + Flutter Android. **Learner Model** is the only writer of observations, mastery, and profile memory (ADR-002). Stack: Ollama, local ASR/TTS, Postgres 16 (D-18), FastAPI + Next.js + Flutter (`mobile/`). Personal data in `~/.local/share/english_coach/` only.

## Where we are
**T-116 done.** Flutter practice MCQ: choosing an option then **Continue** now POSTs that choice. T-114 had bound every item to a `TextEditingController`; `_submitItem` read `controller.text` first, so MCQ always looked empty. Submit now uses `_answer` when `choices` is non-empty (matches `_item` display). Widget + Vitest tests cover tap-and-continue and empty continue.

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
2. Smoke MCQ on Flutter Chrome: choose option → Continue → feedback (not “Choose an answer…”).