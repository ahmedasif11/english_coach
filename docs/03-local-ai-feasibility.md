# 03 — Local AI Feasibility & Technology Selection

> **Status:** Draft v0.2 — P0 exit **D-13** (2026-11-11); S1–S7 measured; see `docs/research/p0-spike-report.md`.
> **Researched:** 2026-11-08; **measured:** 2026-11-08/09. Labels: `[M]` measured on reference HW, `[S]` third-party benchmark/source (different hardware), `[E]` estimate, `[V]` verify later.
> **Summary:** A fully local coach is **feasible but constrained**. The reference machine is CPU-only with 14 GB RAM, so we pick small, quantised models, run heavy models *sequentially*, and accept **5–8 s** turn latency (`[E]`). Conversation LLM ≈ 4B-class; ASR must be checked for error-preservation; coach voice = Kokoro; pronunciation = wav2vec2 phoneme recognition (practice signal only); voice cloning is possible on CPU but low-value and deferred.

## 1. Reference machine (measured 2026-11-08)
| Item | Value | Implication |
|---|---|---|
| CPU | Intel i5-11320H, 4C/8T, AVX2 + AVX-512 | Decent for int8; memory-bandwidth-bound LLM decode |
| RAM | 14 GiB total (≈5.7 GiB free with Cursor+browser open; swap 4 GiB) | **App budget ≈ 7 GB; plan for 6 GB** while developing |
| GPU | Intel Iris Xe iGPU only (no NVIDIA) | No CUDA. iGPU via Vulkan may help prefill — test `[V]` |
| Disk | 323 GB free NVMe | Models (~10–12 GB) fine |
| OS/tools | Ubuntu (Linux 7.0), Python 3.14.4, Node 24, ffmpeg 8, Docker 29; **Ollama & uv not installed** | Pin Python 3.12 via `uv` (see §8) |

## 2. Component decisions

### 2.1 LLM (via Ollama) — roles: converse, classify/explain, write review, generate exercises
| Candidate | Size on disk / RAM | Speed on CPU `[S]` (4 cores, different CPU) | Notes |
|---|---|---|---|
| `qwen3:4b` (use *non-thinking*) | 2.5 GB / ~3.3 GB | ~13 tok/s | Best default balance `[S]`; Apache-2.0 `[V]` |
| `gemma3:4b` | 3.3 GB / ~3.9 GB | ~13 tok/s | Similar speed; licence terms `[V]` |
| `qwen3:1.7b` | 1.4 GB / ~2.3 GB | ~27 tok/s | Latency fallback; weaker coaching quality |
| `phi4-mini` (3.8B) | 2.5 GB | ~7 tok/s (older i5) | Strong reasoning, slow; MIT `[V]` |
| `llama3.2:3b` | 2.0 GB | not tested `[S]` | Fast chat option; Llama licence |
| `qwen3:8b` | 5.2 GB | 8–15 tok/s est. `[S]`; OOM-killed in 6 GB VM `[S]` | Only for **offline post-session analysis**, loaded alone |
| Newer: `qwen3.5:4b`, `gemma4:e2b` | 3.3 / 4.6 GB | slower on CPU `[S]` | Evaluate in P0 |

**Decision (P0):** **analysis / grammar = `qwen3:4b-instruct`** `[M]` (S3 conditional pass). **Conversation model TBD** — owner blind-rates S4 among {qwen3:4b-instruct, gemma3:4b, qwen3:1.7b}. `qwen3:1.7b` is a latency fallback for live turns only, not analysis. Always: `think:false`, JSON-schema `format`, `num_ctx` ≤ 4096, `keep_alive` managed by app. Ollama caches stable prompt prefix `[S]` (ADR-013).

**CPU prefill is the hidden cost:** reading a long prompt can be tens of tokens/s `[E]`. Therefore: keep the **Coach Brief ≤ ~500 tokens**, keep system prefix byte-stable so the KV cache is reused, and **pre-warm** the prompt while the coach greets.

