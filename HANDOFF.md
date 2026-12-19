# HANDOFF

> **Updated:** 2026-12-19 · **Phase:** P2 practice UX · **Next:** T-121 (speak-guided hints)

## Project in one paragraph
Voice-first English coach; default `local-offline` profile is offline and free, `hosted` profile (D-14) serves web + Flutter Android. **Learner Model** is the only writer of observations, mastery, and profile memory (ADR-002). Stack: Ollama, local ASR/TTS, Postgres 16 (D-18), FastAPI + Next.js + Flutter (`mobile/`). Personal data in `~/.local/share/english_coach/` only.

## Where we are
Owner hit two practice bugs and asked for unique AI practice:

1. Paste on a guided speak item used to 409 while ASR-B was up. **T-120 done** (typed guided scored; typed free no observation). Hot-restart Flutter Chrome.
2. Hints: `speak_guided` seeds have no `hint`; first fail uses an unrelated card speaking prompt (“family in the morning”). **T-121.**
3. Queues are YAML seeds; HTTP never passes personal items; no LLM propose. **D-25 / ADR-034 / T-122 / T-123.** Demo seeds are fallback only.

## Read order
1. `PROJECT_STATUS.md` → 2. this file → 3. `TASKS.md` **T-121** brief → D-25, ADR-034, docs/10 §11.2–11.3

## Decisions that matter now
- **D-24:** typed speak submit always.
- **D-25 / ADR-034:** personal → generated (G1–G5, unique hashes) → curated seeds. One `analysis_llm` propose at create_run (8 s `[E]`, ≤2 G2 calls). No LLM on submit. LLM never writes rules or learner state.
- **D-12:** auto-commit; GitHub **ahmedasif11** only.

## Gotchas
- Flutter Chrome **hot-restart** (`R`) after practice changes.
- Do not leak hints on GET next (G4 / T-117).
- `speak_free` never gets a form hint; typed free writes no observation.

## Immediate next steps
1. **T-121** — form clues + G4 `speak_guided` hints; hide empty Hint chrome.
2. **T-122** → **T-123**.
3. **T-099** / **T-081** / **T-055** remain open.
