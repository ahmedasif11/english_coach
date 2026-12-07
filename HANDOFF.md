# HANDOFF

> **Updated:** 2026-12-07 · **Phase:** P1 (owner exit open) + **PL Platform** (D-14, in progress) · **P0 exit:** D-13 · **T-043:** `72eab67`, `b3ee0af` · **T-044:** brief written, doing

## Project in one paragraph
Voice-first English coach; default `local-offline` profile is offline and free, `hosted` profile (D-14, phase PL) serves web + Flutter Android with per-role providers (local or paid API). **Learner Model** (evidence → mastery) is the only state writer. **Conversation** (no live correction) + **Practice** (P2). Stack: Ollama, local ASR/TTS, Postgres 16 (D-18), FastAPI + Next.js static export (D-11/ADR-014). Personal data in `~/.local/share/english_coach/` only. HW: i5-11320H, 14 GB RAM, CPU.

## Where we are
**T-043 done** (`72eab67`, half-open fix `b3ee0af`): `use_profile` is gone. The local pool uses the live ceiling (6500) and LRU-evicts idle entries only. A role with a non-loopback endpoint is a remote client (in-flight 2, one retry, breaker with one half-open trial) and adds 0 to `charged_mb`. `health()["profile"]` is the constant `unscoped`. Each `acquire("vad")` is its own instance. Shipped YAML is all loopback, so `local-offline` never builds a remote client. Suite **532** passed + 1 skipped `[M]`; ruff clean. **T-044 brief is in TASKS.md (vendor: OpenAI chat over httpx). Code not started.**
**T-042 done** (`9d27e91`). **T-041 done** (`f3ac309`). **T-040 done** (`0401ea9`). **T-039 done** (`b388030`). **T-038 done** (`4d471ab`). **T-034 open.** UI through Settings.

Session 18 (2026-11-24, offline **owner-stated**): first-audio p50 **5114 ms** `[M]` (n=17). Job 7 **579 s**. Numbers: `evals/reports/t034-session18-2026-11-24.md`.

## Read order
1. `PROJECT_STATUS.md` → 2. this file → 3. `TASKS.md` brief **T-044** → 4. DECISIONS ADR-016 → 5. doc 08 §10; doc 10 §10; doc 12 conformance row.

## Decisions that matter now
- **D-14:** `local-offline` must stay free, local, and loopback. D-15, D-16, D-17 accepted. **D-18:** local Postgres.
- **D-10:** application code is written by a Cursor Composer model. A non-Composer chat delegates.
- **T-043:** do not put the deployment profile in `models.profile`. That field is now the constant `unscoped`. Top-level health `profile` is `local-offline` | `hosted`. Remote policy numbers are `[E]`.
- **T-034:** the 20-flag week and delete-all are still open. **T-031:** do not invent model SHA-256 hashes.
- **D-13:** no pronunciation stage 9 in P1. The pronunciation role in models.yaml stays deferred.

## Gotchas
- **DB (D-18):** Postgres 16 container `english-coach-pg` on `127.0.0.1:5433`. `DOCKER_CONTEXT=default`. `app.sqlite` is a read-only archive.
- `export PATH="$HOME/.local/bin:$PATH" UV_PYTHON="$HOME/.local/bin/python3.12"`. `./scripts/run` starts Postgres when Docker works. Missing `websockets` → Talk upgrade 404.
- `backend/app/` is a stale duplicate. Edit `backend/` only. Speech files: `~/.local/share/english_coach/models/`.
- Frontend: `cd frontend && pnpm install && pnpm build`. Hands-free pause ~2 s ends the turn (T-036). No barge-in (D-04).
- Review URL: `/review/?session=<id>&job=<id>`. Delete-all stays disabled until the field is exactly `DELETE`.
- Untracked `Untitled` at repo root is not part of T-043. Leave it unstaged.
- One live WebSocket per app stays (SESSION_BUSY). T-043 did not lift it.
- Network-namespace / `docker --network none` E2E (doc 12) is still unbuilt.

## Immediate next steps
1. Implement **T-044** with `composer-2.5` (D-10) from the TASKS.md brief. Then T-045.
2. Owner: rate 20 confirmed flags over the week (valid / not / ASR).
3. Delete-all stays unmeasured until the owner chooses to wipe the data dir.
