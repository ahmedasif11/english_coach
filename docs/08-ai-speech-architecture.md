# 08 — AI & Speech-Processing Architecture

> **Status:** Draft v0.1 — thresholds and model picks to be fixed by Phase 0 spikes (doc 03 §7).
> **Summary:** Live path is minimal (VAD → ASR-A → LLM → TTS). All judgement happens **after** the turn/session in a staged, idempotent pipeline that converts audio into *observations*. The LLM is used only for conversation, constrained classification/explanation, and prose — every output is schema-validated and cross-checked by deterministic code.

## 1. Guardrail principles
1. **LLM proposes, code disposes**: LLM outputs JSON-schema constrained; deterministic validators check IDs, spans, enums; invalid → retry once → drop.
2. **Facts in, prose out**: Review/feedback prose may only reference facts supplied in the prompt (observation IDs, quoted spans, counts). A post-check verifies quoted spans exist in the transcript.
3. **Detector agreement before truth**: single-detector findings are `suspected`; truth needs agreement or recurrence (doc 05 §3.1).
4. **Teaching content is curated**: the LLM never invents grammar rules; it personalises examples and paraphrases card facts.
5. **No LLM writes learner state**; only the Learner Model does, from validated observations.

## 2. Live voice loop
```mermaid
sequenceDiagram
  participant B as Browser
  participant V as VoiceLoop
  participant A as ASR-A
  participant C as ConvEngine
  participant L as LLM
  participant T as TTS
  B->>V: PCM16 16k frames (WS)
  V->>V: Silero VAD (hangover ~700ms) / PTT
  V->>A: utterance audio
  A-->>V: text + word times + conf
  V->>B: asr.final (caption)
  V->>C: turn(text)
  C->>L: Brief(≤500 tok, stable prefix) + history + turn
  L-->>C: token stream
  C->>T: sentence chunks
  T-->>B: audio chunks (WS) + captions
```
- **Turn policy:** hands-free (VAD) or push-to-talk; ignore segments <0.4 s; headphones assumed (no AEC reliance); barge-in off (P5).
- **First-turn pre-warm:** at session start send the system prefix + Brief to Ollama (`num_predict:1`) while the coach greeting is synthesised, so KV cache is hot.
- **History control:** keep last ~6 turns verbatim + rolling 100-token summary; never truncate the stable prefix (cache invalidation).
- **Persistence:** each turn row + audio file written before LLM call (crash-safe).
- **Latency telemetry:** timestamps at each boundary → `metrics.latency` event (shown in debug panel).

### 2.1 Coach Brief (≈300–500 tokens, built by code, not by LLM)
```
ROLE: friendly, curious English speaking partner. Reply in ≤3 sentences, end with one open question. Never teach or correct unless asked.
LEVEL: B1+ (vocab: everyday + some topic words); keep sentences simple.
LEARNER: Ahmed, software engineer; interests: cricket, startups, travel; job interview next Friday.
LAST TIME: talked about his weekend trip; he wanted to improve storytelling.
PLAN (hidden): elicit past events (probe: past simple); invite opinion (stretch: "I would say that…").
STYLE: warm, natural contractions, no lists, no emojis.
```
Probe/stretch targets come from the Learner Model; the LLM is told only *topics to steer toward*, not grammar terms.

## 3. Dual-pass ASR and verbatim fidelity (FR-012)
**Problem:** Whisper-class decoders contain a language model that "repairs" learner grammar (86–99% of erroneous verb/noun forms modified in a published L2 study). Errors vanish before analysis.
**Design:**
1. **ASR-A (display/live):** fast model (Moonshine/Parakeet/Whisper-base; P0 decides). Gives readable text, punctuation, word timestamps.
2. **ASR-B (verbatim, post-turn):** CTC character/word model (e.g. wav2vec2-large-960h family) — no external LM → closer to what was *said*.
3. **Divergence alignment:** align A and B word sequences (edit distance on normalised tokens). Where B shows a *different inflection/function word* than A at the same time span (e.g. A "I went", B "I go"), emit a **normalisation candidate** with span + audio time.
4. Candidates and A-text both go to GEC; a candidate whose B-form is ungrammatical in context raises error confidence (+detector agreement).
5. **Confidence gates:** if B and A both low-confidence at span → drop (likely ASR noise, not learner error). Owner dispute "ASR wrong" feeds a per-word calibration table.
**Fallbacks:** if ASR-B too slow/unavailable → analysis runs on A-text with reduced confidence (all findings `suspected` unless GEC+LLM agree *and* acoustic confidence high) and a banner explains reduced precision.
**P0/S2 acceptance:** planted-error surfacing ≥70% with false candidate rate ≤15%.

