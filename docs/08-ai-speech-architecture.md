# 08 — AI & Speech-Processing Architecture

> **Status:** Draft v0.2 — P0 measurements in doc 03 §7 / `docs/research/p0-spike-report.md`; grammar path follows S3 (2026-11-09, ADR-004). Stages 1–3 as built in T-023 (2026-11-13). §10 adds provider capabilities and fallbacks for swappable providers (PL, ADR-016). P2 design 2026-12-10: §2.2 live vs verbatim text + reply rules (ADR-025), §4.2 analysis additions, §5 P2 scope. Stage 10b as built in T-073. §10 Gemini is postponed (ADR-023). ADR-024 temp audio is accepted. P4 design 2026-12-11: §2.3 timed talk, §4.3 lexicon and markers (T-085, ADR-026…028). Stage 8 candidates as built in T-090. Scenario catalog as built in T-094. Timed talk as built in T-095. No better-way stage. **§2.4 guided talk (ADR-035).**
> **Summary:** Live path is minimal (VAD → ASR-A → LLM → TTS). Guided talk inserts one temperature-0 corrector + code diff before the coach reply (display only). All mastery judgement happens **after** the session in a staged, idempotent pipeline. The LLM is used only for conversation, constrained classification/explanation, practice-item propose at run create (ADR-034), guided-talk Stage A, and prose — every output is schema-validated and cross-checked by deterministic code.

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
  V->>V: Silero VAD (hangover 2000ms [E], one timer) / PTT
  V->>A: utterance audio
  A-->>V: text + word times + conf
  V->>B: asr.final (caption)
  V->>C: turn(text)
  C->>L: Brief(≤500 tok, stable prefix) + history + turn
  L-->>C: token stream
  C->>T: sentence chunks
  T-->>B: audio chunks (WS) + captions
