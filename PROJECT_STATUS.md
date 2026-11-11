# PROJECT_STATUS

> Read this first in every new session (≈60 lines). Keep it current; keep it short. **Updated:** 2026-11-11

## Now
- **Phase:** P0 — Feasibility & Foundation (**in progress**; S4 blind rating outstanding).
- **Code:** `spikes/` harness + eval runners (`tests/spikes/` green); **`backend/` not started**.
- **Spikes done (agent, `[M]` on synthetic/TTS audio unless noted):** S1 latency · S3 grammar (conditional pass) · S6/S7 full loop + 15-min soak.
- **S3 (T-007, qwen3:4b-instruct):** confirmed-tier edit **P .871 / R .747** (agent-reviewed gold v0.1; **provisional until owner 30-row spot-check**); sentence P .98 / R .86; category .85. Design: corrector → diff → code op + LLM type (`DECISIONS` 2026-11-09).
- **S6/S7:** 4b pipelined+pre-warm `total_first_audio_s` p50 **4.3–4.7 s** on Kokoro-synth clips (D-04 **>8 s gate not triggered**; P0 exit target ≤6 s met); soak peak total RSS **5.5 GB**, swap-out **0**.
- **S2 (T-006) `[M]` owner 2026-11-11:** filtered planted surfacing **0.875–0.906** (pass ≥70%); false-candidate rate **0.54–0.67** (fail ≤15%). Parakeet best among ASR-A candidates. **Conditional.**
- **S5 (T-010) `[M]` owner 2026-11-11:** planted recall **0.60**, careful false alarm **0.63**, precision **0.49** (fail vs ≥0.70). **Defer phoneme-level P3.**
- **Next (owner):** S4 blind rating (`spikes/out/s4/RATE_ME.md` → `spikes.score_s4`).
- **Next (agent):** T-011 finalize after S4; **T-012** when go/no-go clear.

## Document status
| Doc | State | Doc | State |
|---|---|---|---|
| 01 Vision | Draft | 08 AI/speech arch | Draft — P0 S3/ASR updates |
| 02 Market research | Draft | 09 Data model | Draft |
| 03 Local AI feasibility | Draft — partial `[M]` | 10 LLD/API | Draft |
| 04 Requirements | Draft | 11 Security/privacy | Draft |
| 05 Learning methodology | Draft | 12 Testing | Draft |
| 06 Product design | Draft | 13 Cursor workflow | Draft |
| 07 HLD | Draft | DECISIONS/TASKS/ROADMAP | Current |

## Top risks (details: docs 03, 08)
1. **Turn latency on real voice/prompts** — synthetic p50 OK; re-check in P1 (ADR-013).
2. **ASR error preservation** — dual-pass surfacing OK on owner speech; **high false-candidate rate** needs P1 gating.
3. **False grammar flags** — S3 bar met on agent gold; owner spot-check + disputes in app.
4. **RAM (14 GB)** — S7 soak within budget; sequential loading remains required.
5. **Conversation model choice** — S4 owner rating pending.

## Open owner actions
D-02 profile supplied; T-007g done. **Remaining P0 gate:** S4 conversation blind rating (T-008).

## Verification
- `uv run pytest -q` and `uv run ruff check .` — run before commits.
- `python3 scripts/docs_check.py` — static doc/skill lint.
