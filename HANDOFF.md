# HANDOFF

> **Updated:** 2026-12-18 · **Phase:** PL · **Next:** T-099 (owner) · **T-115 done**

## Project in one paragraph
Voice-first English coach; default `local-offline` profile is offline and free, `hosted` profile (D-14) serves web + Flutter Android. **Learner Model** is the only writer of observations, mastery, and profile memory (ADR-002). Stack: Ollama, local ASR/TTS, Postgres 16 (D-18), FastAPI + Next.js + Flutter (`mobile/`). Personal data in `~/.local/share/english_coach/` only.

## Where we are
**T-115 done:** One live session per user. Leave without Finish **pauses** (`active`). Starting Talk, a scenario, practice, or timed talk while something else is active shows **Continue previous** or **Start this instead** (quietly ends the old session: `ended`, no analysis; practice run `abandoned`). Finish/End still reviews. Same-concept practice still resumes on 409.

## Read order
1. `PROJECT_STATUS.md` → 2. this file → 3. `TASKS.md` (**T-099** brief)

## Decisions that matter now
- **D-23 / ADR-033:** pause / continue / abandon; no concurrent sessions; no “abandoned” in UI copy.
- **D-21:** Google Sign-In; logout must use the same `GoogleSignIn` as the GIS button.
- **D-22 / ADR-032:** identity on `/me`; coaching on `PUT /profile`.

## Gotchas
- Flutter Chrome must **hot-restart** (`R`) to pick up T-115.
- `replace_active: "abandon"` on create; `POST /sessions/{id}/abandon` if you only discard.
- Same-concept practice still uses 409 extras (`run_id`), not the sheet.

## Immediate next steps
1. **T-099** — owner weekly review / P4 exit.
2. Smoke: start Talk, leave, start a scenario → Continue or Start this instead; Finish still analyses.
