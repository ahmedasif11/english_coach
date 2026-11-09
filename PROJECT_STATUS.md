# PROJECT_STATUS

> Read this first in every new session (≈60 lines). Keep it current; keep it short. **Updated:** 2026-11-09

## Now
- **Phase:** P0 — Feasibility & Foundation (**in progress**; owner-dependent spikes S2/S4/S5 outstanding).
- **Code:** `spikes/` harness + eval runners (`tests/spikes/` green); **`backend/` not started**.
- **Spikes done (agent, `[M]` on synthetic/TTS audio unless noted):** S1 latency · S3 grammar (conditional pass) · S6/S7 full loop + 15-min soak.
- **S3 (T-007, qwen3:4b-instruct):** confirmed-tier edit **P .871 / R .747** (agent-reviewed gold v0.1; **provisional until owner 30-row spot-check**); sentence P .98 / R .86; category .85. Design: corrector → diff → code op + LLM type (`DECISIONS` 2026-11-09).
- **S6/S7:** 4b pipelined+pre-warm `total_first_audio_s` p50 **4.3–4.7 s** on Kokoro-synth clips (D-04 **>8 s gate not triggered**; P0 exit target ≤6 s met); soak peak total RSS **5.5 GB**, swap-out **0**.
- **Next (owner):** S2 + S5 recordings (`spikes/OWNER_RECORDING.md`), S4 blind rating (`spikes/out/s4/RATE_ME.md`), gold spot-check (`docs/research/gold-gec-owner-review.md`, T-007g).
- **Next (agent):** T-011 `docs/research/p0-spike-report.md` + `config/models.yaml` (in progress); go/no-go after owner data.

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
2. **ASR error preservation** — dual-pass + divergence filter coded; **S2 on owner speech pending**.
3. **False grammar flags** — S3 bar met on agent gold; owner spot-check + disputes in app.
4. **RAM (14 GB)** — S7 soak within budget; sequential loading remains required.
5. **Conversation model choice** — S4 owner rating pending.

## Open owner actions (not blocking doc prep)
D-02 profile supplied. Remaining P0 gates: owner recordings (S2/S5), S4 ratings, gold spot-check (T-007g).

## Verification
- `uv run pytest -q` and `uv run ruff check .` — run before commits.
- `python3 scripts/docs_check.py` — static doc/skill lint.
