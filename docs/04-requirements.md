# 04 — Requirements & Scope

> **Status:** Draft v0.2 — awaiting owner approval. Once approved, changes need a DECISIONS.md entry. v0.2 (2026-12-06, D-14): NFR-001/002/003 scoped to the `local-offline` profile; platform NFR-014…018 and FR-083 added for phase PL. 2026-12-10: FR-014, FR-026, FR-028, FR-082, and AC-2 audio clauses follow ADR-024 (accepted). The running app still stores audio until that task is built. 2026-12-11 (T-084, gate 1): FR-029 → P4; FR-059 → P3; FR-061 and FR-036 → P5 (P4 keeps only the FR-060 structure markers). 2026-12-11 (T-086): FR-027 is not shipped (S8 fail, ADR-028). 2026-12-17 (D-22): FR-084 account/profile edit. 2026-12-18 (D-23): FR-085 pause / resume / abandon. 2026-12-19 (D-24, D-25): FR-086 generated practice; typed spoken submit. 2026-12-19 (D-26): FR-087 guided talk.
> **Summary:** ID'd functional (FR) and non-functional (NFR) requirements with MoSCoW priority and target phase. **MVP = Phases 0–2** (Talk & Review → Teach & Master for grammar). Pronunciation, vocabulary SRS, listening, scenarios, cloning come later. IDs are referenced by tasks, tests, and architecture docs.
> **Legend:** Pri M/S/C/W = Must/Should/Could/Won't(yet). Phase P0–P5 (see ROADMAP.md).

## 1. Scope
**In scope:** single-user local app (`local-offline` profile) and, from phase PL, a deployed multi-user backend shared by the web app and a Flutter Android app (`hosted` profile, D-14); voice conversation; analysis; learner model; practice with mastery; planner; progress; local data ownership.
**Out of scope:** see doc 01 §5.
**Assumptions:** one owner, one reference machine class (CPU-only, ≥14 GB RAM), headphones+mic available, English-only UI, owner's L1 and goals provided during onboarding. **Constraints:** `local-offline` (default): free, local, offline after setup; no paid/cloud AI at runtime. `hosted`: per-role providers may be paid APIs, chosen by config (D-14). Licences tracked in both.

## 2. Functional requirements

### 2.1 Onboarding & profile
| ID | Requirement | Pri | Ph |
|---|---|---|---|
| FR-001 | Capture and later edit the coaching profile: display name, goals, native language (L1), target accent (US/UK/either), interests, availability, self-rated level. | M | P1 |
| FR-002 | Baseline: a 5-min guided intro conversation seeds the learner model (level estimate, first fluency metrics). Structured diagnostic battery later. | M→S | P1 / P2 |
| FR-003 | Check microphone, audio output, models, and offline readiness before first session. | M | P1 |

### 2.2 Voice
| ID | Requirement | Pri | Ph |
|---|---|---|---|
| FR-010 | Browser mic capture → backend; VAD endpointing with manual push-to-talk fallback. | M | P1 |
| FR-011 | Local ASR with word-level timestamps and confidences. | M | P1 |
| FR-012 | **Error-preserving transcript** (dual-pass: readable + verbatim) so learner errors are not auto-corrected away. | M | P1 |
| FR-013 | Coach speech via local TTS, streamed sentence-by-sentence; every utterance also shown as text. | M | P1 |
| FR-014 | Hold each learner utterance's audio only until its analysis or scoring job ends (ADR-024); quote the learner's own words as text wherever they are cited. No later replay. | M | P1 |
| FR-015 | Barge-in (interrupt coach). | C | P5 |
| FR-016 | Optional own-voice cloned playback of corrected sentences (consent, local only). | C | P5 |

