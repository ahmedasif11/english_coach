# 05 — Learning Methodology & Mastery Evaluation

> **Status:** Draft v0.1 — awaiting owner approval (mastery thresholds = decision D-09). Source of truth for teaching, feedback, evidence, and mastery logic. Implementation must match this doc exactly; tune numbers only via `config/mastery.yaml` + DECISIONS entry.
> **Summary:** Teach curated content, practise with a feedback ladder (prompt before answer), and certify mastery only from **independent, spontaneous, spaced** evidence. Conversation Mode gathers evidence silently; Practice Mode repairs weaknesses; later conversation verifies transfer. Evidence is weighted, time-decayed, and always explainable.
> **2026-12-10:** five ambiguity clarifications (§3 scaffold of covert nudges, §5 rung→observation, §7 verdict, §10 reply rules, §13 unreviewed cards); no threshold changed (DECISIONS 2026-12-10).
> **2026-12-11 (T-084):** §9.1–§9.5 vocabulary, scenarios, timed talk, retell, better ways, weekly summary. Numbers are `[E]`. Lexicon Established is not §6 Mastered.
> **2026-12-19 (D-25):** §7 queue order personal → generated (G1–G5) → curated seeds. §5 speak ladder is a form clue, not a new speaking prompt.
> **Evidence base:** `[S]` = fetched this session (doc 02 §3); `[B]` = background SLA/assessment knowledge, not re-verified now.

## 1. Pedagogical foundations
| Principle | Source | Design consequence |
|---|---|---|
| Corrective feedback works; **prompts > recasts** for learning, esp. free production `[S]` | Lyster & Saito 2010; Brown 2016 | Practice: prompt/clue first, explicit last. Conversation: silent, review-time feedback; optional implicit recast. |
| Spaced, longer-gap practice improves delayed retention `[S]` | Kim 2022 | Mastery requires ≥7-day span + delayed probe; vocab via FSRS. |
| **Noticing** own errors drives uptake `[B]` | Schmidt; Swain output hypothesis | Review/Practice always quote the learner's own sentences. |
| Pushed output & task repetition improve fluency/complexity `[B]` | Swain; Bygate; 4/3/2 | Coach asks for elaboration. P4 retell is one pass (§9.3); the full 4/3/2 sequence is later. |
| Input slightly above level (i+1) `[B]` | Krashen | Adaptive coach complexity; challenge ladder. |
| Mastery learning with prerequisites `[B]` | Bloom | Concept graph with prerequisites; no skipping gates. |
| Intelligibility principle > nativeness `[S][B]` | native-speakerism critique (Curran et al. 2025); Lingua Franca Core | Pronunciation priority by communicative impact. |
| Retrieval practice beats re-reading `[B]` | Roediger & Karpicke | Warm-up retrievals; mastery checks are cold. |

## 2. Skill domains and concept IDs
Concept ID = `domain.group.name`. Curated in `content/concepts/*.yaml` (P2+).
| Domain | Examples (v0 list; P2 builds ≥8 grammar first) |
|---|---|
| `gram` | `verb.past_simple`, `verb.present_perfect`, `verb.sv_agreement`, `verb.progressive`, `verb.future_forms`, `verb.modals`, `verb.conditionals`, `verb.passive`, `verb.gerund_infinitive`, `noun.articles`, `noun.plural_countable`, `prep.time_place`, `prep.dependent`, `order.questions`, `order.negation`, `clause.relative`, `clause.reported`, `clause.connectors`, `pron.reference`, `adj.comparatives`, `sentence.fragments_runons` |
| `pron` | `seg.th_dh`, `seg.v_w`, `seg.vowel_length`, `seg.final_consonants`, `seg.clusters`, `seg.r_l`, `stress.word`, `stress.sentence`, `rhythm.weak_forms`, `intonation.questions`, `connected_speech` — *priority order is set from the owner's L1 (supplied at onboarding) + observed data; no assumptions* |
| `vocab` | `topic.<x>`, `collocation`, `phrasal_verbs`, `word_choice`, `register` |
| `flu` | `pausing`, `fillers`, `self_repair`, `rate`, `chunking` |
| `comm` | `structure` (point-reason-example), `clarify`, `hedging`, `openers_closers`, `storytelling`, `opinion` |
| `listen` | `dictation`, `shadowing`, `gist`, `detail`, `connected_speech_decode` |
Each concept: level (A2–C1), prerequisites, contrasts-with, L1-notes, card path, opportunity detector (how "obligatory contexts" are recognised).
**P1 grammar mapping (DECISIONS 2026-11-13):** conversation analysis maps each error category to one coarse concept (`content/concepts/grammar_map.yaml`), using catch-alls `gram.verb.tense`, `gram.verb.form`, `gram.prep.general`, `gram.order.general`, `gram.adj.form`, `gram.other.general` where no single v0 concept fits. P2 refines them with opportunity detectors.