## 4. Analysis pipeline (post-session job; each stage idempotent, resumable)
| # | Stage | Input → Output | Tech | Notes |
|---|---|---|---|---|
| 1 | Segment & normalise | turns → clean learner sentences (A-text, B-text, times) | rules | strip fillers into separate feature |
| 2 | ASR-B pass | audio → verbatim words | CTC model | skipped if disabled |
| 3 | Divergence | A vs B → candidates | edit-distance align | §3 |
| 4 | GEC detect | sentence → edit list (span, type, replacement) | GECToR-class ONNX | thresholds precision-first |
| 5 | Classify/explain | (sentence, edits, candidates) → `{category_id, confidence, minimal_fix, why_short}` | LLM, JSON schema, `think:false` | categories restricted to taxonomy enum; validator checks spans |
| 6 | Confirm | apply doc 05 §3.1 rules → status confirmed/suspected | code | recurrence lookup in DB |
| 7 | Fluency metrics | word times → metrics JSON | code (numpy) | deterministic |
| 8 | Vocabulary capture | transcript + word-freq lists + gap phrases ("how do you say", L1 insertions) → lexicon candidates | code + small LLM check | P1 basic, P4 full |
| 9 | Pronunciation (P3) | audio + expected/aligned text → phone-level flags | wav2vec2 phone recogniser + GOP | only when enabled; consistent-token rule |
| 10 | Persist observations | validated findings → Learner Model API | code | sole write path |
| 11 | Review build | observations (+ metrics + positives) → Review JSON | code select + LLM prose | prioritisation score doc 05 §4; fact-checked |
**Runtime:** ordered stages with checkpoints in `job.payload`; sequential model loading via ModelManager (§7). Target ≤10 min for 10-min session (NFR-006).

### 4.1 Classification prompt contract (sketch)
Input: `sentence`, `edits[]`, `context` (prev sentence), allowed `categories[]` (enum from taxonomy), `max_words:25`.
Output schema: `{"findings":[{"edit_id":int,"category":enum,"confidence":0-1,"fix":str,"why":str}],"no_error_edits":[int]}`.
Rules: do not add new edits; may mark an edit as `no_error` (style/dialect/ASR artefact); `why` ≤ 20 words and grammar-term-free unless card id given.

## 5. Evaluation of open production in Practice (speak items)
Order: (1) deterministic checks (target structure present via detector/regex-on-POS; GEC edits restricted to target category), (2) GEC result for correctness, (3) LLM rubric (structured: `target_attempted`, `target_correct`, `other_issues[]`) only for freer prompts; if (1) and (3) disagree → treat as `suspected` and prefer asking the learner to retry.

## 6. Pronunciation architecture (P3, gated by spike S5)
```
audio ──► VAD trim ──► wav2vec2 phone recogniser (espeak labels) ──► heard phones (+posteriors)
text/target ──► g2p (CMUdict/espeak-ng) ──► expected phones
                      └──► alignment (edit distance + CTC forced alignment) ──► per-phone: expected, heard, confidence
                                   └──► GOP-SF features (optional) ──► calibrated score per phone
per-phone results ──► aggregate across tokens/sessions ──► pronunciation observations (concept ids pron.*)
```
- Hand-written tips table keyed by (expected→heard) and by L1; LLM only rephrases tips, never invents articulation advice.
- Output wording uses confidence ("I think I heard…"); UI plays learner vs model (Kokoro) audio.
- Prosody: pitch (pYIN/CREPE-tiny `[V]`), energy, duration vs CMUdict stress → word-stress flag (experimental, low trust).

## 7. ModelManager
Registry (`model_asset`): name, role, path, sha256, licence, est_RSS, load_time. API: `acquire(role) → handle` (loads if needed, evicts LRU respecting `budget_mb`), `release(handle)`, `health()`. Policies: *live profile* keeps ASR-A+LLM+TTS; *analysis profile* unloads TTS/ASR-A; phoneme model loaded alone with LLM unloaded if RSS > budget. Heavy ML runs in subprocess workers (crash-isolated, memory freed on exit). Ollama controlled via `keep_alive` (0 to unload).

## 8. Prompts & versions
Prompts live in `content/prompts/*.md|yaml` with `version`; each observation/review stores `prompt_version` + `model_name`. Changes require re-running the eval gold set (doc 12) before merge.

## 9. Evaluation assets (build in P0/P1)
`evals/gold_gec.jsonl` (≈150 learner sentences: public learner corpora + owner's recordings, hand-labelled by owner/agent-reviewed) · `evals/asr_fidelity/` (owner planted-error read-aloud set) · `evals/conversations/` (scripted dialogues for blind rating) · `evals/pron_minimal_pairs/` · harness `scripts/run_evals` outputs precision/recall/latency tables to `evals/reports/`.
