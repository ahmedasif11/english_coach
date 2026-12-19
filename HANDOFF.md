# HANDOFF

> **Updated:** 2026-12-19 · **Phase:** P4 guided talk · **Next:** T-099 (owner) · T-124/T-125 done

## Project in one paragraph
Voice-first English coach; default `local-offline` profile is offline and free, `hosted` profile (D-14) serves web + Flutter Android. **Learner Model** is the only writer of observations, mastery, and profile memory (ADR-002). Stack: Ollama, local ASR/TTS, Postgres 16 (D-18), FastAPI + Next.js + Flutter (`mobile/`). Personal data in `~/.local/share/english_coach/` only.

## Where we are
**Coach me** (`guided_talk`): conversation plus live grammar-only “Try: …” then the coach replies. Default Talk is unchanged. FR-027 still out. Mastery still from Finish analysis.

- **T-124:** mode, one temp-0 corrector on held conversation LLM, WS `correction`, migration 012.
- **T-125:** Flutter Talk **Coach me**; web `/talk/?mode=guided_talk`.

## Read order
1. `PROJECT_STATUS.md` → 2. this file → 3. D-26, ADR-035 → docs/08 §2.4, docs/10 §12.8

## Decisions that matter now
- **D-26 / ADR-035:** guided talk; live GEC is display+TTS only.
- **D-12:** auto-commit; GitHub **ahmedasif11** only.

## Gotchas
- Restart API so Alembic **012** applies (`DOCKER_CONTEXT=default ./scripts/run`). Flutter Chrome **hot-restart** (`R`).
- Live corrector needs loopback Ollama on the conversation model; 4 s `[E]` then skip correction.
- Default **Start talking** never emits `correction`.

## Immediate next steps
1. Restart backend + hot-restart Flutter; try **Coach me** on Talk.
2. **T-099** / **T-081** / **T-055** remain open.