### 2.2 Speech recognition (ASR)
| Candidate | CPU speed `[S]` (i5-1035G1 unless noted) | Error-preservation | Notes |
|---|---|---|---|
| faster-whisper `base.en` int8 | RTF ≈ 0.26 (base int8 benchmark) | Low (Whisper smooths) | Mature, MIT; word timestamps |
| faster-whisper `small.en` int8 | ≈7.6× real time on i7-12700K/8T `[S]`; whisper.cpp small RTF **1.93** on i5-1035G1 (too slow) | Low | Better WER, slower |
| **Moonshine base / tiny** (sherpa-onnx) | RTF 0.040–0.049 | Unknown `[V]` | Very fast; English MIT `[V]` |
| **Parakeet TDT 0.6B v2** (sherpa-onnx) | RTF 0.113, punctuated | Unknown, transducer ≠ Whisper decoder `[V]` | CC-BY-4.0 `[V]`; ~660 MB |
| **wav2vec2-large-960h (CTC)** | ~real-time-ish `[E]` | **High** (character CTC, no LM) | Verbatim second opinion; no punctuation |

**Decision (P0): dual-pass ASR (ADR-003).** Pass A **leading: Parakeet** (S2 owner filtered surfacing 0.906; false-candidate rate still high — P1 gating). Pass B **wav2vec2-base-960h** CTC after the turn. Filtered A/B divergence candidates (doc 08 §3) feed grammar detection with A-text. S2 owner **conditional pass** (see spike report).

### 2.3 Voice activity detection / turn-taking
Silero VAD (MIT `[V]`, ONNX, CPU-trivial) with a single 2000 ms `[E]` end-of-speech hangover in `VadSegmentTracker` (sherpa `min_silence_duration` is only a short flag, not a second timer). The previous ~700 ms setting—and passing hangover through sherpa as well—effectively doubled the wait and ended turns during thinking pauses. Push-to-talk fallback. **Headphones required in MVP** (avoids echo self-interruption; barge-in deferred — open-source projects show naive barge-in cuts itself off `[S]`).

### 2.4 Text-to-speech (coach voice)
| Candidate | Speed (CPU, `[S]`) | Quality | Licence |
|---|---|---|---|
| **Kokoro-82M** (ONNX) | RTF 0.2–0.65 depending on CPU | Most natural of small models | Apache-2.0 `[S]` |
| Piper | RTF 0.03–0.1 | Clear, "announcer" tone | Engine GPL-3.0; voices vary `[S]` |
| KittenTTS, Supertonic, Pocket TTS | 0.06–0.7 | Varied | Apache/OpenRAIL/CC-BY-4.0 `[S]` |

**Decision:** Kokoro-82M default (US + UK voices), Piper as low-latency fallback. Sentence-level streaming synthesis. On the reference CPU, expect RTF ≈ 0.3–0.6 `[E]` → first audio 0.4–1.0 s after first sentence.

### 2.5 Grammar error detection *(supersedes GECToR-first plan)*
**Adopted (S3 `[M]`, ADR-004):** LLM **corrector rewrite** → **code diff** into minimal edits → **code-derived op** (M/R/U) + **LLM-chosen type** from taxonomy — **no LLM veto**, `confirmed` only with **≥2/3** corrector samples + tiny dialect allow-list. On agent-reviewed gold v0.1, qwen3:4b-instruct confirmed edit precision **0.871** / recall **0.747** (provisional until owner spot-check). ~8.3 s/sentence with 3 samples on CPU.
GECToR ONNX (`kotoshu/grammar-en` etc.) remains a **fallback research option** if the LLM path regresses in P1; not on the critical path. LanguageTool optional for extra rules only.

### 2.6 Pronunciation assessment
`facebook/wav2vec2-lv-60-espeak-cv-ft` (phoneme recogniser, ~1.2 GB fp32 `[V]`) + espeak-ng/CMUdict expected phones + CTC alignment/GOP. Reference implementations: **OpenPronounce** (CPU, IPA-level diffs) and a GOP-SF coach (phone-level r = 0.75 vs experts on speechocean762, ~6× real time on CPU, ~30% false alarms at default, trained on Mandarin-L1 mostly children) `[S]`.
**Limits:** accent/L1 bias, read speech assumed, hard phones (V, L, TH, DH), prosody not covered. **S5 owner `[M]` 2026-11-11:** precision 0.49, false alarm 0.63 ⇒ **phoneme flags deferred** from MVP; fluency/duration heuristics still planned. Run phone model **sequentially** if revisited in P3+.

