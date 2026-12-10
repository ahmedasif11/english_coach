# HANDOFF

> **Updated:** 2026-12-10 · **Phase:** P2 (T-071 next) + **PL** (T-055 open) · **P0 exit:** D-13

## Project in one paragraph
Voice-first English coach; default `local-offline` profile is offline and free, `hosted` profile (D-14) serves web + Flutter Android. **Learner Model** is the only state writer. Stack: Ollama, local ASR/TTS, Postgres 16 (D-18), FastAPI + Next.js + Flutter (`mobile/`). Personal data in `~/.local/share/english_coach/` only.

## Where we are
**P2 is in progress.** **T-070 done** (`ff64e7c`): `scripts/validate_content` and `backend/practice/items.py` reject seed items that fail G1–G5. **12** unit tests `[M]` 2026-12-10. Good fixture exit 0; bad fixture exit 1 (names G1 and G2). `--live` exits 2 and does not call a model. **T-069 done.** **T-034 done.** **T-055 not closed.** Learner audio still retained until T-076.

## Read order
1. `PROJECT_STATUS.md` → 2. this file → 3. `TASKS.md` brief **T-071** → 4. doc 10 §11.6 and §11.2; doc 05 §13.

## Decisions that matter now
- **P2:** approved. Code tasks: `composer-2.5` (D-10).
- **T-070:** G2 uses stored `guard_json`. Cards use `difficulty_range: [min, max]` (doc 10 §11.2).
- **T-069 / ADR-002:** only `learner/` writes observations, mastery, practice outcomes, detector `correct_use`.
- **ADR-024:** accepted; implementation is T-076.
- **T-055:** PL exit is owner work; do not mark done.

## Gotchas
- T-071 cards must pass `uv run python scripts/validate_content.py` and stay `reviewed_by_owner: false`.
- HTTP routes for mastery/practice are still **T-075** / **T-078**. New sessions still get `plan_stub` only until T-078.
- `deploy/env`, `mobile/build/`, untracked eval reports, and unrelated `mobile/` edits stay unstaged.

## Immediate next steps
1. **T-071** eight grammar cards + `gmap.v2` refine rules (depends on T-070).
2. **T-072** after T-071 (T-069 and T-067 are done).
3. **T-055** owner: device Talk → Review, `bash scripts/compose_smoke` when Docker is up.
