# P0 Spike Report (draft skeleton)

> **Status:** T-011 draft complete — awaiting **owner P0 exit approval** (not Approved v1). S2/S4/S5/S7 `[M]` on owner or AI-assisted ratings 2026-11-11.  
> **Hardware:** i5-11320H, 14 GiB RAM, CPU only (Iris Xe; Vulkan/iGPU no gain for Ollama prefill in S1).  
> **Updated:** 2026-11-11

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
| Owner planted read-aloud `[M]` 2026-11-11 | **CONDITIONAL** — surfacing **pass**; false-candidate rate **fail** (T-006) |
| Report | `S2-fidelity-owner-2026-11-11T11-50-47.948667+00-00.json` (aggregate only; 40/40 clips, QA clean) |
| Synthetic dress rehearsal | `S2-fidelity-synthetic-2026-11-09T07-32-12.250481+00-00.json` — **not an acceptance verdict** |

### Owner speech — filtered divergence (doc 08 §3; bar: surfacing ≥70%, false candidates ≤15%)

| ASR-A engine | A/B surfacing `[M]` | False candidate rate `[M]` | Mean WER A / B `[M]` |
|---|---|---|---|
| faster-whisper base.en int8 | 0.875 | 0.667 | 0.063 / 0.264 |
| sherpa Moonshine base en int8 | 0.875 | 0.600 | 0.081 / 0.264 |
| sherpa Parakeet TDT 0.6B v2 int8 | **0.906** | **0.538** | 0.037 / 0.264 |

**Verdict:** dual-pass **preserves most planted errors** (all engines ≥87.5% surfacing) but **too many spurious candidates** on real speech (54–67% of planted rows carry false filtered candidates; controls also noisy). **Adopt Parakeet as leading ASR-A candidate** for P1 (best surfacing + lowest false rate among three) with **stricter confidence / candidate gating** before production (P1 task). ASR-B mean WER 0.26 on owner clips vs 0.055 on TTS.

### Synthetic rehearsal (filtered divergence, TTS audio)

| Metric | Raw | After doc 08 §3 filter |
|---|---|---|
| A/B surfacing rate (planted) | 1.00 | 1.00 |
| False candidate rate (controls) | 0.67–0.80 (pre-filter) | **0.33** (1 kept on clean TTS; too few controls for ≤15% gate) |
| Mean WER A / B | 0.006 / 0.055 | — |

---

## S3 — Grammar detection + classification `[M]`

Model: **qwen3:4b-instruct**. Pipeline: corrector rewrite → `gec_diff` → code op + LLM type, ≥2/3 samples, dialect allow-list (**supersedes GECToR-primary plan**).

Gold: `evals/gold_gec.jsonl` — 30-row spot-check **`owner_reviewed_v1`** (2026-11-11). **Provenance: owner-approved, AI-assisted (external chatbot)** — not an independent owner linguistics review. Row fixes: gec_032 (a wedding), gec_033/064/065 → acceptable no-edit; gec_054/063/075 retained from prior pass.  
Report: `S3-gec-2026-11-11T12-01-54.411533+00-00.json` (offline recompute on T-007d checkpoint, 0 LLM calls). Prior gold: `S3-gec-2026-11-09T08-25-21.569498+00-00.json` (agent-suggested pass).

| Metric (confirmed tier) | Before (2026-11-09) | After (owner_reviewed_v1) | Bar (NFR-007 / P0) |
|---|---|---|---|
| Edit precision (strict) | **0.894** | **0.880** | ≥ 0.85 |
| Edit recall (strict) | **0.768** | **0.760** | ≥ 0.60 |
| Sentence precision / recall | 0.977 / 0.859 | 0.955 / 0.885 | — |
| Category accuracy (matched edits) | **0.84** | **0.78** | ≥ 0.60 |
| FPR correct / acceptable | 0 / 0.10 | 0 / 0.17 | precision-first |

Verdict: **CONDITIONAL PASS** — bars still met after owner_reviewed_v1; acceptable FPR rose (4/23 acceptable flagged at confirmed tier). Model outputs not re-run (offline recompute only). qwen3:1.7b **not viable** for analysis.

---

## S4 — Conversation quality `[M]` 2026-11-11

| Item | Result |
|---|---|
| Blind rating (T-008) | **Done** — `spikes/out/s4/ratings.csv` → `S4-blind-scored-2026-11-11T12-01-54.794965+00-00.json` |
| Provenance | **Owner-approved, AI-assisted (external chatbot)** — ranks reflect an external AI’s preference, not a live blind test by the learner; weaker evidence than NFR-007 ideal. |
| Auto metrics (generation) | All 3 models short replies (22–34 words), 100% follow-up questions, ~2.5% explicit correction (`S4-blind-gen-2026-11-09T06-14-27.542607+00-00.json`) |

### Human blind ranks (rank-only proxy scores 5/3/2 per criterion)

| Model | Mean rank | First place (of 10) | Mean overall (1–5) |
|---|---|---|---|
| **qwen3:4b-instruct** | **1.2** | **8** | **4.6** |
| gemma3:4b | 2.1 | 1 | 3.0 |
| qwen3:1.7b | 2.7 | 1 | 2.4 |

**Verdict:** **Adopt qwen3:4b-instruct** for conversation LLM (clear winner by rank; same model as analysis). Caveat: AI-assisted preference + derived criterion scores, not owner live ratings.

---

## S5 — Pronunciation

