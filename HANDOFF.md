# HANDOFF

> **Updated:** 2026-12-19 · **Phase:** P4 · **Next:** T-099 (owner) · T-081 · T-055

## Latest: T-127 — premium Coach me (guided talk)
Owner feedback on `guided_talk` is addressed (ADR-036):
- **Correction now spoken clearly:** coach says a lead-in, then the corrected sentence **slowly** (`conversation.guided_talk.correction_tts_speed` 0.9), then waits `pause_ms` (0.7 s) before replying — no more flat `Try: …` jammed into the reply. The `correction` WS frame carries a short deterministic `note` (e.g. `"go" → "went"`) shown in captions (Flutter + web).
- **Clean turns** get brief rotating praise every `praise_every` (3) substantive clean turns.
- **Lexicon:** Keep/Skip is idempotent (repeat = 200 with current row, no 409); `GET …/review` re-filters `lexicon_candidates` to items still `proposed`, so kept/skipped words disappear from the report.
- **Flutter Talk** gained a **New talk** button on the ended screen → resets to the launch view (fixes the tab stuck on "Open review").
- All config lives in a new `GuidedTalkSettings`; **no migration**. Restart `./scripts/run`; hot-restart Flutter Chrome.

## Project in one paragraph
Voice-first English coach; default `local-offline` profile is offline and free, `hosted` profile (D-14) serves web + Flutter Android. **Learner Model** is the only writer of observations, mastery, and profile memory (ADR-002). Stack: Ollama, local ASR/TTS, Postgres 16 (D-18), FastAPI + Next.js + Flutter (`mobile/`). Personal data in `~/.local/share/english_coach/` only.

## Where we are
**T-126 done:** Finish analysis now updates mastery and lexicon for the signed-in user. You → Mastery and Words refresh from real post-analysis data.

- Stage **10** persists observations then **`recompute`** per session `concept_id` (GEC + `correct_use`); checkpoint **`mastery_changes`**.
- Stage **8** uses **`learner_level_for_user`**; **B1** for above-level selection only when Settings level is unset (profile unchanged).
- **`planner.mark_stale`** after stage 10 when planner is on `AnalyzeDeps` (API + worker).
- Flutter **You** tab reloads Progress; Words empty copy; Review **Keep/Skip**. Web Review **Keep/Skip** on word candidates.

## How the owner sees updates
1. **Talk** → **Finish** (end session). Wait until Review is ready (analysing % on Review).
2. **Review** → **Words to keep** → **Keep** (or **You → Words**, filter **Proposed**).
3. **You → Mastery** — open the **You** tab (reloads) to see grammar groups move off **Unassessed** when evidence exists.
4. **Settings → self level** still optional; above-level words use estimate or B1 for proposals only.

## Read order
1. `PROJECT_STATUS.md` → 2. this file → 3. docs/08 §4.2–4.3 (T-126 as-built)

## Gotchas
- Restart API/worker after pull so analyze deps include **planner** on the worker path.
- IndexedStack still builds Progress once at shell start; **selecting You again** triggers reload.
- Empty Words before first analysed session is expected; copy explains Finish → analysis → Proposed.

## Immediate next steps
1. **T-099** / **T-081** / **T-055** remain open.
2. Smoke: one Talk Finish → Review → Keep a word → **You** Mastery + Words filters.