### 2.7 Fluency & lexical metrics (deterministic, no ML risk)
From word timestamps: speech rate, articulation rate, mean length of run, pause count/duration (clause-internal vs boundary), fillers, repetitions/self-repairs; lexical diversity (MTLD), word frequency profile (e.g. `wordfreq`/open lists — licence `[V]`), syntactic length measures. Most trustworthy part of the analysis.

### 2.8 Storage & search
SQLite (WAL) + FTS5; audio as files (Opus/FLAC) outside the repo. Vector DB **not** needed in MVP — structured memory dominates; `sqlite-vec` optional later.

### 2.9 Scheduling & learner modelling
FSRS (py-fsrs, MIT `[V]`) for vocabulary/phrase items; Beta-Bernoulli with time decay + explicit rules for concept mastery (doc 05). BKT/Elo deferred.

## 3. Memory budget (reference machine) `[E]`
| Phase of use | Resident models | Approx RAM |
|---|---|---|
| **Live conversation** | ASR-A (0.7–1.5 GB) + LLM 4B (3.3 GB incl. KV@4k) + Kokoro (0.6–1.6 GB) + VAD | **≈5–6.5 GB** |
| **Post-session analysis** (sequential) | unload TTS/ASR-A → CTC ASR-B (~1.3 GB) → GEC (0.3 GB) → LLM 4B → phoneme model (1.3 GB, only when needed) | ≤ 5 GB at any moment |
| **Practice (speak items)** | ASR-A + GEC + LLM + Kokoro | ≈ 5–6 GB |
`ModelManager` enforces a budget, lazy-loads, and unloads LRU. Close browser tabs/IDE heavy extensions during voice sessions if swap thrashes.

## 4. Latency budget — one conversation turn `[E]` (to be measured)
| Stage | Target | Notes |
|---|---|---|
| End-of-speech detection | ~2.0 s `[E]` | VAD hangover (one timer; thinking pauses stay in-turn) |
| ASR-A final (≈8 s utterance) | 0.5–1.5 s | Moonshine/Parakeet/base; `small.en` 3–5 s ✗ |
| LLM prefill (new tokens only) | 1–3 s | cache reuse; first-turn pre-warmed |
| LLM first sentence (≈20 tok @ 8–12 tok/s) | 2–3 s | non-thinking, short replies |
| TTS first chunk | 0.3–0.8 s | streamed |
| **Total to first audio** | **≈5–8 s** (p50 target ≤6 s, p95 ≤9 s) | Stretch 4 s with 1.7B model |
Mitigations: stream sentence-by-sentence; ≤2–3 sentence replies; optional pre-recorded natural acknowledgements ("Mm, I see.") at ~1 s; visible "thinking" state; allow user "think-time is practice" framing; P0 tests iGPU/Vulkan prefill and 1.7B-vs-4B quality. **If p50 > 8 s, fall back to turn-based UX and revisit model choice or hardware.** Architecture keeps LLM/ASR/TTS behind interfaces so a faster machine/GPU (owner-owned, LAN) can be swapped in later — still free and local.

## 5. Voice cloning (investigated)
| Option | Verdict |
|---|---|
| **Pocket TTS** (Kyutai; MIT code, CC-BY-4.0 weights; 100M; ~5 s reference; CPU, ~6× RT on M4 `[S]`, RTF 0.71 on another CPU `[S]`) | **Feasible locally, the only clearly CPU-viable cloner** |
| Chatterbox (MIT; watermark forced; project retired Aug 2026; CPU RTF ≈1.9 slower than real time `[S]`) | Not recommended |
| XTTS-v2 (CPML non-commercial), F5-TTS (CC-BY-NC weights) | GPU-class; licence-restricted; skip |
| OpenVoice (MIT) | Batch-only, cumbersome |

