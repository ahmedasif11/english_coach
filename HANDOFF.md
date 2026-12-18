# HANDOFF

> **Updated:** 2026-12-18 · **Phase:** PL · **Next:** T-099 (owner) · **T-113 done**

## Project in one paragraph
Voice-first English coach; default `local-offline` profile is offline and free, `hosted` profile (D-14) serves web + Flutter Android. **Learner Model** is the only writer of observations, mastery, and profile memory (ADR-002). Stack: Ollama, local ASR/TTS, Postgres 16 (D-18), FastAPI + Next.js + Flutter (`mobile/`). Personal data in `~/.local/share/english_coach/` only.

## Where we are
**T-113 done:** Review screens no longer hit raw GET for review (401 refresh fixed). While analysis runs, Review shows the same percent-style loading as Talk. Missing/deleted sessions show “This report was deleted or doesn't exist” with no Retry.

## Read order
1. `PROJECT_STATUS.md` → 2. this file → 3. `TASKS.md` (**T-099** brief)

## Decisions that matter now
- **D-21:** Google Sign-In; logout must `signOut`/`disconnect` the **same** `GoogleSignIn` as the GIS button.
- **D-22 / ADR-032:** identity on `/me`; coaching on `PUT /profile`.

## Gotchas
- `REVIEW_NOT_READY` is still HTTP 404 with extra `progress` / `job_id` fields (additive; OpenAPI not regenerated).
- Real auth failure after failed refresh still routes to sign-in — do not treat as “deleted report”.

## Immediate next steps
1. **T-099** — owner weekly review / P4 exit (see `TASKS.md`).
2. Smoke Review during an active analyze job on web + Flutter; confirm percent and no token Retry loop on deleted session.