# HANDOFF

> **Updated:** 2026-11-13 · **Phase:** P1 · **P0 exit:** D-13

## Project in one paragraph
Offline, free, voice-first English coach. **Learner Model** (evidence → mastery) is the only state writer. **Conversation** (no live correction) + **Practice** (P2). Stack: Ollama, local ASR/TTS, SQLite, FastAPI + Next.js static export (D-11/ADR-014). Personal data in `~/.local/share/english_coach/` only. HW: i5-11320H, 14 GB RAM, CPU.

## Where we are
**P0 done (D-13).** **T-013…T-026 + T-035 done.** Backend loop closed on fakes: talk → analysis stages 1–8, 10–11 → Review row → session `analyzed`; export/delete/retention work. **T-026:** `frontend/` Next.js export (next 15.5.29, react 19.2.9, pnpm, Vitest) served by FastAPI on port 8765 (`api/static_ui.py`, registered last); `__COACH_TOKEN__` in HTML replaced per launch, static routes Host-checked, client in `frontend/src/api/` (token cached, `ApiError`, `wsProtocols`). One page shows health + profile. **452** pytest + 1 skipped, 14 Vitest. **Nothing has run on real Ollama yet.**

## Read order
1. `PROJECT_STATUS.md` → 2. this file → 3. `TASKS.md` P1 table T-027 row (no brief yet — write it) → 4. doc 06 §2–3 (J1, Setup/Onboarding screens), FR-002/003, D-02 profile, `.cursor/rules/frontend-nextjs.mdc` → 5. `frontend/src/{api,app}`, `backend/app/api/{rest,schemas}.py` (health, profile, facts).

## Decisions that matter now
- **DECISIONS 2026-11-13 T-026 (agent, owner may veto):** token via HTML injection (no unauthenticated bootstrap endpoint); static UI Host-checked; dev loop = `pnpm build` + FastAPI (no `next dev` against the backend: Origin :3000 is rejected).
- **DECISIONS 2026-11-13 T-025 / T-024:** promotion rules, curated Review "why" texts, coarse category → concept map.
- **D-13:** filter false divergence before surfacing; no pronunciation stage 9 in P1. **D-10:** code → Composer family.
- **ADR-013 / ADR-005:** shared `num_ctx`; live models in-process, only ASR-B in a subprocess.

## Gotchas
- `export PATH="$HOME/.local/bin:$PATH" UV_PYTHON="$HOME/.local/bin/python3.12"`; pytest under `timeout 180`, then `pgrep -af pytest`.
- Frontend: `cd frontend && pnpm install && pnpm build` (network only at install). The export contains the placeholder twice (meta + RSC payload); `.txt` RSC payloads are not injected, so always use `readToken()` (cached), never read the meta later.
- Static catch-all skips `/api` and `/ws` via `StaticUIAPIRoute.matches`; new API routes still work if added after `create_app`.
- Tests build settings with `load_settings().model_copy(update=...)`; conftest guard fails the suite if the real data dir changes.
- A permanently failed job leaves the session `analyzing`; the UI must read `/jobs/{id}` (T-029).
- Server returns to `listening` as soon as audio is sent; client must hold capture until playback ends (T-028). Silero not fetched yet: `scripts/fetch_speech_models --only silero`.
- Follow-ups: CSP for the UI (Next inline scripts need hashes); `pnpm audit` highs on transitive sharp/postcss (build-time only); NFR-006 analysis time (T-033).

## Immediate next steps
1. **T-027** Setup/Health + Onboarding UI (mic test, offline badge, profile seed D-02): write the brief, delegate to composer.
2. **Owner smoke (recommended now):** one real session with Ollama + Kokoro → first real findings, Review JSON, `stages.4.result.totals.llm_ms`, AC-1 p50.