```
- **Turn policy:** hands-free (VAD) or push-to-talk; ignore segments <0.4 s; headphones assumed (no AEC reliance); barge-in off (P5). **Timed talk (ADR-028, §2.3):** the 2000 ms hangover does not end the turn.
- **First-turn pre-warm:** at session start send the system prefix + Brief to Ollama (`num_predict:1`) while the coach greeting is synthesised, so KV cache is hot.
- **History control:** keep last ~6 turns verbatim + rolling 100-token summary; never truncate the stable prefix (cache invalidation).
- **Persistence:** each turn row + audio file written before LLM call (crash-safe). Under ADR-024 (accepted) that file is temp audio, deleted when the session's analysis job ends (doc 09 §3). The running app still keeps the WAV until that task is built.
- **Latency telemetry:** timestamps at each boundary → `metrics.latency` event (shown in debug panel).
- **As built (T-022, 2026-11-13):** greeting is a template from `content/prompts/coach_conversation.yaml` (`conv.v1`, persona = S4 prompt), no LLM call. Pre-warm uses the turn's `num_ctx`/`keep_alive` (a different `num_ctx` reloads the model). History is verbatim pairs truncated in blocks of 6 over a 900-token budget `[E]`, with a background pre-warm after a truncation; **the rolling summary is not built**. Brief is stored in `session.brief_json` and reused byte-for-byte on reconnect. The chunker merges sentences until ≥6 words `[E]`. Settings: `config/app.yaml` `conversation:`.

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
**P2 change (ADR-025):** probe topics leave the stable `PLAN (hidden)` line, which keeps only the opening steer ("open with …, then follow the learner"). Probe topics arrive as nudges (§2.2), so the model is not reminded of them on every turn.

### 2.2 Live text vs verbatim text, and reply rules (P2, ADR-025)
| Text | Written by | Read by | Never read by |
|---|---|---|---|
| `turn.text_live` | Voice Loop, right after ASR-A (code clean) | conversation history, live `asr` caption | analysis, Review, Learner Model (static test) |
| `turn.text_display` | ASR-A raw | analysis stages 1, 4–8; Review quotes | — |
| `turn.text_verbatim` | ASR-B (stage 2) | divergence, Review support | conversation |
- **Clean rules (deterministic, < 1 ms `[E]`):** (1) drop whole-token fillers (stage-1 list); (2) collapse an immediate repeat of a 1–3-token run, case-insensitive ("I I went" → "I went"; "to the to the" → "to the"); (3) drop a token ending in `-`, or a 1–3-letter token that is a strict prefix of the next token and not in a short real-word list (`a I an in on at to so no go he we me my be do is it us or as of up by if am`) `[E]`. Never substitute, reorder, or touch inflections. Empty → raw text. Typed turns: `text_live` = typed text.
- **Prompt `conv.v2`:** adds the doc 05 §10 reply rules to `role` (stable prefix, so the per-session KV cache still hits). The greeting template is unchanged.
- **Repeat filter (between chunker and TTS, < 1 ms `[E]`):** split each chunk into sentences; normalise (lowercase, strip punctuation, drop a fixed stop-word list); drop a `?` sentence whose Jaccard with any earlier coach question in this session (greeting included) is ≥ 0.6 `[E]`; drop any sentence of ≥ 4 words with Jaccard ≥ 0.8 `[E]` against any earlier coach sentence; if every sentence would go, keep the reply unchanged. Dropped count goes to `latency_json.rep_dropped`. The coach row stores only kept sentences, so history never contains the repeat. `coach` caption deltas are sent per accepted chunk (first audio is unchanged; captions arrive with audio instead of ahead of it).
- **Probe nudge:** ≤ 2 probe targets per session (doc 05 §10), each from the planner (weak or probe-due concept) with a topic-only steer from the card (`probe_topics`, no grammar terms). A nudge is a ≤ 25-token hidden line appended to the learner message: `(Hidden: if it fits, ask about {topic}. If the learner is on another subject, stay with them.)`. Eligible only when learner turn ≥ 3, ≥ 4 learner turns since the last nudge, that target has < 2 nudges, and the learner's turn has ≥ 4 words `[E]`. Stored as `session.plan_json.nudges[] = {concept_id, coach_idx, due}` so the history rebuild sends the same bytes (ADR-013). Cost: ≈ 0.4 s `[E]` extra prefill on a nudge turn only (25 tokens at 50–65 tok/s `[M]` S1); zero on other turns.
- **Topic packs:** ADR-022 unchanged; omitting `topic_id` is still a free conversation.

### 2.3 Timed talk and scenario steer (P4, ADR-028)
- **Scenario session:** `scenario_id` set, `topic_id` empty (both set → 422). Brief line `SCENARIO: {title}. {steer}` after `LEVEL:`, ≤ 40 tokens `[E]`, not dropped by the trim. `TOPIC:` is omitted. The coach stays under §10 / ADR-025 (one question, no live correction). Level is the owner's self-level unless the client sends `level: easier|default|harder`.
- **As built (T-094, 2026-12-12):** five files in `content/scenarios/` (`reviewed_by_owner: false`). `POST /sessions` takes `scenario_id` and `level`. The choice is `plan_json.scenario_level` (`easier|default|harder`; omitted → `default`). The `LEVEL:` line stays the profile level. Unreviewed scenarios still start.
- **Timed talk:** `session.mode = timed_talk`. Voice Loop concatenates PCM until `{type: end_turn}` or the server clock hits `target_s` (60, 90, or 120; default 90 `[E]`). Silence does not end the turn. No coach LLM turn. The close is the template "Thanks. I'll review that talk." Then `analyze_session`. One learner turn holds the whole talk.
- **Retell:** a second session with the same `prompt_id` and `retell_of_session_id`. A different prompt is 422.
- **As built (T-095, 2026-12-12):** three prompts in `content/timed_talk/prompts.yaml` (`reviewed_by_owner: false`). `POST /sessions` takes `prompt_id` and `duration_s` (omitted → 90) and writes the `timed_talk` row at create. One PCM buffer until `{"t":"end_turn"}` or the deadline; 2000 ms of silence does not end it. Close text is exactly "Thanks. I'll review that talk." No `conversation_llm` acquire. A second retell of the same original is 422.

### 2.4 Guided talk (D-26, ADR-035, ADR-036, ADR-037)
- `session.mode = guided_talk`. Same VoiceLoop as `conversation` (reply + greeting). Coach prompt stays `conv.v2`.
- After ASR-A, ConversationEngine **awaits conversation LLM prewarm**, then scans up to **`max_scan_sentences` 3** `[E]` eligible sentences (3–60 words each) in order. For each, one temperature-0 JSON corrector on the **held `conversation_llm`** using `gec.yaml` Stage A + `derive_edits_for_correction`; drop style/dialect. **No** 3-sample vote. Stops at the **first** sentence with remaining non-style edits (at most one correction per turn).
- **`corrector_timeout_s` 8** `[E]` per corrector/classifier call (config `conversation.guided_talk`); timeout/invalid → no `correction` frame, still reply.
- On a correction: optional deterministic **`note`** (diff summary); optional **`explanation`** from one temp-0 type-classifier call on the top edit → curated line in `content/prompts/guided_explanations.yaml` (fail-closed); WS `correction`; lead-in + slow corrected TTS + beat (ADR-036); then the existing coach stream.
- `conversation` mode must not call the corrector. Do not acquire `analysis_llm` while live. Do not write observations. Finish still runs stages 4–6.

## 3. Dual-pass ASR and verbatim fidelity (FR-012)
**Problem:** Whisper-class decoders contain a language model that "repairs" learner grammar (86–99% of erroneous verb/noun forms modified in a published L2 study). Errors vanish before analysis.
**Design:**
1. **ASR-A (display/live):** fast model (Moonshine/Parakeet/Whisper-base; P0 decides). Gives readable text, punctuation, word timestamps.
2. **ASR-B (verbatim, post-turn):** CTC model **wav2vec2-base-960h** (spike default; `config/models.yaml`) — no external LM → closer to what was *said*.
3. **Divergence alignment:** token-sequence alignment (see `spikes/s2_metrics.divergence_candidates`) on normalised ASR-A vs ASR-B words. Each mismatched span becomes a **divergence candidate** `(a_words, b_words)` with audio time when available.
4. **Divergence filter (spelling-split / inflection-first, deterministic):** before surfacing a candidate, classify it in code (`classify_divergence_candidate`):
   - **Keep** if the diff is function-word insert/delete/substitute/reorder, **inflection** (shared stem + productive suffix or small irregular group), or a **mixed function/inflection** token swap in a multi-word span.
   - **Drop** if the diff is only **compound/spacing** (space-joined forms equal, e.g. A "TO DAY" vs B "TODAY") or **near-spelling** at char distance ≤1 on the space-joined form (ASR-B artefact).
   - **Drop** if B tokens fail a plausible-vocab check (non-words).
   - Otherwise **drop** as `not_function_or_inflection` (content-word ASR noise).
5. Surviving candidates and A-text go to grammar detection; a candidate whose B-form is ungrammatical in context can raise error confidence (+detector agreement).
6. **ASR confidence gates:** if A and B both low-confidence at span → drop (likely ASR noise, not learner error). **As built (T-023):** drop a filter-kept candidate only when both span means exist and both are < `asr_conf_floor` **0.40 `[E]`** (`config/app.yaml`). Missing/NaN or an empty side does not drop. Owner-set false-candidate rate is **not** remeasured (T-033). Owner dispute "ASR wrong" still feeds a per-word calibration table (not built).
**Fallbacks:** if ASR-B too slow/unavailable → analysis runs on A-text with reduced confidence (all findings `suspected` unless GEC+LLM agree *and* acoustic confidence high) and a banner explains reduced precision.
**P0/S2 acceptance:** planted-error surfacing ≥70% with false candidate rate ≤15%. Owner 2026-11-11: surfacing **0.875–0.906** ✓; false-candidate rate **0.54–0.67** ✗ — ship dual-pass with **extra gating** in P1.

## 4. Analysis pipeline (post-session job; each stage idempotent, resumable)
| # | Stage | Input → Output | Tech | Notes |
|---|---|---|---|---|
| 1 | Segment & normalise | turns → clean learner sentences (A-text, B-text, times) | rules | strip fillers into separate feature |
| 2 | ASR-B pass | audio → verbatim words | CTC model | skipped if disabled |
| 3 | Divergence | A vs B → candidates | edit-distance align | §3 |
| 4 | Grammar detect | sentence → minimal edits (span, op, replacement) | **LLM corrector** (rewrite) + **code diff** (`gec_diff`) | 3 samples temp 0 / 0.5; minimal-change rules preserve dialect/informal; **replaces planned GECToR ONNX path** (S3 validated LLM-only) |
| 5 | Grammar classify | per edit → `{category_id}` (ERRANT op×type) | **Code** derives op (M/R/U) from diff; **LLM** picks type only from short enum, JSON schema, `think:false` | **No LLM veto** / no `no_error`; dialect/style via tiny deterministic allow-list only (ADR-004) |
| 6 | Confirm | `confirmed` if edit in ≥2/3 corrector samples + valid type + passes allow-list; else `suspected` | code | then doc 05 §3.1 recurrence / ASR rules; analysis model = `qwen3:4b-instruct` |
| 7 | Fluency metrics | word times → metrics JSON | code (numpy) | deterministic |
| 8 | Vocabulary capture | transcript + lemma/Zipf/CEFR map + gap phrases → lexicon candidates; timed-talk markers | code (simplemma, wordfreq) | P1 metrics plus lexicon candidates as built in T-090 (ADR-026). Markers are still T-095. No better-way stage (S8 fail, ADR-028) |
| 9 | Pronunciation (P3) | audio + expected/aligned text → phone-level flags | wav2vec2 phone recogniser + GOP | only when enabled; consistent-token rule |
| 10 | Persist observations | validated findings → Learner Model API | code | sole write path |
| 11 | Review build | observations (+ metrics + positives) → Review JSON | code select + LLM prose | prioritisation score doc 05 §4; fact-checked |
**Runtime:** ordered stages with checkpoints in `job.payload`; sequential model loading via ModelManager (§7). Target ≤10 min for 10-min session (NFR-006).

**As built (T-023, 2026-11-13):** stages 1–3 in `backend/analysis/`. Stage 1 keeps learner turns only and strips whole-token fillers `um uh er ah hmm mm mhm`. Stage 2 acquires `asr_b` on the analysis profile, writes `turn.text_verbatim`, and accepts 16 kHz mono WAV or raw `.pcm` only (`.opus` and other codecs are skipped, `reduced_confidence`). If ASR-B cannot be acquired, the job continues with zero candidates. Stage 3 checkpoints `raw_total` / `kept_total`. Stages 4–8 and 10–11 are still empty stubs. Stage 9 is absent (D-13).
**As built (T-024, 2026-11-13):** stages 4–6 in `backend/analysis/grammar.py` (+ ported `gec_diff.py`). Input is `turn.text_display` with filler tokens removed, split into sentences (3–60 words; others skipped and counted). Prompts `content/prompts/gec.yaml` (`gec.v1`) are byte-identical to S3. Calls use the conversation `num_ctx` (4096). US/UK spelling variants are dropped as style. Stage 6 writes no rows: its checkpoint holds findings with tier, `category_id`, `concept_id` (`content/concepts/grammar_map.yaml`), `confirmed_by`/`demoted_by`, `span_conf` (ASR-A mean, floor 0.7 `[E]`), `divergence_support` (recorded only) and char offsets into `text_display`. Ollama unavailable → `gec: skipped`; mid-run failures → `gec: partial`, earlier sentences kept. Not yet run on the real model (T-033).
**As built (T-025, 2026-11-13):** stage 7 `analysis/fluency.py` (`flu.v1`, code only): rates, pauses ≥250 ms `[E]` (long ≥1000 ms), runs (fillers do not break runs), fillers and repetitions per 100 words, MTLD (null under 50 tokens); typed turns are untimed. Stage 8 `analysis/vocab.py` (`voc.v1`, no LLM): new words vs earlier analyzed sessions, overused words, gap phrases ("how do you say"…); no L1-insertion check. Neither writes observations. Stage 10 `analysis/persist.py` sends every stage-6 finding to `LearnerService.insert_gec_findings` (both tiers, detector `gec.corrector_vote`, idempotent) then `promote_or_demote` (DECISIONS 2026-11-13 T-025). Stage 11 `analysis/review.py` builds Review `review.v1`: top-3 categories by doc 05 §4 priority (factors + "why" text from `content/review/categories.yaml`, `stage_fit` 1.0), ≤2 examples each with own audio, positives, fluency vs median of ≤5 earlier sessions, vocab, notices; one LLM call writes only the summary (numbers checked against facts, template fallback). It upserts the `review` row, writes `session.metrics_json` and sets the session `analyzed`. Not yet run on real models.

### 4.1 Grammar detection contract (S3-adopted)
**Stage A — corrector (LLM):** input `sentence`; output `{"corrected":"<sentence>"}` only. Rules: minimal edits; keep British/American/informal contractions; do not rephrase for style; unchanged if acceptable.
**Stage B — diff (code):** `gec_diff` token alignment → edits with char spans and op `M|R|U`.
**Stage C — type (LLM):** input original sentence, corrected sentence, one edit; output `{"type": enum}` where enum is taxonomy **types** without op prefix (code prepends op → full `category_id`). No `no_error` option.
**Confirmed tier:** same `(original, replacement)` edit in ≥2 of 3 corrector samples, classifier type valid, not demoted by dialect allow-list. Invalid JSON → retry once → drop edit.
**Supersedes:** earlier doc drafts that used GECToR ONNX as primary detector and LLM span edits / `no_error` veto (T-007b/c failure modes).

### 4.2 P2 additions to the analysis job (design 2026-12-10)
- **Concept refinement (stage 6, code):** each card declares `refine` rules over the stored edit (`category_id`, `original`, `replacement` tokens), e.g. `R:VERB:TENSE` with `have/has + participle` in the replacement → `gram.verb.present_perfect`; `be + V-ing` in the original with a stative lemma from the card list → `gram.verb.progressive`; past-time marker in the sentence → `gram.verb.past_simple`; `R:PREP` with the head word in the card's dependent-preposition list → `gram.prep.dependent`; `R:WO` in a clause after `know/wonder/tell me` + wh-word → `gram.order.questions`. No match → the P1 catch-all (DECISIONS 2026-11-13). Map version `gmap.v2`; `detail_json.category_id` is kept, so P1 observations stay on catch-alls and are not rewritten.
- **Detector `correct_use` (stage 10):** each card's `detector.opportunity` is a deterministic token rule (no POS tagger, no new dependency). An opportunity becomes a `confirmed` `correct_use` only when (a) all 3 corrector samples left the span unchanged, (b) ASR-A raw and ASR-B agree on the span tokens, and (c) no confirmed or suspected edit for that concept touches the sentence. Otherwise it is `suspected` (does not count). Rate-only concepts (no detector) never get `correct_use` (doc 05 §3).
- **Scaffold from nudges:** stage 10 reads `plan_json.nudges`; the learner turn after a nudge coach turn gets S1 or S0 `delayed_probe` for that concept (doc 05 §3 clarification). All other conversation evidence is S0.
- **Practice guard for personal items (stage 10b):** for the ≤ 3 Review focus observations, one corrector call at temperature 0 on `corrected_text`; zero edits → the observation can seed a personal error-spot item; else it cannot. ≤ 3 calls ≈ +25 s `[E]` on a job measured at 579 s `[M]` (NFR-006 limit 600 s; if the job is already past 540 s, skip 10b and those focus points open Practice with curated items only).
- **As built (T-073):** stage 10b runs inside stage 11 (`analysis/review.py`). A focus point with a card file gets `practise: {concept_id, observation_id}` (the top example); no card → `practise: null` and no corrector call. One temperature-0 corrector call on `corrected_text`; zero edits → `personal_item: true`, otherwise false (including a skipped call when `job.started_at` is already past 540 s). `also_noticed` is unchanged. Observation rows are not rewritten.
- **Temp audio (ADR-024, T-076):** the job's terminal transition deletes the session's temp audio; stage 2 on missing audio records `no_audio` (existing `skipped` path).

### 4.3 P4 additions (design 2026-12-11, T-085; gate 2 approved 2026-12-11; stage 8 candidates built in T-090)
Stage 8 keeps the P1 metrics (new words, overused words, gap phrases). It then builds lexicon candidates and, when `mode = timed_talk`, structure markers. No LLM in this stage. simplemma loads here and is released before stage 11 (~50 MB `[S]`).
**As built (T-090, 2026-12-11):** checkpoint stays `voc.v1` and adds `candidates` (≤ 8, gaps first) and `resources_missing`. Gap lemmas are the six P1 phrases only. `simplemma` and `wordfreq` are imported only inside `analysis/vocab.py`. Leading and trailing punctuation is stripped before the lemma lookup (`mitigate.` → `mitigate`; Zipf of the unstripped form is 3.54 `[M]`). Stage 10 calls `propose_lexicon`. **35** pytest in the vocab/lemma/persist slice `[M]`.
**As built (T-126, 2026-12-19):** stage 10 persist (first insert and idempotent resume) calls `LearnerService.recompute` for distinct `concept_id` on the session when `user_id` is set; checkpoint adds `mastery_changes`. The analyze handler calls `PlannerService.mark_stale(user_id)` after stage 10 when a planner is injected. Stage 8 compares bands to `learner_level_for_user` (`self_level` or `level_estimate`); when both are null, selection uses **B1** only (profile not written). Flutter You tab reloads Progress; Words/Review Keep/Skip on proposed lexicon. **37** pytest in persist/vocab/correct_use slice `[M]`; Flutter **10** widget tests `[M]`; frontend Review **12** Vitest `[M]`.
**Candidates (doc 05 §9.1).** At most 8 per session `[E]`. A gap cue on `text_display` ("how do you say", an L1 insertion, or a circumlocution cue) is `source: gap` and does not need ASR-B. An above-level candidate needs the same lemma in both ASR passes, a content word (not in `content/lexicon/function_words.txt`, not a name under the ADR-026 capitalisation rule), not inside a confirmed grammar-error span, and not in the previous coach turn. Band comes from `resources/cefrj/lemma_band.tsv`. The band must be strictly above the learner level used for selection (`self_level` or `level_estimate`; if both unset, B1 for selection only — T-126). No row in the map → Zipf under 4.0 `[E]` via `wordfreq`. Missing map → `resources_missing` and no above-level candidates. Stage 8 only returns candidates. Stage 10 calls `LearnerService.propose_lexicon` and `recompute` (T-126).
**Qualifying use (stage 10, kept items only).** Lemma match, both ASR passes, conversation scaffold S0, previous coach turn did not nudge the lemma, token outside a confirmed grammar span. The Learner Model appends `lexicon_event` and moves Learning → Used unprompted → Established (doc 05 §9.1). FSRS reviews, practice items, and the nudged turn never count.
**Markers.** Cue match only, from `content/timed_talk/markers.yaml`. Point cues count only when the cue itself sits inside the first 40 words `[E]`. The quote is that sentence. A marker is not an observation. Precision is gated in T-095 on a gold set (≥ 85% `[E]`, ROADMAP). A miss does not add an LLM call.
**As built (T-095, 2026-12-12):** `analysis/markers.py` matches the cue lists on learner `text_display`. The point window is the word index of that cue match. A digits-only token counts as example; a capitalised name does not. Stage 8 adds `markers` only for `timed_talk`. Stage 10 upserts `word_count`, `fillers_per_100`, and `markers_json`. A retell review adds `retell_delta` as this row minus the original (no prose). Gold file `content/timed_talk/markers_gold.jsonl`. **69** pytest in the timed-talk slice `[M]`.
**Scenario goals.** Not in stage 8. Stage 11 upserts Review first. If `scenario_id` is set and elapsed is under 570 s `[E]`, one temperature-0 call (20 s timeout `[E]`) may mark a goal met when `quote` is a substring of a learner turn of ≥ 4 words `[E]`. Otherwise every goal stays "not seen". Session 18 at 579 s `[M]` would skip the call. No rewrite call (ADR-028).
**As built (T-094, 2026-12-12):** the call is skipped when `started_at` is missing or elapsed ≥ 570 s. A later stage-11 run copies stored `scenario_result` rows and does not call again. The quote check is a case-sensitive substring of `text_display` on a learner turn of ≥ 4 words. **29** pytest passed in the scenario, brief, OpenAPI, review, text-live, and single-writer slice `[M]`.
**Time.** No new per-sentence LLM work on this job. Headroom against NFR-006 remains the gap from 579 s `[M]` to 600 s. The scenario call is skipped rather than allowed to close that gap.

## 5. Evaluation of open production in Practice (speak items)
Order: (1) deterministic checks (target structure present via detector/regex-on-POS; GEC edits restricted to target category), (2) GEC result for correctness, (3) LLM rubric (structured: `target_attempted`, `target_correct`, `other_issues[]`) only for freer prompts; if (1) and (3) disagree → treat as `suspected` and prefer asking the learner to retry.
**P2 scope (design 2026-12-10):** only step (1) runs, inside the attempt request; (2) and (3) are later (they need the analysis LLM resident beside ASR-B: 3860 + 1300 + 1240 MB `[E]` > 6500). Text source: ASR-B verbatim (error-preserving) for the check, ASR-A raw for the "you said" display. Result per spoken item: `correct` when the card detector fires on the verbatim text and the target form passes the card's form rule; `incorrect` when it fires and fails; `not_attempted` when it does not fire (→ ladder rung 1 prompt to use the target, no observation yet). Observation status: `confirmed` when ASR-A and ASR-B agree on the target span, else `suspected`. Latency: ASR-A + ASR-B on a ≤ 30 s clip ≈ 1–3 s `[E]`; ASR-B worker is pre-acquired when the run enters `guided`.
**As built (T-077):** `score_spoken_transcripts` in `practice/evaluator.py`; `POST /practice/runs/{id}/attempts` multipart uses the same ingest limits as turn upload; `submit_spoken_attempt` deletes the clip in `finally`. `gram.verb.past_simple` form rule is the content word after a past-time marker vs `correct_sentence`; other cards compare the detector span tokens to that sentence. ASR-B missing → "spoken check unavailable" and a typed answer (`speak_free` / S1 writes no observation). No live-model timing yet.
**D-24:** a non-empty JSON `answer` on `speak_guided` / `speak_free` is scored even when ASR-B is available. Typed guided uses `score_spoken_transcripts` on that string (display = check text; confirmed when the detector fires). Typed free stays not_attempted / no observation. 409 only if both audio and text are missing.
**ADR-034 propose:** one structured `analysis_llm` call at `create_run` (doc 10 §11.2). Not on GET next or submit. Caps: 8 s wall `[E]`, ≤2 live G2 corrector calls `[E]`. Fail closed to seeds.

## 6. Pronunciation architecture (P3, gated by spike S5 — **deferred** after owner FAIL 2026-11-11)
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
**P1 worker scope (owner 2026-11-11):** live roles (ASR-A, TTS, VAD) run **in-process** — P0 latency/RSS were measured that way `[M]`; only the analysis-only torch model (ASR-B wav2vec2) runs in a subprocess worker (T-016b). Both LLM roles resolve to one Ollama model and share one loaded entry. RAM accounting uses per-role `est_rss_mb` in `config/models.yaml`.
**As built (T-043, 2026-12-07):** no process-wide `use_profile`. One local ceiling (`live_stack_target`, 6500); idle entries are LRU-evicted, in-use entries are not. A role with a non-loopback endpoint is a remote client (concurrency, one retry, breaker) and is not charged against that ceiling. `health()["profile"]` is the constant `unscoped`. Each `acquire("vad")` is its own instance.

## 8. Prompts & versions
Prompts live in `content/prompts/*.md|yaml` with `version`; each observation/review stores `prompt_version` + `model_name`. Changes require re-running the eval gold set (doc 12) before merge.

## 9. Evaluation assets (build in P0/P1)
`evals/gold_gec.jsonl` (≈150 learner sentences: public learner corpora + owner's recordings, hand-labelled by owner/agent-reviewed) · `evals/asr_fidelity/` (owner planted-error read-aloud set) · `evals/conversations/` (scripted dialogues for blind rating) · `evals/pron_minimal_pairs/` · harness `scripts/run_evals` outputs precision/recall/latency tables to `evals/reports/`.

## 10. Swappable providers (PL, ADR-016)
- **Role × provider:** LLM roles → Ollama or a chat API (Gemini, Claude, …). ASR-A/ASR-B → local engine or a speech API that returns word timings. TTS → Kokoro or a TTS API. VAD → server-local Silero or on-device in the client only (per-frame, stateful; a remote VAD is rejected at startup). Which vendor offers which role must be checked per vendor `[V]`.
- **Capabilities drive behaviour, not provider names:**

| Capability missing | Effect | Fallback (recorded in the job checkpoint) |
|---|---|---|
| `seed` (LLM) | grammar votes (§4.1) not reproducible | keep 3 samples at the configured temperatures; mark `seedless` on findings |
| `structured_output` | JSON schema not enforced by vendor | prompt + strict Pydantic parse; invalid → retry once → stage `partial` |
| `prewarm` | ADR-013 prefix pre-warm impossible | skip; use vendor prompt caching if declared |
| `word_confidence` (ASR) | confidence gate (stage 3, grammar span check) blind | findings capped at `suspected` |
| `verbatim` (ASR-B) | dual-pass divergence (§3, ADR-003) unavailable | stage 2 `skipped`; ASR-A text only, findings capped at `suspected` |

**As built (T-045, 2026-12-07):** `scripts/run_evals --role --provider` replays a locked gate only for `analysis_llm`+`ollama` and `asr_a`+`parakeet`. Any other pair exits 1 with `no locked eval` and does not call a model. The default command is still both locked gates. A missing ASR-B `verbatim` skips stage 2 (`no_verbatim`, no acquire). A missing `word_confidence` still transcribes and stage 6 marks findings `suspected`. Shipped wav2vec2 declares both, so that list is empty.

- **Evidence quality:** cloud ASR is likely to repair learner errors like Whisper does (ADR-003) `[E]`. A provider may serve `analysis_llm`/`asr_b` only after `scripts/run_evals` passes the locked gates on it (NFR-007).
- **Audio formats:** TTS providers declare sample rate and codec; the WS `hello` frame (doc 10 §10) negotiates what the client receives.
- **Provenance:** `session.model_info_json`, `observation.model_name` and `review.model_name` store `provider:model` so evidence stays auditable after a swap.
- **Gemini (ADR-023, postponed 2026-12-10; do not implement):** `gemini` serves `conversation_llm` in `hosted` only. Capabilities streaming yes; structured output, seed, prewarm no → pre-warm is skipped and history stays block-truncated (no KV cache to protect; vendor implicit caching may report `cached_tokens` `[V]`). Thinking is turned off through `options.extra` `[V]` (latency). Safety block or empty stream → `ProviderUnavailable` → existing `LLM_FAILED` path. `analysis_llm` + `gemini` is a startup `ConfigError` until a locked gate passes; `run_evals --role analysis_llm --provider gemini` exits 1 `no locked eval` without a call (T-045 behaviour). Turn latency on Gemini is not measured; AC-1 is a `local-offline` criterion and stays on Ollama.
