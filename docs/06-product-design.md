# 06 — Product Design: Workflows, Journeys, MVP & Prioritisation

> **Status:** Draft v0.1 — awaiting owner approval (MVP scope = decision D-03).
> **Summary:** Five surfaces (Today, Conversation, Practice, Review, Progress). The MVP is the **smallest closed loop**: voice conversation → evidence-backed review → grammar practice with mastery gates → planner. Everything else is sequenced by learning value ÷ (effort × technical risk).
> **2026-12-11 (T-084):** "Do it again" is P4 (one retell). Listening is P3. Weekly check-in facts are P4; the time-capsule prompt stays P5.
> **2026-12-11 (T-100, T-101):** Web and Flutter Practice record a spoken item from the mic (16 kHz WAV, 30 s). No device or browser mic pass.

## 1. Information architecture
```
Today ─┬─ Start Conversation ─► [Live] ─► Review ─► (recommended) Practice
       ├─ Start Practice (concept) ─► [Teach→…→Verdict]
       └─ Warm-up (due retrievals)
Progress (mastery map, trends, evidence drill-down)    Settings / Data
```
Navigation: left rail with Today · Conversation · Practice · Progress · Settings. Minimal chrome; captions always on.

## 2. Key user journeys
| ID | Journey | Steps | Success signal |
|---|---|---|---|
| J1 | **First run** | Setup check (mic/audio/models/offline) → profile (goals, L1, accent, interests, level) → 5-min intro conversation → first Review → Today plan | Learner model seeded; owner understands what the app knows about them |
| J2 | **Daily loop (15 min)** | Today → 2-min warm-up retrievals → 1 practice concept *or* conversation → Review → done | Plan completed without friction |
| J3 | **Talk → Review → Fix** | Conversation 10–20 min (no interruptions) → Review in ≤10 min: 3 focus points quoting own sentences, positives, fluency, new words → tap "Practise this" | Owner starts targeted practice in one tap |
| J4 | **Learn a concept** | Practice → Diagnose → Teach → Noticing → Controlled → Guided → Free transfer → Verdict (Improving/Needs more) | Concept state moves with explained evidence |
| J5 | **Prove mastery** | Delayed probe appears next day (warm-up or covert in talk) → pass → repeated across days → Mastered; later regress → flagged → light re-teach | State changes only on rule-satisfying evidence |
| J6 | **Pronunciation (P3)** | Pick/planned sound → perceive → produce → replay vs model → words → sentences → spontaneous probe | Confusions decrease; flags precise |
| J7 | **Weekly check-in** | Progress → cited counts (minutes, sessions, words, state changes, lexicon kept / Established), next-week focus from the planner | Every number traces to a stored fact (P4, doc 05 §9.5). Time-capsule playback stays P5 |
| J9 | **Scenario (P4)** | Pick one of five situations → talk in character → Review checklist, each met goal with a quote | Checklist is not a mastery change |
| J10 | **Timed talk (P4)** | One prompt, 60, 90, or 120 s, pauses do not end the turn → point / reason / example markers → optional one retell with a cited delta | Markers are present or absent; fluency is a trend vs self |
| J13 | **Guided talk (P4, FR-087)** | Talk launch → **Coach me** (beside timed talk) → speak → if grammar edits, hear/see “Try: …” then the coach answers → Finish → same Review as Talk | Default Start talking never shows live grammar; no “better ways” copy |
| J8 | **Dispute** | In Review/Practice tap "not an error / I didn't say that / ASR wrong" → thanked, evidence updated | Precision improves; trust kept |
| J11 | **Edit account** | Settings → see name and email → change display name / L1 / goals / accent / level / minutes / interests → password accounts change email or password with current password → Google email stays labelled read-only | Saved fields return on next GET; Talk greeting uses the new display name |
| J12 | **Switch activity** | Leave Talk/Practice/Scenario without Finish (pause) → start another task → sheet: Continue previous **or** Start this instead (quietly leave the old one, no review) → new task starts | Never stuck on 409; abandoned work is not resumable |

