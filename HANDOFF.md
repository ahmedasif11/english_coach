# HANDOFF

> **Updated:** 2026-12-13 · **Phase:** P4 code in, exit open · **Next:** T-099 · **P2** T-081 open · **PL** T-055 open

## Project in one paragraph
Voice-first English coach; default `local-offline` profile is offline and free, `hosted` profile (D-14) serves web + Flutter Android. **Learner Model** is the only writer of observations, mastery, and profile memory (ADR-002). Stack: Ollama, local ASR/TTS, Postgres 16 (D-18), FastAPI + Next.js + Flutter (`mobile/`). Personal data in `~/.local/share/english_coach/` only.

## Where we are
**T-102 done** (`6618412`). The first screen is log in with email and password. **Sign up with Google** does nothing. Sign up is email and password only. The password is a PBKDF2 hash on `user.password_hash` (migration 011, applied on next local start). **T-091…T-098** stay done. **T-099** is not run. No browser pass. Full pytest was not re-run.

## Read order
1. `PROJECT_STATUS.md` → 2. this file → 3. `TASKS.md` (T-102, then T-099) → 4. DECISIONS D-19 / ADR-029

## Decisions that matter now
- **D-19 (owner 2026-12-13):** email + password accounts. Google ID-token route (D-17) stays. The login Google button is not wired. No password reset.
- **Owner 2026-12-13:** P4 code before the T-081 trial ended. T-081 and T-055 stay open.
- Do not flip `reviewed_by_owner`.

## Gotchas
- Restart `./scripts/run` so migration 011 runs. Until then register fails.
- Web at `http://127.0.0.1:8765/` now requires log in before Setup. Refresh token is `sessionStorage` key `coach.refresh`.
- Flutter web on port 8080 is an allowed Origin. `local-offline` answers OPTIONS with 204 for that origin (`6778959`). Restart the server to pick it up.
- Do not commit CSVs/tsv from the data dir. Leave `mobile/android/build.gradle.kts`, `Untitled`, and stray `evals/reports/p1-eval-*` unstaged.
- Flutter SDK: `/home/ahmed-asif/develop/flutter/bin/flutter`.
- `lexicon_est_min` is 5 and `need.lexicon_due` is 0.6 in `config/app.yaml` `[E]`.

## Immediate next steps
1. Restart the app and create an account on the first screen.
2. **T-099 / owner:** Words, Scenarios, Timed talk, and Week; the exit ratings are still yours.
3. **T-081** card review. **T-055** device Talk over TLS.
