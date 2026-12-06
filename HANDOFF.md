# HANDOFF

> **Updated:** 2026-12-06 · **Phase:** P1 (owner exit open) + **PL Platform** (D-14) · **P0 exit:** D-13

## Project in one paragraph
Voice-first English coach; default `local-offline` profile is offline and free, `hosted` profile (D-14, phase PL) serves web + Flutter Android with per-role providers (local or paid API). **Learner Model** (evidence → mastery) is the only state writer. **Conversation** (no live correction) + **Practice** (P2). Stack: Ollama, local ASR/TTS, SQLite, FastAPI + Next.js static export (D-11/ADR-014). Personal data in `~/.local/share/english_coach/` only. HW: i5-11320H, 14 GB RAM, CPU.

## Where we are
**PL design done (T-037, 2026-12-06):** D-14 accepted; ADR-016 provider registry, ADR-017 API v1, ADR-018 per-user data, ADR-019 runtime split; docs 04, 07–12 have PL sections; tasks T-038…T-055 in TASKS. No code changed yet.
**P0 done (D-13).** **T-013…T-033 + T-035 + T-036 done.** **T-034 open.** UI through Settings. **T-036** (`ec4f913`): hands-free silence **2000 ms** `[E]`. **T-033:** locked GEC precision 0.8795 and S2 surfacing 0.875/0.875/0.906 `[M]` 2026-11-11. False-candidate rate is printed, not gated.

Session 18 (2026-11-24, 1274 s, real mic, offline **owner-stated**): first-audio p50 **5114 ms** `[M]` (n=17, nearest-rank; 4 replies > 6 s). Job 7 finished in **579 s** (under AC-2’s 10 min): grammar ok (42 sentences, 126 calls, 0 invalid), 15 observations (14 confirmed, 1 suspected), focus 3, LLM summary, ASR-B verbatim on 16/16 learner turns. Pauses/min is 0 (max within-turn gap 0 ms, floor 250 ms). Numbers: `evals/reports/t034-session18-2026-11-24.md`. Session 16 (7.3 s, 739 s, network unknown) is the previous sample. One dispute total (`did_not_say`, session 13). Delete-all not run.

## Read order
1. `PROJECT_STATUS.md` → 2. this file → 3. `TASKS.md` PL table + brief **T-038** (or P1 **T-034**) → 4. DECISIONS D-14…17, ADR-016…019 → 5. doc 10 §10 / doc 08 §10 as the task needs.

## Decisions that matter now
- **D-14:** `local-offline` must behave exactly as before after every PL task; all P1 tests and locked evals stay green. D-15 VM + Compose, D-16 Postgres + S3 audio, D-17 Google Sign-In: all accepted 2026-12-06.
- **D-10 (owner 2026-11-19):** a chat that is already a Cursor model implements in that chat. Do not start a `composer-*` Task subagent. Delegate only when the session is not a Cursor model.
- **T-034:** session 18 meets the 10-minute and p50 ≤ 6 s bars (5.1 s `[M]`). Offline is owner-stated, not measured. No D-04 re-plan from this run. The 20-flag week and delete-all are still open.
- **T-031:** model SHA-256 is still not in `config/models.yaml`. Do not invent hashes.
- **T-030:** no API to change Kokoro voice or `audio_retention_days`.
- **T-032:** in-process guard only. Doc 12's `docker --network none` run is still open.
- **T-036:** hands-free end-of-speech is 2000 ms `[E]` on the segment tracker only. No barge-in (D-04).
- **D-13:** filter false divergence before surfacing; no pronunciation stage 9 in P1.

## Gotchas
- **DB (D-18):** Postgres 16 container `english-coach-pg` on `127.0.0.1:5433` (not 5432: system Postgres 18). Docker CLI defaults to the stopped Desktop context: use `DOCKER_CONTEXT=default`. Tests need it up; each test gets its own schema. `app.sqlite` is a read-only archive now (T-034 evidence lives there).
- `export PATH="$HOME/.local/bin:$PATH" UV_PYTHON="$HOME/.local/bin/python3.12"`. `./scripts/run` starts Postgres when Docker works, then `python -m backend.main`. Check for a stale server with `pgrep -af 'backend.main'`; the page token is per launch.
- A missing `websockets` install makes Uvicorn return 404 on `/ws/session/` (`closed (1006)`). `models.yaml` `keep_alive: managed` is not an Ollama duration; analysis uses `config/app.yaml` `conversation.keep_alive` (`30m`).
- Speech files are read from `~/.local/share/english_coach/models/`. Bootstrap writes `spikes/out/models/`. On this machine those four dirs are symlinks.
- Frontend: `cd frontend && pnpm install && pnpm build`. `readToken()` caches the first good value.
- Talk uplink stays closed until playback is finished and the server is `listening`. A hands-free pause of about 2 s ends the turn.
- Review URL: `/review/?session=<id>&job=<id>`. Learner audio and the export zip need `X-Coach-Token`. Delete-all stays disabled until the field is exactly `DELETE`.

## Immediate next steps
0. Owner is reading the PL plan; on go, implement T-038 → T-041 with `composer-2.5` (D-10). No code started.
1. Owner: rate 20 confirmed flags over the week (valid / not / ASR). Session 18’s 14 confirmed rows are not that audit. One dispute is not that audit.
2. Delete-all stays unmeasured until the owner chooses to wipe the data dir.
3. AC-1 on session 18: duration and p50 pass `[M]`; offline stays owner-stated. AC-2 time passed on job 7 (579 s).
