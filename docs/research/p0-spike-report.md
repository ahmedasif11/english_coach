# P0 Spike Report (draft skeleton)

> **Status:** T-011 in progress — measured tables from `spikes/reports/`; owner spikes marked **PENDING-OWNER**.  
> **Hardware:** i5-11320H, 14 GiB RAM, CPU only (Iris Xe; Vulkan/iGPU no gain for Ollama prefill in S1).  
> **Updated:** 2026-11-09

## Latency thresholds (D-04)

| Threshold | Value | Use |
|---|---|---|
| P0 **exit target** | p50 **≤ 6 s** end-of-utterance → first coach audio | ROADMAP P0 exit; "achievable" with pipelined LLM→TTS + pre-warm (ADR-013) |
| D-04 **re-plan trigger** | p50 **> 8 s** | Must re-plan UX/models before P1 build |

**Validity:** All full-loop p50/p95 numbers below are on **Kokoro-synthesised** learner clips (not owner voice), with faster-whisper `base.en` as ASR-A and simulated short coach replies (1–2 sentences in spike — may **underestimate** real first-chunk latency; DECISIONS 2026-11-09). Re-verify in P1 (T-011 acceptance).

---

## S1 — Component latency `[M]`

Report files: `S1-llm-*.json`, `S1-asr-*.json`, `S1-tts-*.json`, `S1-vulkan-ab-*.json`.

### LLM (Ollama, generation tok/s, short `num_predict=40`, cold prefill legs)

| Model | Gen tok/s `[M]` | Notes |
|---|---|---|
| qwen3:4b-instruct | ~11.8 | Analysis + S3 |
| gemma3:4b | ~13.9 | S4 candidate |
| qwen3:1.7b | ~26.9 | Latency fallback |

### ASR-A on TTS speech (RTF p50, peak RSS p50, 3/8/15 s clips)

| Engine | RTF p50 `[M]` | Peak RSS p50 (MB) |
|---|---|---|
| faster-whisper base.en int8 | 0.056 | ~348 |
| sherpa Moonshine base en int8 | 0.039 | ~466 |
| sherpa Parakeet TDT 0.6B v2 int8 | 0.056 | ~1239 |

### TTS (3-sentence bench, Kokoro vs Piper)

| Engine / voice | RTF p50 `[M]` | TTFA p50 (s) |
|---|---|---|
| kokoro-af_sarah (US) | ~0.34 | ~1.17 |
| kokoro-bf_emma (UK) | ~0.34 | ~1.13 |
| piper-subprocess | ~0.41–0.69 | n/a |

Vulkan/iGPU: **no meaningful gain**; Ollama drops Iris Xe by default (`S1-vulkan-ab`).

---

## S2 — ASR fidelity (dual-pass)

| Item | Result |
|---|---|
| Owner planted read-aloud | **PENDING-OWNER** (T-006) |
| Synthetic dress rehearsal | `S2-fidelity-synthetic-2026-11-09T07-32-12.250481+00-00.json` — **not an acceptance verdict** |

### Synthetic rehearsal (filtered divergence, TTS audio)

| Metric | Raw | After doc 08 §3 filter |
|---|---|---|
| A/B surfacing rate (planted) | 1.00 | 1.00 |
| False candidate rate (controls) | 0.67–0.80 (pre-filter) | **0.33** (1 kept on clean TTS; too few controls for ≤15% gate) |
| Mean WER A / B | 0.006 / 0.055 | — |

---

## S3 — Grammar detection + classification `[M]`

Model: **qwen3:4b-instruct**. Pipeline: corrector rewrite → `gec_diff` → code op + LLM type, ≥2/3 samples, dialect allow-list (**supersedes GECToR-primary plan**).

Gold: `evals/gold_gec.jsonl` v0.1 (agent-reviewed; **provisional until T-007g owner spot-check**).  
Report: `S3-gec-2026-11-09T05-52-15.625252+00-00.json` (offline recompute on T-007d checkpoint, 0 LLM calls).

