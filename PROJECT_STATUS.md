# PROJECT_STATUS

> Read this first in every new session (≈60 lines). Keep it current; keep it short. **Updated:** 2026-11-11

## Now
- **Phase:** P0 — Feasibility & Foundation (**in progress** — T-011 draft done; **owner P0 exit approval** still required).
- **Code:** `spikes/` harness + eval runners (`tests/spikes/` green); **`backend/` not started**.
- **Spikes done (agent, `[M]` on synthetic/TTS audio unless noted):** S1 latency · S3 grammar (conditional pass) · S6/S7 full loop + 15-min soak · **S4 conversation (AI-assisted blind ranks)**.
- **S3 (T-007g, qwen3:4b-instruct):** confirmed-tier edit **P .880 / R .760** on **`owner_reviewed_v1`** gold (AI-assisted external chatbot spot-check; offline recompute); sentence P .96 / R .89; acceptable FPR .17.
- **S4 (T-008):** **qwen3:4b-instruct** chosen (8/10 first place, mean rank 1.2) — owner-approved, **AI-assisted** ranks, weaker evidence.
- **S6/S7:** 4b pipelined+pre-warm `total_first_audio_s` p50 **4.3–4.7 s** on Kokoro-synth clips (D-04 **>8 s gate not triggered**; P0 exit target ≤6 s met); soak peak total RSS **5.5 GB**, swap-out **0**.
- **S2 (T-006) `[M]` owner 2026-11-11:** filtered planted surfacing **0.875–0.906** (pass ≥70%); false-candidate rate **0.54–0.67** (fail ≤15%). **Conditional.**
- **S5 (T-010) `[M]` owner 2026-11-11:** planted recall **0.60**, careful false alarm **0.63**, precision **0.49** (fail vs ≥0.70). **Defer phoneme-level P3.**
- **Next (owner):** Approve **P0 exit** / conditional GO (`docs/research/p0-spike-report.md`); then T-012 LLD task break.
- **Next (agent):** T-012 when go/no-go approved.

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
3. **False grammar flags** — S3 bar met on `owner_reviewed_v1`; acceptable FPR 17% on confirmed tier.
4. **RAM (14 GB)** — S7 soak within budget; sequential loading remains required.
5. **Conversation model** — S4 evidence is AI-assisted, not live owner blind test.

## Open owner actions
**P0 exit approval** after reading `p0-spike-report.md` (conditional GO proposed). D-02 profile supplied.

## Verification
- `uv run pytest -q` and `uv run ruff check .` — run before commits.
- `python3 scripts/docs_check.py` — static doc/skill lint.
