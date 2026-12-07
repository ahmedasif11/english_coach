# HANDOFF

> **Updated:** 2026-12-07 · **Phase:** P1 (owner exit open) + **PL Platform** (D-14, in progress) · **P0 exit:** D-13 · **T-041:** `f3ac309`

## Project in one paragraph
Voice-first English coach; default `local-offline` profile is offline and free, `hosted` profile (D-14, phase PL) serves web + Flutter Android with per-role providers (local or paid API). **Learner Model** (evidence → mastery) is the only state writer. **Conversation** (no live correction) + **Practice** (P2). Stack: Ollama, local ASR/TTS, Postgres 16 (D-18), FastAPI + Next.js static export (D-11/ADR-014). Personal data in `~/.local/share/english_coach/` only. HW: i5-11320H, 14 GB RAM, CPU.

## Where we are
**T-041 done** (`f3ac309`): `LLMOptions` is temperature, `max_tokens`, optional seed/stop, and `extra`. `Usage` (`last_usage`) replaces `last_stream_stats`. Conversation, grammar, and review branch on `ProviderCapabilities` for prewarm, seed, and structured output. Missing caps are recorded as stage-4 `provider_fallbacks`; findings get `seedless: true` when seed is absent. Ollama still declares seed, prewarm, and structured output, so the shipped path is unchanged. Suite **521** passed + 1 skipped `[M]`; ruff clean. Locked evals replay PASS `[M]` (`evals/reports/p1-eval-2026-12-07T13-29-56.337614+00-00.md`, GEC precision 0.8795). **T-042 brief written** (still `todo`). Today `main.py` passes `llm_egress_hosts()` in every profile; the brief stops that for `local-offline`.
**T-040 done** (`0401ea9`). **T-039 done** (`b388030`). **T-038 done** (`4d471ab`). **T-034 open.** UI through Settings.

Session 18 (2026-11-24, offline **owner-stated**): first-audio p50 **5114 ms** `[M]` (n=17). Job 7 **579 s**. Numbers: `evals/reports/t034-session18-2026-11-24.md`.

## Read order
1. `PROJECT_STATUS.md` → 2. this file → 3. `TASKS.md` brief **T-042** → 4. DECISIONS D-14 → 5. doc 11 §4 and §6; doc 07 §9; doc 10 §10.

## Decisions that matter now
- **D-14:** `local-offline` must behave exactly as before after every PL task. D-15, D-16, D-17 accepted. **D-18:** local Postgres.
- **D-10:** application code is written by a Cursor Composer model. A non-Composer chat delegates.
- **T-041:** vendor keys (`num_ctx`, `keep_alive`, `think`) live in `LLMOptions.extra` and are mapped only inside the Ollama adapter. Engines copy role options plus app `keep_alive` into `extra`.
- **T-034:** the 20-flag week and delete-all are still open. **T-031:** do not invent model SHA-256 hashes.
- **D-13:** no pronunciation stage 9 in P1. The pronunciation role in models.yaml stays deferred.

## Gotchas
- **DB (D-18):** Postgres 16 container `english-coach-pg` on `127.0.0.1:5433`. `DOCKER_CONTEXT=default`. `app.sqlite` is a read-only archive.
- `export PATH="$HOME/.local/bin:$PATH" UV_PYTHON="$HOME/.local/bin/python3.12"`. `./scripts/run` starts Postgres when Docker works. Missing `websockets` → Talk upgrade 404.
- `backend/app/` is a stale duplicate. Edit `backend/` only. Speech files: `~/.local/share/english_coach/models/`.
- Frontend: `cd frontend && pnpm install && pnpm build`. Hands-free pause ~2 s ends the turn (T-036). No barge-in (D-04).
- Review URL: `/review/?session=<id>&job=<id>`. Delete-all stays disabled until the field is exactly `DELETE`.
- Untracked `Untitled` at repo root is not part of T-041. Leave it unstaged.

## Immediate next steps
1. Implement **T-042** with `composer-2.5` (D-10) from the brief in `TASKS.md`. Then T-043.
2. Owner: rate 20 confirmed flags over the week (valid / not / ASR).
3. Delete-all stays unmeasured until the owner chooses to wipe the data dir.