| Item | Result |
|---|---|
| Owner minimal pairs `[M]` 2026-11-11 | **FAIL** — downgrade / defer phoneme-level P3 feedback (T-010) |
| Report | `S5-pron-owner-2026-11-11T11-51-37.675617+00-00.json` (aggregate only; 60/60 takes, QA clean) |
| Synthetic rehearsal | `S5-pron-synthetic-2026-11-09T07-27-56.347512+00-00.json` — Kokoro TTS, not L2 speaker |

### Owner speech (wav2vec2 phone recogniser; 30 contrasts × careful + planted)

| Metric `[M]` | Value | Bar (doc 03 / spike) |
|---|---|---|
| Planted recall | **0.60** | ≥0.70 precision-style usability |
| Careful false-alarm rate | **0.63** | low (synthetic 0.03) |
| Flag precision | **0.49** | ≥0.70 (`acceptance_precision_ge_0_70`) |

**Verdict:** **FAIL.** Model flags correct speech more often than it catches deliberate mispronunciations; unsuitable for automatic phoneme coaching on this stack without a different model or human-in-the-loop. **Recommendation:** keep fluency/duration metrics in MVP; **postpone** phoneme-flag Practice features to P3+ with new evidence (or owner judgement study per NFR-007).

| Metric (synthetic) | Value |
|---|---|
| Planted recall | 0.87 |
| Careful false-alarm rate | 0.03 |
| Precision | 0.96 |

---

## S5b — Pronunciation re-test (T-087)

Re-scores the owner's **existing 60/60** S5 minimal-pair takes (no new recordings) with two CC BY 4.0 phone recognisers:

| Model | Package / weights | Licence `[S]` |
|---|---|---|
| ZIPA-Cr-small int8 | `sherpa-onnx` zipformer CTC (`sherpa-onnx-zipa-small-crctc-multi-lang-int8-2026-02-12`) | CC BY 4.0 (ZIPA paper); runtime Apache-2.0 (`sherpa-onnx`) |
| POWSM-CTC int8 | `allan-valin/powsm-ctc-onnx` via **onnxruntime** (transitive in uv env) | CC BY 4.0 (espnet/powsm derivative); runtime MIT (`onnxruntime`) |

Report: `S5b-pron-owner-2026-12-11T13-30-00.280954+00-00.json` (aggregate only).

### Owner speech `[M]` 2026-12-11

| Model | Planted recall | Careful false-alarm rate | Flag precision | Peak RSS (MB) | Mean RTF |
|---|---:|---:|---:|---:|---:|
| ZIPA-Cr-small int8 | **0.40** | **0.77** | **0.34** | **172** | **0.012** |
| POWSM-CTC int8 | **0.33** | **0.77** | **0.30** | **348** | **0.085** |

Pass bar (same as S5 spike, doc 03 / ROADMAP): flag precision ≥ **0.70**; careful-speech false alarm ≤ **0.20** `[E]`.

**Verdict:** **FAIL** on **both** models (neither hits precision; both far above the false-alarm cap). Do **not** treat a single-model pass as a product pass without **owner sign-off** (two models, one fixed 60-take set).

**Result use (P3 shape):** **Fail** → re-scope P3 per ROADMAP: read-aloud **word** recognition, minimal-pair **recognisability**, shadowing with pitch/energy/timing vs Kokoro reference; **no phoneme verdicts**. If a future spike clears the bar on both metrics, P3 may plan phoneme practice on read-aloud items.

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
| ASR planted surfacing ≥ 70% | S2 owner filtered surfacing 0.875–0.906 `[M]` | **Go** (false-candidate noise **not** go — see S2) |
| Peak RAM ≤ 6.5 GB | 5.5 GB soak `[M]` | **Go** |
| GEC confirmed precision ≥ 85% | 0.880 on `owner_reviewed_v1` `[M]` T-007g | **Go** (AI-assisted spot-check) |
| Bootstrap / env | uv + Ollama + hooks `[M]` | **Go** |
| Conversation model chosen | S4 → **qwen3:4b-instruct** `[M]` | **Go** (weaker evidence; see S4) |
| Pronunciation spike | S5 owner precision 0.49 `[M]` | **No-go** for phoneme flags; fluency-only OK |
| S2 false-candidate rate | 54–67% on owner speech | **Conditional** — needs P1 gating |

### P0 outcome (2026-11-11)

**Owner approved conditional GO to Phase 1 (D-13).** Spikes complete. Do not ship wav2vec2 phoneme flags in MVP (S5 fail); tighten dual-pass candidate gating and filter false candidates before surfacing in P1 (S2 conditional); re-check turn latency on real voice. Gold `gec_064` rechecked 2026-11-11: correction kept (numbers above used the no-edit label).

---

## Adopted configuration

See `config/models.yaml`: analysis + conversation **qwen3:4b-instruct**, ASR-B **wav2vec2-base-960h**, TTS **Kokoro**, ASR-A **Parakeet leading** (S2 owner conditional), pronunciation phoneme path **deferred (S5 fail; S5b also fail 2026-12-11)**.

---

## Open risks

1. Real voice + real coach replies may raise p50 above synthetic (ADR-013 min first chunk ~8 words).
2. Dual-pass **false candidate rate** on owner speech (54–67%) — needs confidence gate + filter work in P1.
3. ASR-confidence gate in doc 05 §3.1(d) **untested**.
4. Post-session analysis ~8 s/sentence × 3 samples — 10-min session grammar pass may approach NFR-006 limit (consider 2 samples or idle-time analysis).
