# HANDOFF

> **Updated:** 2026-12-19 · **Phase:** P4 · **Next:** T-099 (owner) · T-081 · T-055

## Latest: T-128 — Coach me live correction reliability (ADR-037)
Cold local `qwen3:4b-instruct` was timing out the 4 s corrector **before** prewarm finished, so guided_talk often skipped correction. **Fix:** `_reply_inner` awaits **prewarm**, then runs live GEC with **`corrector_timeout_s` 8** and scans up to **3** eligible sentences (still **one** correction per turn). On error turns, a temp-0 type classifier maps to **`content/prompts/guided_explanations.yaml`** for optional WS/UI **`explanation`** (fail-closed). `conversation` mode unchanged. Restart `./scripts/run`; hot-restart Flutter Chrome.

## Project in one paragraph
Voice-first English coach; default `local-offline` profile is offline and free, `hosted` profile (D-14) serves web + Flutter Android. **Learner Model** is the only writer of observations, mastery, and profile memory (ADR-002). Stack: Ollama, local ASR/TTS, Postgres 16 (D-18), FastAPI + Next.js + Flutter (`mobile/`). Personal data in `~/.local/share/english_coach/` only.

## Where we are
**T-127** premium Coach me UX (note, spoken correction, praise) and **T-128** reliability/explanations are done. Finish analysis mastery path is **T-126**.

## Read order
1. `PROJECT_STATUS.md` → 2. this file → 3. docs/08 §2.4 + docs/10 §12.8

## Gotchas
- Live correction still surfaces only the **first** erroneous sentence per multi-sentence turn (by design).
- Reliability depends on local model latency within `corrector_timeout_s`.
- Full pytest may rarely flake on review/WS tests when the embedded analyze worker races DB progress updates (not guided_talk).

## Immediate next steps
1. **T-099** / **T-081** / **T-055** remain open.
2. Smoke: Coach me with an intentional tense error → caption shows note + explanation + spoken correction.