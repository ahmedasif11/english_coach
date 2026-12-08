# HANDOFF

> **Updated:** 2026-12-08 · **Phase:** P1 (owner exit open) + **PL Platform** (D-14, T-055 open) · **P0 exit:** D-13

## Project in one paragraph
Voice-first English coach; default `local-offline` profile is offline and free, `hosted` profile (D-14, phase PL) serves web + Flutter Android with per-role providers (local or paid API). **Learner Model** (evidence → mastery) is the only state writer. Stack: Ollama, local ASR/TTS, Postgres 16 (D-18), FastAPI + Next.js static export (D-11/ADR-014) + Flutter Android (`mobile/`). Personal data in `~/.local/share/english_coach/` only.

## Where we are
**T-065 is done.** ADR-022: `content/topics/packs.yaml` (10 packs), loader `backend/conversation/topics.py`, migration **007** nullable `session.topic_id`. `POST /sessions` accepts optional `topic_id` (omitted/null → free conversation; unknown or whitespace-only → **422** `INVALID_TOPIC_ID`, no row). `SessionSummary` returns `topic_id`. On first `ConversationEngine.start`, `build_brief` adds one line `TOPIC: {title}. {steer}` after `LEVEL:` (survives brief trim); stored in `brief_json`. Scenario still feeds `PLAN (hidden)` only. **No web or Flutter UI** for topic pick in this slice. **12** new/extended unit tests `[M]`; OpenAPI + `clients/ts` + `clients/dart` regenerated. **T-055 not closed.**

## Read order
1. `PROJECT_STATUS.md` → 2. this file → 3. `TASKS.md` (**T-064** brief) → 4. ADR-022 in `DECISIONS.md`.

## Decisions that matter now
- **ADR-022:** Topic packs are file-backed; `topic_id` is not copied into `scenario`; greeting unchanged.
- **T-055:** PL exit still needs **owner** device Talk → Review over TLS, load test, **live** `compose_smoke` on Docker, Play Store.

## Gotchas
- Run **`python -m backend.migrate`** (or app start in `local-offline`) to apply migration 007 before using `topic_id`.
- `deploy/env`, `mobile/build/`, and untracked eval reports stay unstaged.

## Immediate next steps
1. **T-064** — Emma-only GitHub commits; stop publishing `.cursor/` (hook + `git rm --cached`).
2. Run **`bash scripts/compose_smoke`** when Docker is up (T-062 fake path).
3. **T-055** owner work: device/TLS, Play Store, T-034 week; do not mark PL done.