# HANDOFF

> **Updated:** 2026-12-18 · **Phase:** PL · **Next:** T-099 (owner) · **T-114 done**

## Project in one paragraph
Voice-first English coach; default `local-offline` profile is offline and free, `hosted` profile (D-14) serves web + Flutter Android. **Learner Model** is the only writer of observations, mastery, and profile memory (ADR-002). Stack: Ollama, local ASR/TTS, Postgres 16 (D-18), FastAPI + Next.js + Flutter (`mobile/`). Personal data in `~/.local/share/english_coach/` only.

## Where we are
**T-114 done:** Practice Leave calls `/end` then pops (Flutter) or navigates to Today (web). Re-opening **Practise this** for the same concept resumes the active run when `POST /practice/runs` returns 409 with `run_id`. **Previous** uses `POST …/advance` `{action: back}` while `can_go_back` is true (before any item submission). Typed items use `TextEditingController`; empty submit shows an inline error.

## Read order
1. `PROJECT_STATUS.md` → 2. this file → 3. `TASKS.md` (**T-099** brief)

## Decisions that matter now
- **D-21:** Google Sign-In; logout must `signOut`/`disconnect` the **same** `GoogleSignIn` as the GIS button.
- **D-22 / ADR-032:** identity on `/me`; coaching on `PUT /profile`.

## Gotchas
- `SESSION_ACTIVE` and `REVIEW_NOT_READY` may include additive top-level JSON fields (OpenAPI snapshot not regenerated).
- Flutter Chrome Talk TTS needs Web Audio (T-112); hot-restart after practice changes.

## Immediate next steps
1. **T-099** — owner weekly review / P4 exit (see `TASKS.md`).
2. Smoke Review → Practise this → MCQ → typed item → Leave and re-open same concept (resume, no fresh diagnose).