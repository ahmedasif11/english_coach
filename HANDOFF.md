# HANDOFF

> **Updated:** 2026-12-08 · **Phase:** P1 (owner exit open) + **PL Platform** (D-14, T-055 open) · **P0 exit:** D-13

## Project in one paragraph
Voice-first English coach; default `local-offline` profile is offline and free, `hosted` profile (D-14, phase PL) serves web + Flutter Android with per-role providers (local or paid API). **Learner Model** (evidence → mastery) is the only state writer. Stack: Ollama, local ASR/TTS, Postgres 16 (D-18), FastAPI + Next.js static export (D-11/ADR-014) + Flutter Android (`mobile/`). Personal data in `~/.local/share/english_coach/` only.

## Where we are
**T-063 is done.** ADR-021: migration **006** `usage`; hosted conversation LLM writes token rows only for non-loopback providers that return `Usage` (loopback, `fake`, and `local-offline` write nothing). Session wall-clock cap default **600 s** (`ENGLISH_COACH_SESSION_CAP_S`; `0` off) — HTTP turn upload **409**, WS `SESSION_CAP_EXCEEDED` error frame, no new learner turn row. `GET /api/v1/me/usage` (bearer, hosted only) returns `tokens_today` and `alert`; one warning log per user per UTC day over `ENGLISH_COACH_USAGE_ALERT_TOKENS` (default 100000 `[E]`). **8** unit tests `[M]`; ruff clean. **T-055 not closed.** **`compose_smoke` was not re-run** (Docker down).

## Read order
1. `PROJECT_STATUS.md` → 2. this file → 3. `TASKS.md` (**T-064** brief) → 4. ADR-021 in `DECISIONS.md`.

## Decisions that matter now
- **ADR-021:** Meter + cap on `hosted` only; no email/webhooks/dollar block at threshold.
- **T-055:** PL exit still needs **owner** device Talk → Review over TLS, load test, **live** `compose_smoke` on Docker, Play Store.

## Gotchas
- Usage alert “log once” is per process per UTC day (in-memory); restart may log again.
- Cap compares wall clock from `session.started_at`, not turn count.
- `deploy/env`, `mobile/build/`, and untracked eval reports stay unstaged.

## Immediate next steps
1. **T-064** — Emma-only GitHub commits; stop publishing `.cursor/` (hook + `git rm --cached`).
2. Run **`bash scripts/compose_smoke`** when Docker is up (T-062 fake path).
3. **T-055** owner work: device/TLS, Play Store, T-034 week; do not mark PL done.