| Metric (confirmed tier) | Value | Bar (NFR-007 / P0) |
|---|---|---|
| Edit precision | **0.871** | ≥ 0.85 |
| Edit recall | **0.747** | ≥ 0.60 (report honestly) |
| Sentence precision / recall | 0.977 / 0.859 | — |
| Category accuracy (matched edits) | **0.85** | ≥ 0.60 |
| FPR correct / acceptable | 0 / 0.10 | precision-first |

Verdict: **CONDITIONAL PASS** (design + metrics on agent gold). qwen3:1.7b **not viable** for analysis.

---

## S4 — Conversation quality

| Item | Result |
|---|---|
| Blind owner rating | **PENDING-OWNER** (T-008; `spikes/out/s4/RATE_ME.md`) |
| Auto metrics (generated) | All 3 models short replies (22–34 words), 100% follow-up questions, minimal live correction |

---

## S5 — Pronunciation

| Item | Result |
|---|---|
| Owner minimal pairs | **PENDING-OWNER** (T-010) |
| Synthetic rehearsal | `S5-pron-synthetic-2026-11-09T07-27-56.347512+00-00.json` — Kokoro TTS, not L2 speaker |

| Metric (synthetic) | Value |
|---|---|
| Planted recall | 0.87 |
| Careful false-alarm rate | 0.03 |
| Precision | 0.96 |

---

## S6 / S7 — Full loop latency + memory soak `[M]`

Reports: `S6-loop-latency-2026-11-08T16-56-23.146646+00-00.json`, `S7-loop-soak-2026-11-08T17-14-53.054304+00-00.json`.

### Turn latency `total_first_audio_s` (qwen3:4b-instruct, pipelined)

| Mode | p50 (s) | p95 (s) |
|---|---|---|
| pipelined, pre-warm **off** | **4.34** | 9.07 |
| pipelined, pre-warm **on** | **4.70** | 11.79 |
| sequential, pre-warm off | **7.36** | 11.94 |
| qwen3:1.7b pipelined | 3.07 | 8.61 |

### 15-min soak (4b, pipelined + pre-warm)

| Metric | Value |
|---|---|
| p50 / p95 `total_first_audio_s` | **4.74** / **9.54** s |
| Peak total RSS | **5523 MB** |
| Swap out pages | **0** |
| Prefix resets | 5 / 41 turns |

**D-04:** p50 **≤ 8 s** on synthetic audio ⇒ **re-plan NOT triggered**. P0 **≤ 6 s exit** met for pipelined legs (caveat: short simulated replies).

---

## Go / no-go vs ROADMAP P0 exit criteria

| Criterion | Evidence | Status |
|---|---|---|
| p50 turn ≤ 6 s achievable | 4b pipelined p50 4.3–4.7 s `[M]` synthetic | **Go** (conditional on P1 re-check) |
| p50 > 8 s re-plan | Not triggered | **Go** |
| ASR planted surfacing ≥ 70% | Owner S2 | **PENDING-OWNER** |
| Peak RAM ≤ 6.5 GB | 5.5 GB soak `[M]` | **Go** |
| GEC confirmed precision ≥ 85% | 0.871 on agent gold v0.1 `[M]` | **Conditional go** (T-007g) |
| Bootstrap / env | uv + Ollama + hooks `[M]` | **Go** |
| Conversation model chosen | S4 | **PENDING-OWNER** |
| Pronunciation spike | S5 owner | **PENDING-OWNER** |

### Recommended P0 outcome (pre-owner)

**Conditional GO to P1 planning (T-012)** for architecture and app skeleton **only after** owner completes S2/S4/S5/007g, or owner explicitly accepts proceeding with documented gaps.

---

## Adopted configuration

See `config/models.yaml`: analysis **qwen3:4b-instruct**, ASR-B **wav2vec2-base-960h**, TTS **Kokoro**, conversation + ASR-A **TBD**.

---

## Open risks

1. Real voice + real coach replies may raise p50 above synthetic (ADR-013 min first chunk ~8 words).
2. ASR-confidence gate in doc 05 §3.1(d) **untested**.
3. S3 gold labels still agent-written; owner spot-check may shift edit precision.
4. Post-session analysis ~8 s/sentence × 3 samples — 10-min session grammar pass may approach NFR-006 limit (consider 2 samples or idle-time analysis).
