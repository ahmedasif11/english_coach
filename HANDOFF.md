# HANDOFF

> **Updated:** 2026-12-10 · **Phase:** P2 (**T-072** next) + **PL** (T-055 open) · **P0 exit:** D-13

## Project in one paragraph
Voice-first English coach; default `local-offline` profile is offline and free, `hosted` profile (D-14) serves web + Flutter Android. **Learner Model** is the only state writer. Stack: Ollama, local ASR/TTS, Postgres 16 (D-18), FastAPI + Next.js + Flutter (`mobile/`). Personal data in `~/.local/share/english_coach/` only.

## Where we are
**P2 content slice done.** **T-071 done:** eight grammar cards in `content/concepts/cards/` (10 seed items each, all `reviewed_by_owner: false`) and collected `gmap_v2` refine rules in `content/concepts/grammar_map.yaml`; P1 category `map` still points at catch-alls only. **T-070** validator: exit 0 on each card `[M]` 2026-12-10. **T-069** / **T-067** done. **T-034** done. **T-055** not closed.

## Read order
1. `PROJECT_STATUS.md` → 2. this file → 3. `TASKS.md` brief **T-072** → 4. doc 08 §4.2; doc 10 §3 / §11.2.

## Decisions that matter now
- **P2:** approved. Code tasks: `composer-2.5` (D-10).
- **T-071:** cards are draft until owner review in **T-081**; mastery fold ignores card-derived evidence until then.
- **G2:** stored `guard_json` only — do not run `validate_content.py --live` (exits 2).
- **T-072:** implement refine + `correct_use` + nudge scaffold; locked evals must not regress.
- **ADR-024:** accepted; implementation is **T-076**.

## Gotchas
- Owner review of cards is **T-081**; keep `reviewed_by_owner: false` until then.
- Practice/mastery HTTP routes are still **T-075** / **T-078**.
- Stage `mobile/`, `Untitled`, `evals/reports/*`, and unrelated mobile diffs unstaged.

## Immediate next steps
1. **T-072** — `backend/analysis/grammar.py` refine from `gmap_v2`; stage 10 `correct_use`; nudge scaffold; tests + locked eval replay.
2. **T-074** can follow learner/content deps once **T-072** / **T-073** order allows (see TASKS table).
3. **T-055** (owner): device Talk → Review; `bash scripts/compose_smoke` when Docker is up.