# HANDOFF

> **Updated:** 2026-11-20 · **Phase:** P1 · **P0 exit:** D-13

## Project in one paragraph
Offline, free, voice-first English coach. **Learner Model** (evidence → mastery) is the only state writer. **Conversation** (no live correction) + **Practice** (P2). Stack: Ollama, local ASR/TTS, SQLite, FastAPI + Next.js static export (D-11/ADR-014). Personal data in `~/.local/share/english_coach/` only. HW: i5-11320H, 14 GB RAM, CPU.

## Where we are
**P0 done (D-13).** **T-013…T-033 + T-035 + T-036 done.** **T-034 open.** Backend loop closed on fakes and, on 2026-11-20, on session 13. UI through Settings. **T-036** (`ec4f913`): hands-free silence **2000 ms** `[E]`. **T-033:** locked GEC precision 0.8795 and S2 surfacing 0.875/0.875/0.906 `[M]` 2026-11-11. False-candidate rate is printed, not gated.

Session 13 (7.1 min, real mic, network **on**): first-audio p50 **6412 ms** `[M]` (n=12, nearest-rank; 8 replies > 6 s). Job 5 finished in **288 s** with grammar ok (18 sentences, 54 calls, 0 invalid), 6 observations (5 confirmed, 1 disputed `did_not_say`), focus 3, LLM summary, ASR-B `text_verbatim` on 12/12 learner turns. Export returned 24,569,146 bytes (13 sessions, 61 audio files). Pauses/min is 0 because the max word gap was 159 ms (floor 250 ms); timestamps were present. Numbers: `evals/reports/t034-session13-2026-11-20.md`.

## Read order
1. `PROJECT_STATUS.md` → 2. this file → 3. `TASKS.md` P1 table **T-034** → 4. doc 04 §4 (AC-1, AC-2, AC-3, AC-7).

## Decisions that matter now
- **D-10 (owner 2026-11-19):** a chat that is already a Cursor model implements in that chat. Do not start a `composer-*` Task subagent. Delegate only when the session is not a Cursor model.
- **T-034:** do not treat session 12 (4.4 s) or session 13 (6.4 s) as an AC-1 pass. A valid run is 10 minutes with the network disabled. A p50 over 6 s on that run is a D-04 re-plan talk.
- **T-031:** model SHA-256 is still not in `config/models.yaml`. Do not invent hashes.
- **T-030:** no API to change Kokoro voice or `audio_retention_days`.
- **T-032:** in-process guard only. Doc 12's `docker --network none` run is still open.
- **T-036:** hands-free end-of-speech is 2000 ms `[E]` on the segment tracker only. No barge-in (D-04).
- **D-13:** filter false divergence before surfacing; no pronunciation stage 9 in P1.

## Gotchas
- `export PATH="$HOME/.local/bin:$PATH" UV_PYTHON="$HOME/.local/bin/python3.12"`. The live server (2026-11-20) already has `--group speech --group pron`. Restart only if that process dies; the page token is per launch.
- A missing `websockets` install makes Uvicorn return 404 on `/ws/session/` (`closed (1006)`). `models.yaml` `keep_alive: managed` is not an Ollama duration; analysis uses `config/app.yaml` `conversation.keep_alive` (`30m`).
- Speech files are read from `~/.local/share/english_coach/models/`. Bootstrap writes `spikes/out/models/`. On this machine those four dirs are symlinks.
- Frontend: `cd frontend && pnpm install && pnpm build`. `readToken()` caches the first good value.
- Talk uplink stays closed until playback is finished and the server is `listening`. A hands-free pause of about 2 s ends the turn.
- Review URL: `/review/?session=<id>&job=<id>`. Learner audio and the export zip need `X-Coach-Token`. Delete-all stays disabled until the field is exactly `DELETE`.

## Immediate next steps
1. Owner: one **10-minute** conversation with the network disabled. Record first-audio p50 the same way (coach `tts_first_ms`, nearest-rank). Do not invent it.
2. Owner: rate 20 confirmed flags over the week (valid / not / ASR). One dispute is not that audit.
3. Delete-all stays unmeasured until the owner chooses to wipe the data dir.
