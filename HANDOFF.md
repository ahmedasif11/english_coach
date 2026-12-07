# HANDOFF

> **Updated:** 2026-12-07 · **Phase:** P1 (owner exit open) + **PL Platform** (D-14, in progress) · **P0 exit:** D-13 · **HEAD:** `e3153a6`

## Project in one paragraph
Voice-first English coach; default `local-offline` profile is offline and free, `hosted` profile (D-14, phase PL) serves web + Flutter Android with per-role providers (local or paid API). **Learner Model** (evidence → mastery) is the only state writer. **Conversation** (no live correction) + **Practice** (P2). Stack: Ollama, local ASR/TTS, Postgres 16 (D-18), FastAPI + Next.js static export (D-11/ADR-014). Personal data in `~/.local/share/english_coach/` only. HW: i5-11320H, 14 GB RAM, CPU.

## Where we are
**T-039 done** (`b388030`): `config/models.yaml` version 2. `load_models_yaml()` is the only production reader. Effective values unchanged: `qwen3:4b-instruct`, num_ctx 4096, voice `af_sarah`, grammar temps `[0.0, 0.5, 0.5]`, grammar keep_alive from app.yaml `30m`. Both LLM roles still share entry `llm:qwen3:4b-instruct`. Suite **512** passed + 1 skipped `[M]`; ruff clean; `scripts/run_evals` locked S2/S3 PASS (report `evals/reports/p1-eval-2026-12-07T13-12-59.919265+00-00.md`). **Next code: T-040.**
**T-038 done** (`4d471ab`): profile `local-offline` | `hosted`; bind-host loopback only in `local-offline`. **T-034 open.** UI through Settings.

Session 18 (2026-11-24, offline **owner-stated**): first-audio p50 **5114 ms** `[M]` (n=17). Job 7 **579 s**. Numbers: `evals/reports/t034-session18-2026-11-24.md`.

## Read order
1. `PROJECT_STATUS.md` → 2. this file → 3. `TASKS.md` brief **T-040** → 4. DECISIONS ADR-016 → 5. doc 10 §2 and §10; doc 08 §7 and §10.

## Decisions that matter now
- **D-14:** `local-offline` must behave exactly as before after every PL task. D-15, D-16, D-17 accepted. **D-18:** local Postgres.
- **D-10:** application code is written by a Cursor Composer model. A non-Composer chat delegates.
- **T-039:** do not split the shared LLM entry or change model options here; that starts at T-040. Grammar keep_alive stays `conversation.keep_alive` (`30m`). `runtime.keep_alive: managed` is gone from YAML.
- **T-034:** the 20-flag week and delete-all are still open. **T-031:** do not invent model SHA-256 hashes.
- **D-13:** no pronunciation stage 9 in P1. The pronunciation role in models.yaml stays deferred.

## Gotchas
- **DB (D-18):** Postgres 16 container `english-coach-pg` on `127.0.0.1:5433`. `DOCKER_CONTEXT=default`. `app.sqlite` is a read-only archive.
- `export PATH="$HOME/.local/bin:$PATH" UV_PYTHON="$HOME/.local/bin/python3.12"`. `./scripts/run` starts Postgres when Docker works. Missing `websockets` → Talk upgrade 404.
- `backend/app/` is a stale duplicate. Edit `backend/` only. Speech files: `~/.local/share/english_coach/models/`.
- Frontend: `cd frontend && pnpm install && pnpm build`. Hands-free pause ~2 s ends the turn (T-036). No barge-in (D-04).
- Review URL: `/review/?session=<id>&job=<id>`. Delete-all stays disabled until the field is exactly `DELETE`.

## Immediate next steps
1. On owner go, implement **T-040** with `composer-2.5` (D-10): provider registry; factories take role config; entry key from (provider, model, endpoint) so `analysis_llm` can use its own model; local providers declare capabilities. Then T-041.
2. Owner: rate 20 confirmed flags over the week (valid / not / ASR).
3. Delete-all stays unmeasured until the owner chooses to wipe the data dir.
