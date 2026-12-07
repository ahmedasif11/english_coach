# HANDOFF

> **Updated:** 2026-12-07 · **Phase:** P1 (owner exit open) + **PL Platform** (D-14, in progress) · **P0 exit:** D-13 · **T-046:** `61485e8` · **T-047:** brief written, doing

## Project in one paragraph
Voice-first English coach; default `local-offline` profile is offline and free, `hosted` profile (D-14, phase PL) serves web + Flutter Android with per-role providers (local or paid API). **Learner Model** (evidence → mastery) is the only state writer. **Conversation** (no live correction) + **Practice** (P2). Stack: Ollama, local ASR/TTS, Postgres 16 (D-18), FastAPI + Next.js static export (D-11/ADR-014). Personal data in `~/.local/share/english_coach/` only. HW: i5-11320H, 14 GB RAM, CPU.

## Where we are
**T-046 done** (`61485e8`): migration 003. Personal rows carry `user_id`. `local-offline` boots one auto-user and a profile; routes use `app.state.user_id`. Two-user tests cover recurrence, export, session delete, and retention. A second active session for the same user is 409. Delete-all keeps the user and does not `VACUUM`. One live WebSocket per process stays. Suite **551** passed + 1 skipped `[M]`; ruff clean. **T-047 brief is in TASKS.md. Code not started.**
**T-045 done** (`613f4e1`). **T-044 done** (`278c3ee`). **T-034 open.** UI through Settings.

Session 18 (2026-11-24, offline **owner-stated**): first-audio p50 **5114 ms** `[M]` (n=17). Job 7 **579 s**. Numbers: `evals/reports/t034-session18-2026-11-24.md`.

## Read order
1. `PROJECT_STATUS.md` → 2. this file → 3. `TASKS.md` brief **T-047** → 4. DECISIONS D-17 → 5. doc 11 §6.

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
- Personal rows have `user_id` (T-046). `local-offline` still has one auto-user and no sign-in. Do not VACUUM on delete-all.
- Network-namespace / `docker --network none` E2E (doc 12) is still unbuilt.

## Immediate next steps
1. Implement **T-047** with `composer-2.5` (D-10) from the TASKS.md brief. Then T-048.
2. Owner: rate 20 confirmed flags over the week (valid / not / ASR).
3. Delete-all stays unmeasured until the owner chooses to wipe the data dir.
