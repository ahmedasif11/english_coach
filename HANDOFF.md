# HANDOFF

> **Updated:** 2026-12-08 · **Phase:** P1 (owner exit open) + **PL Platform** (D-14, T-055 open) · **P0 exit:** D-13

## Project in one paragraph
Voice-first English coach; default `local-offline` profile is offline and free, `hosted` profile (D-14, phase PL) serves web + Flutter Android with per-role providers (local or paid API). **Learner Model** (evidence → mastery) is the only state writer. Stack: Ollama, local ASR/TTS, Postgres 16 (D-18), FastAPI + Next.js static export (D-11/ADR-014) + Flutter Android (`mobile/`). Personal data in `~/.local/share/english_coach/` only.

## Where we are
**T-064 is done** (2026-12-08): `commit-msg` hook drops only the Cursor co-author trailer; `.cursor/` and `.cursorignore` are gitignored and no longer on the default branch tree (files remain locally). **T-065 is done:** ADR-022 topic packs, migration 007, optional `topic_id` on `POST /sessions`. **T-055 not closed.**

## Read order
1. `PROJECT_STATUS.md` → 2. this file → 3. `TASKS.md` (T-055 open) → 4. ADR-022 in `DECISIONS.md`.

## Decisions that matter now
- **T-055:** PL exit still needs **owner** device Talk → Review over TLS, load test, **live** `compose_smoke` on Docker, Play Store.
- **T-064:** Do not rewrite Git history; commits already pushed to GitHub may still list `Co-authored-by: Cursor <cursoragent@cursor.com>`.

## Gotchas
- Run **`python -m backend.migrate`** before using `topic_id` (migration 007).
- `deploy/env`, `mobile/build/`, and untracked eval reports stay unstaged.
- `.cursor/` is local-only now; skills still live under `.cursor/skills/` on disk.

## Immediate next steps
1. **T-055** owner work: device/TLS, Play Store, T-034 week; do not mark PL done.
2. Run **`bash scripts/compose_smoke`** when Docker is up (T-062 fake path; live re-run for PL exit).