## 3. Evidence model (the Learner Model's currency)
An **observation** = one piece of evidence about a concept.
| Field | Values |
|---|---|
| `kind` | `error`, `correct_use`, `avoidance` (needed structure sidestepped), `self_repair`, `gap` (couldn't find word), `dispute` |
| `context` | `conversation`, `exercise`, `delayed_probe`, `baseline` |
| `scaffold` | **S0** none (spontaneous) · **S1** topic-cued (elicited, no form cue) · **S2** form-cued (exercise names the structure) · **S3** recognition (choose/spot) |
| `status` | `confirmed`, `suspected`, `disputed`, `rejected` |
| `confidence` | 0–1 from detectors |
| `weight` | context×scaffold (below) |
**Covert nudges (clarification 2026-12-10):** in Conversation, learner turns are S0 unless the coach turn just before carried a hidden nudge toward concept X. That next learner turn is S1 for X when X's delayed probe is not due, and S0 with context `delayed_probe` when it is due (topic-only cue, §6 (d), §7 stage 8). Other concepts in that turn stay S0.
**Weights (default):** S0 conv 1.0 · S0 delayed probe 1.5 · S1 0.8 · S2 0.5 · S3 0.25. Success uses weight as + to α; failure as + to β. Decay half-life 30 days. Only `confirmed` observations count toward state; `suspected` accumulates and is promoted on recurrence.

### 3.1 Confirmation rules (precision-first)
Grammar path (S3-adopted; doc 08 §4): an edit reaches **`confirmed`** when (a) the same minimal edit appears in **≥2 of 3** corrector samples, (b) the LLM type classifier returns a valid taxonomy type (op comes from code, not the LLM), (c) a **deterministic dialect allow-list** does not demote it, and (d) optional **ASR word confidence ≥0.7 on the span** when A/B agree — **(d) untested in P0 spikes; implement in P1**.
Also `confirmed` if: same category `suspected` **≥2×** in separate turns within 3 sessions (recurrence promotion).
ASR-A/ASR-B **filtered** divergence candidates (doc 08 §3) add supporting evidence but alone do not confirm. Owner dispute → `disputed` (excluded from mastery; counted in precision stats; ≥3 disputes on one pattern lowers detector weight).
**Supersedes:** treating a single GECToR tag or an LLM `no_error` veto as authoritative.
**Denominators:** an error rate needs opportunities. Practice items give exact opportunities. In conversation, track **errors per 100 words per category** (primary trend) and add `correct_use` observations where the concept's opportunity detector fires (e.g. past-tense verb in past context) — start with a few detectors; absence of detector ⇒ concept uses rate-only trend and cannot reach Mastered from conversation alone.

## 4. Error taxonomy → feedback priority
Categories follow ERRANT-style operation×type (missing/replacement/unnecessary × part of speech/agreement/tense/…) mapped to concept IDs. **Review prioritisation score** per category in a session:
`priority = freq_norm × impact × learnability × recurrence_boost × stage_fit`
- `impact`: 1.0 global (blocks meaning: word order, tense confusion, missing negation) · 0.6 local (articles, plural s).
- `learnability`: 1.0 rule-governed · 0.5 lexical/idiomatic.
- `recurrence_boost`: 1 + 0.25×(sessions in last 14 days containing it, max 4).
- `stage_fit`: 0.5 if concept far above learner level.
Review shows **top 3** + collapsed "also noticed". Positive evidence (improved categories, new words, longer runs) is mandatory in every Review.

## 5. The feedback ladder (Practice Mode)
1. **Prompt**: "Check the verb — is this happening now or finished?" (metalinguistic clue / elicitation) → learner retries. For `speak_guided`, this is a **form** clue on the same task (not a second speaking scenario). `speak_free` stays a generic “tell me a bit more” with no form.
2. **Hint**: narrow it ("past simple of *go*?"). Item `hint` required for `speak_guided` (G4-safe). Empty hint must not be shown; fall back to the card form clue. `speak_free` never gets a form hint.
3. **Explicit correction + why** (rule from card, linked example). Item scheduled again later in the session and again next day.
Success at rung 1 = full credit; rung 2 = 0.6; rung 3 = 0.2 (counts as failure for mastery, as learning for adaptation). One observation per item, from its final rung: rung 1 → `correct_use` at the scaffold weight; rung 2 → `correct_use` at 0.6 × weight; rung 3 → `error` at the scaffold weight (clarification 2026-12-10). Feedback text comes from card templates + LLM paraphrase constrained to card facts. Never shows an LLM-invented rule.
**Conversation Mode:** no live feedback. Optional `implicit_recast` toggle: coach naturally restates correct form in its reply once per ≥3 turns, never mentions the error.
**Guided talk (FR-087, D-26):** same partner conversation, plus one grammar-only correction after the learner turn when the Stage A corrector + code diff find a non-style edit. Spoken line is the template `Try: {corrected}.` (not a grammar lecture). Then the conversation reply. Live correction is noticing, not an observation. Mastery still uses Finish analysis (§3). No naturalness rewrite (§9.4).

## 6. Mastery states and rules
Surface states (what the user sees): **Needs practice · Improving · Mastered** (+ *Unassessed* before enough evidence; *Regressed* shown as Improving with a flag).
Per concept maintain decayed Beta posterior (α, β) from §3 weights; prior from level: pseudo-count 2, mean 0.85/0.6/0.3 for concept ≥2 / 1 / 0 levels below-at-above learner level.
| State | Rule (all defaults; `config/mastery.yaml`) |
|---|---|
| **Unassessed** | effective evidence n < 3 |
| **Needs practice** | n ≥ 3 and posterior mean < 0.65 |
| **Improving** | n ≥ 3, mean ≥ 0.65, Mastered criteria not met |
| **Mastered** | **ALL:** (a) mean ≥ 0.90 and 10th-percentile ≥ 0.80; (b) ≥ 6 independent opportunities (scaffold S0/S1) including ≥ 3 S0 (spontaneous); (c) qualifying successes on ≥ 3 distinct days across ≥ 3 sessions, first→last ≥ 7 days; (d) ≥ 1 **delayed transfer probe** passed (≥ 48 h after last teaching/practice of this concept, no cue, S0); (e) last 3 independent opportunities all correct |
| **Regressed** | previously Mastered and ≥2 errors in last 5 independent opportunities → Improving + flag, light re-teach scheduled |
**Exercise completion never advances state beyond Improving** (S2/S3 evidence cannot satisfy (b)–(d)). Unit-tested as AC-6.
Mastered concepts get **retention probes** (spacing ~7→14→30→60 days, jittered) embedded in conversation/warm-ups; a failed probe counts as evidence like any other.

## 7. Practice Mode session flow (maps to owner's 9 steps)
| Stage | Owner's step | What happens |
|---|---|---|
| 0 Diagnose | — | Show evidence ("7 past-tense errors in 3 sessions"); get consent to start |
| 1 Teach | 1,2,3,4,5 | Card: what it is; forms & when to use; **contrast with neighbouring concepts** (present/future); ✓/✗ examples; common mistakes; L1 note. Audio of examples (TTS). Max ~3 min; learner can skip if already confident (then a quick pre-test decides) |
| 2 Noticing | 5 | Learner's own mistaken sentences (text) with the corrected form — "you said / try it as" |
| 3 Controlled practice | 6 | S3→S2 items: choose, fill, transform, error-spot (8–10 items, mixed with *contrast* items). Fill order: personal error-spot → generated (passed guards, unique) → curated seeds |
| 4 Guided speaking | 6,7 | S2: structure named; prefer a generated prompt from the learner's error context + card `when`; else seed. Spoken **or typed**; detector/form eval; feedback ladder |
| 5 Free transfer | 7,8 | S1: cue-free topic prompt; form not mentioned; generated topic only if it names no target form; else seed |
| 6 Adapt | 8 | Next set difficulty/weakness-targeted; interleave with a previously learned concept |
| 7 Verdict (session) | 9 | "Improving"/"Needs more" with evidence — *never Mastered here*. "Improving" iff this run's mean item credit ≥ 0.65 and ≥ 1 spoken item (stage 4 or 5) succeeded at rung 1–2; otherwise "Needs more" (clarification 2026-12-10). The verdict describes the run; the concept's state is still the §6 fold |
| 8 Delayed check | 9 | Next-day/3-day cold probe (warm-up or covert in Conversation); passing contributes to criterion (d) |
**Exercise validity guards (deterministic):** each generated or curated item must pass: answer key unique; "correct" sentence yields zero GEC edits; "incorrect" sentence yields the intended edit category; no leakage of answer in prompt; difficulty tag in range. Items failing guards are discarded. Runtime propose (ADR-034) uses the same G1–G5; fail closed to seeds.
**Adaptation rule:** rolling accuracy ≥85% over last 6 → raise difficulty/scaffold down one level (S2→S1); ≤50% → drop one level and re-show card excerpt; 3 consecutive fails → pause, offer explanation again, schedule for next day.

## 8. Pronunciation methodology (P3)
- **Target = intelligibility**; accent target (US/UK) chosen for model voices/references only.
- **Priority** from (a) L1-transfer table for the owner's L1, (b) observed phoneme confusions in recordings, (c) functional load (contrasts that distinguish many words first).
- **Flow:** perceive (hear contrast, identify) → isolated production → words → phrases → minimal pairs in sentences → spontaneous (covert probes in conversation).
- **Feedback:** expected vs heard IPA with confidence ("I think I heard /t/ — target /θ/"), **replay own vs model**, hand-written articulation tips (not LLM-generated: wrong instructions are worse than generic ones), retry loop. Flags in free speech only when ≥3 tokens agree.
- **Honesty:** scores are practice signals; ~30% false alarms expected in published open systems `[S]`; stress/intonation lower trust.
- **Mastery:** same rules as §6, with scaffold S0 = spontaneous speech tokens; `pron.*` concepts require ≥ 12 tokens across ≥3 sessions.

## 9. Fluency, vocabulary, communication
- **Fluency (objective):** articulation rate, speech rate, mean length of run, mid-clause pause rate, filler rate, repetitions/self-repairs per 100 words, lexical diversity (MTLD). Baseline per owner; trend vs own baseline (not vs "native" norms). Drills: task repetition, 4/3/2 retell, chunk practice. Fluency "mastery" = sustained improvement vs baseline over 3 weeks, not a threshold state. The full 4/3/2 sequence is not in P4; P4 retell is one pass (§9.3).
- **P4 (T-084, 2026-12-11):** §9.1–§9.5. Every new number is `[E]`. None of these states is §6 Mastered. An FSRS review, a practice item, and the turn right after a nudge never satisfy the unprompted-use rule (same principle as AC-6).

### 9.1 Vocabulary (FR-032, FR-058)
A session proposes at most **8** lexicon candidates `[E]`. Review shows at most **5** `[E]`, gaps first.

| Source | Becomes a candidate when |
|---|---|
| Gap | A gap cue ("how do you say", an L1 insertion, or a circumlocution cue) on the readable transcript. ASR-B is not required. |
| Above-level use | A content word (not a name, not a function word) whose lemma is in both ASR passes, is not inside a confirmed grammar-error span, and did not appear in the immediately previous coach turn. CEFR-J band strictly above the learner's self-level (B1 → B2 or higher). If CEFR-J has no band, Zipf frequency below **4.0** `[E]`. |

The owner keeps or skips each shown candidate. Only a kept item is scheduled. Three skips of the same lemma stop further proposals `[E]`. A skip is not a dispute. A candidate, a kept item, and a qualifying use are lexicon events, not observations on `vocab.*` or any other concept. They cannot satisfy §6.

| State | Meaning |
|---|---|
| Proposed | Captured, not kept. Not scheduled. |
| Learning | Kept. FSRS schedules reviews. |
| Used unprompted | One qualifying use. |
| Established | Qualifying uses on ≥ 2 distinct days, first to second ≥ 7 days. Replaces the old "mastered" line for words. Never shown as Mastered. |

A **qualifying use** needs all of: lemma match; both ASR passes contain it; the turn is conversation scaffold S0; the previous coach turn did not nudge this lemma; the token is not inside a confirmed grammar-error span. "Correctly" means that check. No LLM judgement of collocation. FSRS reviews and practice items may update the schedule only.

A due Learning item may appear on Today. Productive recall in conversation is a stretch target (§10), disclosed in Review. That nudged turn does not count. Planner `need` for a due Learning item is **0.6** `[E]`. Needs practice (1.0) and Regressed (0.9) still rank above it. It can outrank Improving (0.5). Established items are not Today items unless a retention review is due.

### 9.2 Scenarios (FR-021)
Five curated scenarios. `reviewed_by_owner: false` until the owner reads that scenario; an unreviewed scenario can be played and its checklist shown, and it does not count toward the P4 exit realism rating. The coach stays in character: §10 still holds (one question, no live correction, no teaching). The steer is one brief line. Review lists each goal as met or not seen; a met goal quotes one learner sentence. Checklist results are not observations and do not change §6 state. Default level is the owner's self-level, with one easier and one harder steer.

| Id | Situation | Goals |
|---|---|---|
| `scn.interview` | Job interview | A specific example; a result; one question back; answers the question that was asked |
| `scn.meeting` | Work update | Point in the first sentence; one reason; disagrees without a personal attack; names a next step |
| `scn.small_talk` | Social chat | Opens with more than "how are you"; follows the other person's topic; adds one detail of their own; closes |
| `scn.phone` | Phone call | Says who they are; says why they called; leaves a callback detail; confirms the message |
| `scn.presentation_qa` | Audience question | Restates the question in one clause; a point; a reason or example; if unsure, says what they would check instead of inventing |

### 9.3 Timed talk and retell (FR-060, FR-029)
One prompt: an opinion, a process, or an event. Length **90 s** default; the owner may pick **60** or **120** `[E]`. A silence does not end the talk. The learner ends it, or the timer does.

Structure markers are present or absent, each with a quote. This is the only discourse slice in P4 (FR-036 itself is P5):
- **Point:** a claim or stance in the first **40 words** `[E]`.
- **Reason:** a because / so / since clause, or "the reason is".
- **Example:** "for example", "for instance", or a specific name or number.

Fluency numbers are this talk versus the owner's baseline (a trend). Coherence, hedging, and clarity are not scored. A marker is not an observation and does not change §6 state, including `comm.structure`.

**Retell:** Review may offer one retell of the same prompt. The delta shows word count, fillers per 100 words, and any marker absent last time and present this time. No improvement sentence without a cited number. Grammar analysis still runs; the delta is not a mastery shortcut.

### 9.4 Better ways to say it (FR-027)
S8 failed on 2026-12-11 (ADR-028). This subsection is not built. The rule if a later decision retries it: a suggestion, never an observation, never written by the Learner Model. At most **3** shown per session `[E]` (inside the requirement's 3–5). Never on a sentence Review already shows as a confirmed grammar error. One rewrite or none.

### 9.5 Weekly summary (FR-071)
Facts only. Every number is copied from stored metrics or counts: minutes, sessions, and words; grammar concepts whose §6 state changed, naming the rule; lexicon items kept and items that became Established; the top recurring grammar category and its count; next week's focus as the planner's top item and its one-line reason. Optional LLM prose is kept only when every number in it appears in those facts; otherwise the template is shown. No advice beyond the facts.

## 10. Conversation Mode methodology
- **Reply rules (clarification 2026-12-10, ADR-025):** one question at most per reply; never repeat a question, summary or prompt the coach already gave in this session; reply to what the learner means even when the words are broken. A topic (pack or steer) is a starting point, not a lock: when the learner changes subject, follow them. Probe targets are reached by occasional hidden nudges, never by pulling every turn back to the opening topic.
- **Coach behaviour:** ≤3 sentences, one question, level i+1 vocabulary; asks for elaboration/examples (pushed output); clarification requests when ASR is uncertain (realistic signal); remembers profile facts; no meta-teaching; no unsolicited corrections.
- **Session plan (hidden):** ≤2 **probe targets** (weak concepts to elicit covertly via topic choice, e.g. "last weekend" → past simple) + ≤2 **stretch targets** (new structures, or a kept lexicon lemma). A lexicon nudge is disclosed in Review. The next learner turn does not count as an unprompted use of that lemma (§9.1).
- **Challenge ladder:** share facts → opinion → hypothetical → argue/defend → narrative → professional register. Moves up when fluency metrics + error rate allow; moves down on long pauses/abandonments.
- **Optional visible "mission"** (user-chosen): e.g., "use 3 new words today".
- **Length:** 10–20 min; coach wraps up with a one-sentence recap, then Review.
- **Guided talk:** `conv.v2` partner rules still hold for the conversation reply (one question, no meta-teaching in that reply). The correction is a separate code-built utterance, not a coach-history row. Do not classify or explain the rule live. Do not correct pronunciation or “nicer phrasing.”

## 11. Planner (what next)
Deterministic scoring (LLM-free), each candidate activity gets `score = need × evidence_confidence × due × variety`:
`need` from state (Needs practice 1.0 > Regressed 0.9 > Improving 0.5 > Unassessed 0.4 > Mastered 0.1 unless probe due); a due lexicon review uses `need` 0.6 `[E]` (§9.1); `due` boosts overdue probes/FSRS items; `variety` avoids same concept 2 days running and balances domains; daily budget respects owner's available minutes. Output = Today plan of ≤3 items, each with a one-line **evidence-cited reason**. A lexicon reason cites the lemma and the due date. Proposed items are not candidates. Owner can swap/skip; skips are logged as signal.

## 12. Cold start
First sessions have little evidence: P1 baseline conversation + level self-rating seed priors; planner prefers conversation until ≥3 sessions; first Practice suggestions come from the top confirmed categories only.

## 13. Concept card schema (content contract)
```yaml
id: gram.verb.past_simple
level: A2
prereqs: [gram.verb.present_simple]
contrasts: [gram.verb.present_perfect, gram.verb.present_simple]
explain: {what: "...", when: ["finished time", "..."], forms: {regular: "...", irregular: "..."}}
examples: {correct: [...], incorrect: [{text: "...", fix: "...", why: "..."}]}
common_mistakes: [...]
l1_notes: {default: "...", by_l1: {}}
detector: {opportunity: "past_time_context+finite_verb", error_categories: [R:VERB:TENSE, M:VERB:FORM]}
exercises: {seed_items: [...], generators: [...]}
reviewed_by_owner: false
```
Cards are authored at development time (Cursor assisted), validated by scripts, and **reviewed by the owner** before `reviewed_by_owner: true`; unreviewed cards are not used for mastery. Meaning (clarification 2026-12-10): exercise observations and detector `correct_use` observations derived from a card enter the §6 fold only while that card is `reviewed_by_owner: true` at the same `card_version` stored on the observation. Practice on an unreviewed card still runs, shows a verdict and is marked "draft card"; conversation `error` observations count regardless of cards.