### 2.3 Conversation Mode
| ID | Requirement | Pri | Ph |
|---|---|---|---|
| FR-020 | Free spoken conversation: coach opener, topic choice or coach-suggested topic from interests; follow-up questions; context tracking within session. | M | P1 |
| FR-021 | Scenario role-plays (interview, meeting, small talk, phone, presentation Q&A). | S | P4 |
| FR-022 | Adaptive difficulty (level-matched vocabulary/complexity; "challenge ladder" opinion → hypothetical → argue → story → professional). | S | P1→P2 |
| FR-023 | **No interruption or correction by default**; optional toggle for implicit recasts in coach replies. | M | P1 |
| FR-087 | **Guided talk**: same voice conversation as FR-020, plus after each learner turn a grammar-only correction (you said / try this) then the coach’s conversation reply. Opt-in session mode; does not change FR-023 Talk. No naturalness rewrites (FR-027). Grammar for mastery still from post-session analysis (FR-025/030). | M | P4 |
| FR-024 | Covert elicitation: session plan steers questions toward weak structures from the learner model (disclosed afterwards). | S | P2 |
| FR-025 | Session end (Finish / review) triggers background analysis job; resumable if app closes. | M | P1 |
| FR-026 | **Post-session Review**: ≤3 prioritised focus points quoting the learner's own sentences, positives, fluency numbers, new vocabulary, recommended practice. | M | P1 |
| FR-027 | "Better ways to say it" naturalness upgrades (3–5 per session). Not shipped: S8 fail 2026-12-11 (ADR-028). | S | — |
| FR-028 | Autosave the transcript (and the turn's temp audio until its job ends) so a crash loses ≤ last turn. | S | P1 |
| FR-029 | "Do it again" task repetition from Review (one retell of the same prompt; measure delta). | C | P4 |

### 2.4 Analysis
| ID | Requirement | Pri | Ph |
|---|---|---|---|
| FR-030 | Grammar error detection and classification into the taxonomy (doc 05 §4) with confidence tier (confirmed/suspected). | M | P1 |
| FR-031 | Fluency metrics: speech rate, articulation rate, mean length of run, pause stats, fillers, repetitions, lexical diversity. | M | P1 |
| FR-032 | Vocabulary capture: gap cues ("how do you say…", L1 fallback, circumlocution) and above-level words the learner used (doc 05 §9.1). Repeated words stay a Review count, not a scheduled item. | S | P1→P4 |
| FR-033 | Pronunciation analysis on read-aloud items at phoneme level with confidence. | M | P3 |
| FR-034 | Pronunciation flags in free speech only when consistent across ≥3 tokens. | S | P3 |
| FR-035 | Owner can **dispute** any flag (“not an error”, “didn’t say that”, “ASR wrong”); disputes adjust evidence and tune thresholds. | M | P1 |
| FR-036 | Discourse/communication analysis (structure, coherence, hedging, clarity). P4 ships only the point-reason-example markers inside FR-060. | C | P5 |

### 2.5 Learner model & planner
| ID | Requirement | Pri | Ph |
|---|---|---|---|
| FR-040 | Persist every observation as timestamped evidence (source, context, spontaneity, confidence, status). | M | P1 |
| FR-041 | Compute per-concept state: Unassessed / Needs practice / Improving / Mastered (+Regressed); rule-based, reproducible. | M | P2 |
| FR-042 | Evidence drill-down: why is concept X in state Y (counts, dates, quotes). | M | P2 |
| FR-043 | Spaced retention probes for Mastered/Improving concepts, delivered inside Conversation or Today warm-ups. | S | P2 |
| FR-044 | Planner recommends next activity with evidence-cited reason; owner can override. | M | P2 |
| FR-045 | Personal fact memory (job, plans, family, interests) used to personalise conversation; editable/deletable. | S | P1 |

### 2.6 Practice Mode
| ID | Requirement | Pri | Ph |
|---|---|---|---|
| FR-050 | Concept library of curated cards (explanation, forms, contrasts, ✓/✗ examples, common mistakes, L1 notes). | M | P2 |
| FR-051 | Session flow: Diagnose → Teach → Noticing (own errors) → Controlled practice → Guided speaking → Free transfer → Mastery check. | M | P2 |
| FR-052 | Exercise types: choose, fill, transform, error-spot, speak-guided, speak-free. Speak items accept typed text or audio (D-24). | M | P2 |
| FR-053 | **Feedback ladder**: prompt/clue → retry → explicit correction + explanation. | M | P2 |
| FR-054 | Adaptive difficulty and follow-up sets based on attempt results. | M | P2 |
| FR-055 | **Mastery gate**: concept becomes Mastered only via independent + spaced + spontaneous evidence (doc 05 §6). | M | P2 |
| FR-056 | Practice built from the owner's own recorded mistakes (personal error-spot first when stage 10b passed). | S | P2 |
| FR-086 | A practice run fills remaining slots with LLM-proposed items that pass G1–G5 and are unique vs recent served hashes for that user+concept, grounded in recent observations (problem + when) and card `explain.when`/`forms`. Curated `seed_items` fill only after personal and generated items, or when propose fails. | M | P2 |
| FR-057 | Pronunciation practice flow (perception → production → words → sentences → spontaneous). | M | P3 |
| FR-058 | Vocabulary practice (personal lexicon, FSRS, productive recall inside conversation). | M | P4 |
| FR-059 | Listening: dictation, shadowing, comprehension at adjustable speed. | S | P3 |
| FR-060 | Express: timed impromptu talks with structure coaching (point-reason-example). | S | P4 |
| FR-061 | "Ask the coach" Q&A on English, grounded in the concept library. | C | P5 |

### 2.7 Progress & system
| ID | Requirement | Pri | Ph |
|---|---|---|---|
| FR-070 | Progress dashboard: mastery map, errors/100 words trend, fluency trends, minutes practised. | M | P2 |
| FR-071 | Weekly summary and next-week focus. | C | P4 |
| FR-072 | Time-capsule: repeat a fixed prompt monthly; side-by-side playback and metrics. | C | P5 |
| FR-080 | Model manager: health, versions, licences, lazy load/unload under RAM budget. | M | P0–P1 |
| FR-081 | Export all data; delete all data/audio; per-session delete. | M | P1 |
| FR-082 | Settings: models, voices, devices, correction toggle. | S | P1 |
| FR-083 | Accounts (`hosted`): sign in, own data only, delete my account and all its data from inside each client (D-17, ADR-018). | M | PL |
| FR-084 | Each client lets a signed-in user view and edit their account and coaching profile (display name, L1, accent, goals, interests, level, minutes/day). Password accounts may change email and password with the current password. Google-linked email is read-only (D-22, ADR-032). | M | PL |
| FR-085 | One live session per user. Leaving without Finish **pauses** it (`active`, resume later). Starting a different activity offers **Continue** or **Start this instead** (abandon the paused one: no resume, no analysis; UI does not say “abandoned”). Finish still analyses. | M | PL |

## 3. Non-functional requirements
| ID | Requirement (target) | Verification |
|---|---|---|
| NFR-001 | **Offline** (`local-offline` profile): zero outbound network at runtime after bootstrap. `hosted`: outbound only to the configured provider allow-list (D-14). | Network-namespace E2E test; egress allow-list test |
| NFR-002 | **Free** (`local-offline`): no paid APIs/subscriptions. `hosted` may use paid providers, opt-in per role. Every model licence and provider terms recorded. | Licence registry check |
| NFR-003 | **Privacy**: `local-offline`: all data local; server binds to 127.0.0.1; Host/Origin validated; no telemetry. `hosted`: TLS only; authenticated per user; data sent to a paid provider only with the user's consent; no product telemetry (operator logs/metrics carry no transcripts or audio) (doc 11 §6). | Security tests (doc 11) |
| NFR-004 | **Latency**: turn-end→first coach audio p50 ≤ 6 s, p95 ≤ 9 s on reference HW (stretch 4 s). | Latency harness (S1) |
| NFR-005 | **Memory**: live conversation peak RSS ≤ 6.5 GB; works with 8 GB free. | Resource test (S7) |
| NFR-006 | Background analysis of a 10-min session ≤ 10 min wall time without blocking UI. | Job benchmark |
| NFR-007 | **Precision-first**: ≥85% of "confirmed" grammar flags valid (owner audit), ≥70% pronunciation flags valid. | Eval harness + weekly audit |
| NFR-008 | **Reliability**: no data loss on crash (database transactions, autosave); graceful degradation if a model fails (text fallback). | Fault-injection tests |
| NFR-009 | **Accessibility/usability**: all speech has captions; keyboard operable; clear listening/thinking/speaking states. | Manual + UI tests |
| NFR-010 | **Maintainability**: provider interfaces for ASR/LLM/TTS/GEC/pronunciation; ≥80% coverage on core engines (mastery, planner, analysis). | CI coverage |
| NFR-011 | **Reproducible setup**: one bootstrap command; pinned versions; checksummed models. | Fresh-machine run |
| NFR-012 | **Explainability**: every recommendation/state cites evidence. | UI tests |
| NFR-013 | **Portability**: CPU-only baseline; auto-use GPU/other host if configured. | Config tests |
| NFR-014 | **Multi-client API** (PL): one versioned HTTP/WS contract serves the web app and the Flutter app; no client-specific logic in the API; older clients keep working within the supported version range (ADR-017). | Contract snapshot test; both clients on generated clients |
| NFR-015 | **Deployable** (PL): the backend runs as containers from env config and secrets; migrations run as a deploy step; TLS; health and readiness endpoints (ADR-019, D-15). | Compose smoke test; fresh deploy runbook |
| NFR-016 | **Swappable providers** (PL): any role can point at a local model or a paid API by config only; adding a provider changes no route or coaching-engine code; analysis roles gated by evals per provider (ADR-016). | Provider conformance suite; per-provider eval run |
| NFR-017 | **User isolation** (PL): no request, job or learner-model computation reads another user's data (ADR-018). | Two-user isolation tests on every endpoint |
| NFR-018 | **Cost control** (PL, `hosted`): per-user rate limits, session-length caps and usage metering for paid providers; spend alerts. | Quota tests; usage report |

## 4. MVP acceptance criteria (Phases 0–2 complete)
1. **AC-1** Owner completes a 10-min voice conversation fully offline (network disabled), with coach replies p50 ≤ 6 s.
2. **AC-2** Review appears within 10 min with ≤3 focus points, each citing the owner's own quoted sentences; ≥85% of confirmed flags valid in a 20-item audit.
3. **AC-3** Learner model persists across restarts; error counts per category visible; disputes recorded.
4. **AC-4** For ≥8 grammar concepts, Practice runs the full Teach→Mastery-check flow; states Needs practice/Improving/Mastered computed by documented rules; evidence drill-down works.
5. **AC-5** Planner's "Today" recommendation changes after the owner's performance changes (simulated-learner test passes; real-use confirmed over 2 weeks).
6. **AC-6** A concept cannot reach Mastered from exercises alone (unit-tested), and regresses when errors recur.
7. **AC-7** Export and delete-all work; no personal data in the repo directory.
