# HANDOFF

> **Updated:** 2026-12-19 · **Phase:** P2 practice UX · **Next:** T-120 (typed spoken submit)

## Project in one paragraph
Voice-first English coach; default `local-offline` profile is offline and free, `hosted` profile (D-14) serves web + Flutter Android. **Learner Model** is the only writer of observations, mastery, and profile memory (ADR-002). Stack: Ollama, local ASR/TTS, Postgres 16 (D-18), FastAPI + Next.js + Flutter (`mobile/`). Personal data in `~/.local/share/english_coach/` only.

## Where we are
Owner hit two practice bugs and asked for unique AI practice:

1. Paste on a guided speak item → 409 `spoken items require an audio upload` (ASR-B up; T-077 typed-only-when-down). **D-24 / T-120.**
2. Hints: `speak_guided` seeds have no `hint`; first fail uses an unrelated card speaking prompt (“family in the morning”). **T-121.**
3. Queues are YAML seeds; HTTP never passes personal items; no LLM propose. **D-25 / ADR-034 / T-122 / T-123.** Demo seeds are fallback only.

## Read order
1. `PROJECT_STATUS.md` → 2. this file → 3. `TASKS.md` **T-120** brief → D-24, D-25, ADR-034 → docs/10 §11.2–11.3

## Decisions that matter now
- **D-24:** typed speak submit always.
- **D-25 / ADR-034:** personal → generated (G1–G5, unique hashes) → curated seeds. One `analysis_llm` propose at create_run (8 s `[E]`, ≤2 G2 calls). No LLM on submit. LLM never writes rules or learner state.
- **D-12:** auto-commit; GitHub **ahmedasif11** only.

## Gotchas
- Flutter Chrome **hot-restart** (`R`) after practice changes.
- Do not leak hints on GET next (G4 / T-117).
- `speak_free` never gets a form hint; typed free writes no observation.

## Immediate next steps
1. **T-120** — Composer implements typed spoken submit.
2. **T-121** → **T-122** → **T-123**.
3. **T-099** / **T-081** / **T-055** remain open.
