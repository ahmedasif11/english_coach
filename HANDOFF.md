# HANDOFF

> **Updated:** 2026-12-18 · **Phase:** PL · **Next:** T-099 (owner) · **T-115 done** · History `analyzed` label fix

## Project in one paragraph
Voice-first English coach; default `local-offline` profile is offline and free, `hosted` profile (D-14) serves web + Flutter Android. **Learner Model** is the only writer of observations, mastery, and profile memory (ADR-002). Stack: Ollama, local ASR/TTS, Postgres 16 (D-18), FastAPI + Next.js + Flutter (`mobile/`). Personal data in `~/.local/share/english_coach/` only.

## Where we are
**T-115 done.** Follow-up: History used `status.contains('analy')`, so **`analyzed` showed as Analysing**. Exact statuses now. Leftover practice session 16 for the owner account was `active` (run 5, subject-verb); that caused 409 on Practise this. Start this instead 422 because the API process was started before T-115 (`replace_active` forbidden). Session 16 abandoned in DB; API restarted.

## Read order
1. `PROJECT_STATUS.md` → 2. this file → 3. `TASKS.md` (**T-099** brief)

## Decisions that matter now
- **D-23 / ADR-033:** pause / continue / abandon; no concurrent sessions; no “abandoned” in UI copy.
- **D-21:** Google Sign-In; logout must use the same `GoogleSignIn` as the GIS button.
- **D-22 / ADR-032:** identity on `/me`; coaching on `PUT /profile`.

## Gotchas
- Flutter Chrome must **hot-restart** (`R`) after History/Review status fix (`149e618`) and after any Talk/practice change.
- Restart `./scripts/run` after session-handoff API changes or `replace_active` is 422.

## Immediate next steps
1. **T-099** — owner weekly review / P4 exit.
2. Smoke: start Talk, leave, start a scenario → Continue or Start this instead; Finish still analyses.