**Assessment `[A]`:** a clone reproduces *your accent and cadence* (that is what cloning does), so "hear the correction in your voice" gives a self-model **with your accent**, not a target accent; evidence for learning benefit is thin. Real value is modest (motivation; replay of corrected sentences). **Decision:** postpone to Phase 5, optional, own-voice only (consent), generated locally, sample never leaves device. Coach's teaching voice stays Kokoro.

## 6. Licensing summary (personal use is low-risk; track in case of redistribution)
Permissive: Kokoro (Apache-2.0), Pocket TTS code (MIT), Chatterbox (MIT), Ollama (MIT) `[V]`, faster-whisper (MIT) `[V]`, FSRS (MIT) `[V]`.
Restricted/attribution: Parakeet (CC-BY-4.0 `[V]`), Pocket TTS weights (CC-BY-4.0), Piper engine (GPL-3.0; run as separate process), espeak-ng (GPL-3.0; separate process), XTTS (non-commercial), F5 weights (CC-BY-NC), Gemma/Llama (custom terms `[V]`). Every model asset is recorded in a `model_asset` registry with licence + checksum (doc 09).

## 7. Phase-0 spikes (decide with data, not opinion)
| Spike | Question | Pass criterion |
|---|---|---|
| S1 Latency | Per-stage timing on reference HW for {ASR-A × LLM × TTS} combos; iGPU/Vulkan prefill help? | p50 turn ≤ 6 s with some combo |
| S2 ASR fidelity | Owner reads 40 sentences with planted errors; which ASR (and dual-pass divergence) preserves them? | ≥70% planted errors surfaced as candidates; WER acceptable |
| S3 GEC+LLM | Gold set (≈150 learner sentences incl. owner's): detector precision/recall; LLM taxonomy accuracy | Precision ≥85% on "confirmed" tier |
| S4 Conversation quality | 3 LLMs × 10 scripted dialogues: naturalness, follow-ups, brevity, level control (owner blind-rates) | One model clearly acceptable |
| S5 Pronunciation | wav2vec2 phone recogniser on owner reading 30 minimal-pair/phrase items; false-alarm rate vs owner judgement | ≥70% of flags judged real *or* downgrade P3 scope |
| S6 TTS | Kokoro vs Piper RTF + owner preference; UK/US voices | RTF ≤0.6; voice acceptable |
| S7 Memory | Run live-conversation stack for 30 min; peak RSS; swap | Peak ≤ 6.5 GB, no swap thrash |

## 8. Environment decisions
- **Python 3.12 via `uv`** (not system 3.14): PyTorch ≥2.9, CTranslate2 ≥4.7.1, onnxruntime ≥1.24.4 now ship 3.14 wheels `[S]`, but niche deps (g2p, phonemizers, GEC runtimes) lag; pinning 3.12 removes a whole class of failures.
- Ollama native install (systemd service) rather than Docker for simplicity and iGPU access; Docker only for optional offline test harness.
- Offline guarantee: after `scripts/bootstrap` downloads models (pinned + checksummed), runtime makes **no outbound requests**; verified by a network-namespace test (doc 12).

## 9. Sources
fluvia.chat; learnenglish.life; faster-whisper README (SYSTRAN) & whisper.cpp issue #1127; VoicePing offline STT benchmark; cpu-asr-benchmark repo; OrcaBot open-weight TTS benchmark; Piper-vs-Kokoro benchmarks; Kyutai Pocket TTS blog/repo; socialvik Chatterbox CPU test; micdrop voice-cloning licensing; OpenPronounce; CTC-based-GOP (Cao et al.) & arXiv 2507.16838; Victus0904 pronunciation coach; HomelabProof & PromptQuorum & itsfoss CPU LLM tests; Ollama docs (structured outputs, keep_alive); J-STAGE L2 ASR study; arXiv 2406.03235; kotoshu/grammar-en; BEA 2024 GEC survey; Cambridge/SSLA & SAGE CF meta-analyses; Kim 2022 spaced practice; Cursor docs (see doc 13).
