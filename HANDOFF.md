# HANDOFF

> **Updated:** 2026-12-07 · **Phase:** P1 (owner exit open) + **PL Platform** (D-14, in progress) · **P0 exit:** D-13 · **HEAD:** `f30ef66`

## Project in one paragraph
Voice-first English coach; default `local-offline` profile is offline and free, `hosted` profile (D-14, phase PL) serves web + Flutter Android with per-role providers (local or paid API). **Learner Model** (evidence → mastery) is the only state writer. **Conversation** (no live correction) + **Practice** (P2). Stack: Ollama, local ASR/TTS, Postgres 16 (D-18), FastAPI + Next.js static export (D-11/ADR-014). Personal data in `~/.local/share/english_coach/` only. HW: i5-11320H, 14 GB RAM, CPU.

## Where we are
**T-038 done** (`4d471ab`, 2026-12-07): `Settings.profile` is `local-offline` | `hosted` (default `local-offline`). `ENGLISH_COACH_PROFILE` overrides YAML. Bind-host loopback applies only in `local-offline`; `hosted` may use `0.0.0.0`. `ENGLISH_COACH_MODELS_CONFIG` overrides the models YAML path. Database URL stays loopback. Suite **504** passed + 1 skipped `[M]`; ruff clean. **Next code: T-039.**
**P0 done (D-13).** **T-013…T-033 + T-035 + T-036 + T-037 + T-056 done.** **T-034 open.** UI through Settings. **T-033:** locked GEC precision 0.8795 and S2 surfacing 0.875/0.875/0.906 `[M]` 2026-11-11.

Session 18 (2026-11-24, 1274 s, real mic, offline **owner-stated**): first-audio p50 **5114 ms** `[M]` (n=17). Job 7 **579 s**. Numbers: `evals/reports/t034-session18-2026-11-24.md`.

## Read order
1. `PROJECT_STATUS.md` → 2. this file → 3. `TASKS.md` brief **T-039** (or P1 **T-034**) → 4. DECISIONS D-14, ADR-016 → 5. doc 10 §10 (role schema); doc 08 §7, §10.

## Decisions that matter now
- **D-14:** `local-offline` must behave exactly as before after every PL task. D-15, D-16, D-17 accepted 2026-12-06. **D-18:** local Postgres, not SQLite.
- **D-10:** this repo’s code is written by a Cursor Composer model. A non-Composer chat delegates; it does not edit application code.
- **T-038:** default profile is `local-offline`. Do not loosen the database-URL loopback check here (still always on).
- **T-034:** session 18 meets duration and p50 ≤ 6 s. The 20-flag week and delete-all are still open.
- **T-031:** model SHA-256 is still not in `config/models.yaml`. Do not invent hashes.
- **D-13:** filter false divergence before surfacing; no pronunciation stage 9 in P1.

## Gotchas
- **DB (D-18):** Postgres 16 container `english-coach-pg` on `127.0.0.1:5433` (system Postgres 18 owns 5432). `DOCKER_CONTEXT=default`. `app.sqlite` is a read-only archive (T-034 evidence).
- `export PATH="$HOME/.local/bin:$PATH" UV_PYTHON="$HOME/.local/bin/python3.12"`. `./scripts/run` starts Postgres when Docker works. Page token is per launch. Missing `websockets` → Talk upgrade 404 (`closed (1006)`).
- Speech files: `~/.local/share/english_coach/models/`. Bootstrap writes `spikes/out/models/`. On this machine those four dirs are symlinks.
- Frontend: `cd frontend && pnpm install && pnpm build`. Talk uplink stays closed until playback ends and the server is `listening`. Hands-free pause ~2 s ends the turn (T-036, 2000 ms `[E]`). No barge-in (D-04).
- Review URL: `/review/?session=<id>&job=<id>`. Delete-all stays disabled until the field is exactly `DELETE`.

## Immediate next steps
1. On owner go, implement **T-039** with `composer-2.5` (D-10): typed `models.yaml` v2 loader, same effective values, no behaviour change. Then T-040, T-041.
2. Owner: rate 20 confirmed flags over the week (valid / not / ASR). Session 18’s 14 confirmed rows are not that audit.
3. Delete-all stays unmeasured until the owner chooses to wipe the data dir.
