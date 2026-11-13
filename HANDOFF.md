# HANDOFF

> **Updated:** 2026-11-13 · **Phase:** P1 · **P0 exit:** D-13

## Project in one paragraph
Offline, free, voice-first English coach. **Learner Model** (evidence → mastery) is the only state writer. **Conversation** (no live correction) + **Practice** (P2). Stack: Ollama, local ASR/TTS, SQLite, FastAPI + Next.js static export (D-11/ADR-014). Personal data in `~/.local/share/english_coach/` only. HW: i5-11320H, 14 GB RAM, CPU.

## Where we are
**P0 done (D-13).** **T-013…T-025 done.** The backend loop is now closed on fakes: talk → analysis stages 1–8, 10–11 → Review row → session `analyzed`. T-025 added: fluency (`analysis/fluency.py`, `flu.v1`), basic vocab (`vocab.py`, `voc.v1`, no LLM), persistence (`persist.py` → `LearnerService.insert_gec_findings` + `promote_or_demote`, idempotent), Review (`review.py`, `review.v1`: top-3 focus by doc 05 §4 priority, ≤2 own-audio examples, positives, fluency vs baseline median, vocab, notices, LLM summary checked in code + template fallback), and `GET /api/audio/{turn_id}`. **436** passed + 1 skipped. Implemented by composer-2.5; review fixed filler-split runs, MTLD, summary number check, an unguarded profile switch, an edit-offset fallback, and added 23 tests. **Nothing has run on real Ollama yet.**

## Read order
1. `PROJECT_STATUS.md` → 2. this file → 3. `TASKS.md` P1 table + T-035 brief line → 4. doc 09 §5 + doc 11 §2 (export/delete), doc 10 §5 → 5. `backend/app/api/rest.py` (501 stubs), `backend/app/jobs/runner.py`, `backend/app/learner/service.py` (tombstoned facts).

## Decisions that matter now
- **DECISIONS 2026-11-13 T-025 (agent, owner may veto):** promotion counts by `category_id`, window = this + 2 previous analyzed sessions, ≥2 turns, only `demoted_by == ["votes"]` promotes; no fluency/vocab/gap observations in P1; Review "why" text is curated per category (`content/review/categories.yaml`, owner review pending), LLM writes only the summary.
- **DECISIONS 2026-11-13 T-024:** coarse category → concept map; US/UK spelling = style; analysis shares `num_ctx`; Ollama down → grammar skipped. Divergence-only errors stay supporting evidence (re-assess after T-033).
- **D-13:** filter false divergence before surfacing; no pronunciation stage 9 in P1. **D-10:** code → Composer family.
- **ADR-013 / ADR-005:** shared `num_ctx`; live models in-process, only ASR-B in a subprocess.

## Gotchas
- `export PATH="$HOME/.local/bin:$PATH" UV_PYTHON="$HOME/.local/bin/python3.12"`; pytest under `timeout 180`, then `pgrep -af pytest`.
- Tests build settings with `load_settings().model_copy(update=...)`; conftest guard fails the suite if the real data dir changes.
- `AnalyzeDeps` now also needs `learner`, `settings`, `review_categories`, `review_prompts`, `gmap_version`, `clock` (see `test_job_runner.py` helper).
- The single-writer static test rejects any `Observation(` text in `analysis/`, so `NewObservation`s are built inside `learner/service.py`.
- A permanently failed job leaves the session `analyzing` (runner never touches sessions); the UI must read `/jobs/{id}` (T-029).
- NFR-006 risk: ≈8.3 s/sentence for 3 corrector samples `[M]` + classifier + 1 summary call. Measure in T-033.
- Server returns to `listening` as soon as audio is sent; the client must hold capture until playback ends (T-028). Silero not fetched yet: `scripts/fetch_speech_models --only silero`.

## Immediate next steps
1. **T-035** export/delete backend (expand the brief first; export must skip tombstoned facts; delete session cascades observations + audio; 409 while analyzing), then delegate to composer.
2. **T-026** frontend scaffold (Next.js static export served by FastAPI, token bootstrap).
3. **Owner smoke (recommended now):** one real session with Ollama + Kokoro → first real findings, Review JSON and `stages.4.result.totals.llm_ms`.
