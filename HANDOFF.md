# HANDOFF

> **Updated:** 2026-12-08 · **Phase:** P1 (owner exit open) + **PL Platform** (D-14, T-055 open) · **P0 exit:** D-13

## Project in one paragraph
Voice-first English coach; default `local-offline` profile is offline and free, `hosted` profile (D-14, phase PL) serves web + Flutter Android with per-role providers (local or paid API). **Learner Model** (evidence → mastery) is the only state writer. Stack: Ollama, local ASR/TTS, Postgres 16 (D-18), FastAPI + Next.js static export (D-11/ADR-014) + Flutter Android (`mobile/`). Personal data in `~/.local/share/english_coach/` only.

## Where we are
**T-062 is done.** ADR-020 smoke `fake` providers (conversation LLM + TTS) gate on `hosted` + `ENGLISH_COACH_SMOKE_FAKES=1`. `deploy/models.smoke.yaml` points fake roles at fixed reply + one PCM chunk; VAD/ASR use lightweight stubs when smoke fakes are on (no speech weights in the image). `scripts/compose_smoke` appends smoke env; `scripts/compose_smoke_ws.py` runs one scripted turn after health checks. **4** unit tests `[M]`; ruff clean. **Docker was down** — no Compose pass this session. **T-055 not closed.**

## Read order
1. `PROJECT_STATUS.md` → 2. this file → 3. `TASKS.md` (**T-063** brief) → 4. ADR-020 in `DECISIONS.md`.

## Decisions that matter now
- **ADR-020:** `fake` only for conversation LLM + TTS with smoke env; never `analysis_llm` / `asr_b`; shipped `config/models.yaml` unchanged.
- **T-055:** PL exit still needs device TLS Talk → Review, load test, **live** `compose_smoke` on Docker, metering (T-063), Play Store.

## Gotchas
- Compose smoke needs `ENGLISH_COACH_SMOKE_FAKES=1` and `ENGLISH_COACH_MODELS_CONFIG=deploy/models.smoke.yaml` on API (and worker if sharing models config).
- Hosted WS ticket subprotocol is `coach.token.<ticket>`, not `coach.ticket.`.
- `deploy/env`, `mobile/build/`, and untracked eval reports stay unstaged.

## Immediate next steps
1. **T-063** — hosted usage rows + 600 s session cap (ADR-021); tests first.
2. Run **`bash scripts/compose_smoke`** when Docker is up to confirm the scripted turn end-to-end.
3. **T-055** owner/agent exit gaps; do not mark PL done.
4. **T-064** queued after T-063 (Emma-only commits / `.cursor/` publish hygiene).