## 3. Screens (MVP)
1. **Setup/Health** — models present, mic test (VU meter + playback), offline badge. **As built (T-027):** `/` shows the offline badge, each model role (loaded or not), a 3-second mic record/playback, and a link to profile.
2. **Onboarding** — 5 fields; skip-able except L1/goal. **As built (T-027):** `/onboarding/` asks L1 and goal (required) plus accent, level, minutes/day, interests (skippable) and PUTs `/api/profile`. The intro conversation is T-028.
3. **Today** — plan cards (reason line), streak/minutes, "start" buttons.
4. **Conversation (Live)** — large state indicator (Listening · Thinking · Speaking), live captions for both sides, push-to-talk/hands-free toggle, mission chip (optional), end button, latency debug toggle. *No grammar UI on default Talk.* **Guided talk (D-26):** launch option **Coach me**; show You said / Try this when a `correction` frame arrives; then coach captions as today. **As built (T-028):** `/talk/` starts `POST /sessions` mode `conversation`, streams 16 kHz PCM16 from an AudioWorklet (silent gain into the graph), plays tagged TTS on a separate context, holds the mic uplink until local playback ends and state is `listening`, and shows analysis progress after End. Mission chip is not built. Real-mic timing is not measured. **As built (T-115, D-23, ADR-033):** leaving without End pauses (`active`). Start Talk/Scenario/Practice/Timed talk while another session is `active` shows Continue previous vs Start this instead. History lists Continue for `active` and End (Finish → analysis).
5. **Review** — header (duration, words, rate); **Focus 1–3** cards (your sentence, what's different, why, "Practise this"); "Did well"; fluency strip (this session vs your baseline); new words; "Also noticed" (collapsed); each flag has ⋯ dispute. **As built (T-029):** `/history/` lists `GET /sessions`. `/review/?session=<id>&job=<id>` renders `review.v1` (summary, focus, positives, fluency vs baseline, new words, collapsed also-noticed). Own audio is fetched with the token, not put in the URL. Dispute posts the four reasons. "Practise this" is visible and disabled. A failed analyze job stops the wait. Real playback and a persisted dispute are not measured in the browser.
6. **Practice** — card view (Teach) → exercise view (prompt, record/answer, feedback ladder panel) → verdict. **As built (T-079, T-100):** `/practice/` runs Diagnose → Teach → Noticing → items → verdict. A spoken item has Record/Stop (mic, 16 kHz WAV, 30 s cap) plus a typed answer. Teach shows correct examples only. No browser mic pass. **As built (T-101):** Flutter Practice uses the same Record/Stop, 30 s cap, and typed fallback. `flutter test` **26** passed `[M]`. No device run.
7. **Progress** — mastery map (grouped by domain; 3 colours + unassessed), errors/100 words trend, fluency trend, click concept → evidence drill-down.
8. **Settings/Data** — devices, voices, models, retention, correction toggle, export, delete. **As built (T-030):** `/settings/` lists model roles from `GET /health` (loaded or not), edits personal facts, downloads `GET /export`, deletes one session, and deletes all data after the field is exactly `DELETE`. Coach voice, retention days, and live correction are explained and not editable (no API). A real file download is not measured in the browser. **Design (D-22, ADR-032):** Settings opens with **You** (avatar initial, display name, email; password change; Google email read-only) then **Learning** (FR-001 fields, same as onboarding, L1 + one goal required) then existing session/data actions. **As built (T-109, T-110):** Settings (Flutter and web `/settings/`) loads GET `/me` + `/profile`, saves PUT `/profile` and PATCH `/me` / POST `/auth/password` for password accounts; Google email read-only; facts/export/delete unchanged on web. Frontend **109** Vitest `[M]` 2026-12-17.

## 4. Conversation turn state machine
`IDLE → LISTENING (VAD/PTT) → TRANSCRIBING → THINKING (LLM) → SPEAKING (TTS stream) → LISTENING`
Exceptions: ASR empty/low-confidence → coach asks natural clarification; model failure → text fallback banner; user pause > 6 s → coach waits (no filler), >20 s → gentle prompt. Barge-in not in MVP.

## 5. What makes it more than "ChatGPT with a mic"
| Gap in generic voice AI | Our answer |
|---|---|
| Forgets mistakes | Persistent evidence store → Learner Model |
| Corrects inline or never | Silent analysis + prioritised review |
| No proof of learning | Mastery gates (independent, spaced, spontaneous) |
| Generic lessons | Planner over concept graph from *your* data |
| Black box | Evidence drill-down on every claim |
| Cloud/paywalled | Local, free, owned data |

## 6. Added value beyond the owner's brief (kept only if learning-justified)
| Addition | Why | Phase |
|---|---|---|
| Today/planner screen | Removes "what should I practise?" decision fatigue | P2 |
| Dispute button | Precision + trust loop for imperfect AI | P1 |
| Covert elicitation + transfer probes | Only way to measure spontaneous mastery | P2 |
| Noticing from own sentences | Strongest evidence-based hook | P1 |
| Task repetition ("Do it again") | One retell; delta is cited counts and markers (doc 05 §9.3) | P4 |
| Time-capsule | Visible long-term progress → motivation | P5 |
| Pre-task planning option (30 s think-time) | Supports complexity/fluency | P2 |
Rejected: avatars, leaderboards, exam prediction, multi-user, cloud sync (no learning value for this owner / violate constraints).

## 7. MVP definition & rationale
**MVP = P0 (feasibility) + P1 (Talk & Review) + P2 (Teach & Master — grammar).** First usable alpha lands at end of P1.
| Included | Why |
|---|---|
| Voice conversation (offline) | Core vision; quickest source of real evidence |
| Dual-pass ASR + GEC + taxonomy + fluency metrics | Enables honest review; fluency metrics are low-risk, high-value |
| Review w/ quoted sentences + dispute | The "personal teacher" moment; trust loop |
| Persistent evidence → mastery engine | The differentiator; must exist before it can be tuned |
| Practice for ≥8 grammar concepts (teach→verify) | Closes the loop; grammar is most detectable locally |
| Planner "Today" | Makes the loop autonomous |
| Excluded from MVP | Reason |
| Phoneme pronunciation | Highest technical risk (~30% false alarms, L1 bias) → needs its own P3 with P0/S5 evidence |
| Vocabulary SRS, listening, express, scenarios | Valuable but each needs content volume; none is required to prove the loop |
| Barge-in, cloning, installer | Polish / low evidence of value |
**Why not start with pronunciation?** Biggest market pain but weakest local reliability; building on shaky signals would damage trust before the learner model exists. P3 reuses the same evidence/mastery machinery once it is proven.
**Why not Practice-only first?** Without conversation evidence, Practice is a generic course — the thing we explicitly reject.

## 8. Feature prioritisation (value ÷ cost, risk-adjusted)
| Feature | Learning value | Effort | Risk | Priority → Phase |
|---|---|---|---|---|
| Voice conversation + review | H | M | M (latency) | 1 → P1 |
| Learner model + mastery | H | M | L | 2 → P1/P2 |
| Grammar practice w/ gates | H | H (content) | L | 3 → P2 |
| Fluency metrics | M-H | L | L | 4 → P1 |
| Planner | M-H | L | L | 5 → P2 |
| Pronunciation phoneme feedback | H | H | **H** | 6 → P3 (after S5) |
| Vocabulary SRS + productive recall | M-H | M | L | 7 → P4 |
| Listening/shadowing | M | M | M (TTS-only audio) | 8 → P3 |
| Express/impromptu | M-H | M | L | 9 → P4 |
| Scenarios/role-plays | M | L | L | 10 → P4 |
| Naturalness upgrades | M | L | M (LLM quality) | 11 — not shipped (S8 fail, ADR-028) |
| Time-capsule | M | L | L | 12 → P5 |
| Voice cloning | L | M | M | 13 → P5 optional |
| Barge-in | L-M | H | H | 14 → P5 |

## 9. UX principles
Every spoken line has text; never show a grade without evidence; never use a red "wrong" alone (always what/why/try); praise specific improvements; sessions end on success; state names are exactly **Needs practice / Improving / Mastered**; uncertainty phrased honestly ("I think…"); one primary action per screen.
