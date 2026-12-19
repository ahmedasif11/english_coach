# HANDOFF

> **Updated:** 2026-12-19 · **Phase:** P2 practice UX · **Next:** T-099 (owner) · T-120…T-123 done

## Project in one paragraph
Voice-first English coach; default `local-offline` profile is offline and free, `hosted` profile (D-14) serves web + Flutter Android. **Learner Model** is the only writer of observations, mastery, and profile memory (ADR-002). Stack: Ollama, local ASR/TTS, Postgres 16 (D-18), FastAPI + Next.js + Flutter (`mobile/`). Personal data in `~/.local/share/english_coach/` only.

## Where we are
Owner practice pain (paste 409, bad hints, repeating demo prompts) is the T-120…T-123 slice.

- **T-120:** typed JSON scores `speak_guided` / `speak_free` while ASR-B is up.
- **T-121:** first fail on guided speak is a form clue; second fail is a G4 item hint.
- **T-122:** HTTP create_run loads personal error-spot from Review `personal_item`.
- **T-123:** one `analysis_llm` propose at create_run (ADR-034); unique vs recent hashes; seeds if timeout/invalid.

## Read order
1. `PROJECT_STATUS.md` → 2. this file → 3. D-24, D-25, ADR-034 → docs/10 §11.2–11.3

## Decisions that matter now
- **D-24:** typed speak submit always.
- **D-25 / ADR-034:** personal → generated (G1–G5) → curated seeds. No LLM on submit.
- **D-12:** auto-commit; GitHub **ahmedasif11** only.

## Gotchas
- Restart the API (`DOCKER_CONTEXT=default ./scripts/run`) so lifespan injects `PracticeProposer`. Flutter Chrome **hot-restart** (`R`).
- Propose needs loopback Ollama `analysis_llm`; 8 s `[E]` then seeds. Unique items need recent observations; empty evidence → seeds.
- GET next still does not leak hints (G4).

## Immediate next steps
1. Restart backend + hot-restart Flutter; start a new practice run after a reviewed Talk.
2. **T-099** / **T-081** / **T-055** remain open.
