# ROADMAP

> **Plan the whole product, build one phase at a time.** Effort labels are *estimates* for one developer using Cursor at ~10–15 h/week; they are not commitments. Each phase ends with a **phase-exit review** (below) before the next starts.
> **Updated:** 2026-12-15 (T-104 Studio UI done; T-099, T-081, and T-055 open) · **Current phase:** **P4 — Vocabulary · Expression · Scenarios** (code in; exit open), alongside open **P2** (T-081) and **PL** (T-055). P1 owner exit closed 2026-12-10. Session 18 (2026-11-24) remains the talk evidence: first-audio p50 5.1 s `[M]`, review 579 s `[M]`. PL exit is not closed. S5b failed. S8 failed, so P4 has no better-way stage.

```
P0 Feasibility ─► P1 Talk & Review ─► PL Platform ─► P2 Teach & Master ══ MVP ══► P4 Vocabulary·Expression·Scenarios ─► P3 Pronunciation & Listening ─► P5 Depth & Polish
   (1–2 wk)          (3–5 wk)         (4–7 wk)         (4–6 wk)                      (4–6 wk; next)                        (4–6 wk; shape set by S5b)      (open-ended)
```
P4 runs before P3 (DECISIONS 2026-12-11): S5 failed, so the dependency rule below puts P3 second. Phase names and FR phase tags keep their IDs.

## P0 — Feasibility & Foundation  *(status: **done** 2026-11-11; D-13 conditional GO)*
- **Deliverables:** spike report, `config/models.yaml`, harness, bootstrap — **delivered** (T-011).
- **Exit criteria (met):** turn p50 ≤6 s `[M]` synthetic · S2 surfacing ≥70% (false-candidate conditional) · RAM ≤6.5 GB `[M]` · GEC P ≥85% on `owner_reviewed_v1` · models chosen · **owner exit D-13**.

## P1 — Talk & Review  *(status: **done** 2026-12-10; owner closed T-034; first usable alpha, v0.1)*
- **Objective:** natural offline voice conversation that ends with a trustworthy, evidence-backed Review and starts the persistent learner model.
- **Features:** FR-001, 002(light), 003, 010–014, 020, 022(basic), 023, 025, 026, 028, 030, 031, 032(basic), 035, 040, 045, 080–082; NFR-001…009.
- **Depends on:** P0 exit (D-13); D-01, D-04, D-11/ADR-014.
- **Constraints (D-13):** S2 false-candidate gating before surfacing; no phoneme flags (S5); conversation/analysis model `qwen3:4b-instruct`; re-verify latency on real voice.
- **Deliverables:** running app (Setup, Onboarding, Conversation, Review, History, Settings/Data); migrations 001; analysis pipeline stages 1–8,10,11; eval reports; offline test.
- **Exit criteria (owner-closed 2026-12-10, T-034):** AC-1/AC-2 latency and review time from session 18 (p50 5.1 s `[M]`, review 579 s `[M]`; offline owner-stated). AC-3: one stored dispute and one measured export (session 13). The network-off conversation, the week of use, the ≥20-flag audit at ≥85% valid, and one delete-all are closed by owner instruction; no new evidence file.

## PL — Platform: several clients, deployed backend, swappable providers  *(status: **in progress** 2026-12-08, D-14; T-038–T-054, T-058, T-059, and T-060 done; T-055 evidence in, exit open; next code T-061)*
- **Objective:** the web app and a Flutter Android app share one versioned backend; the backend can be deployed; every model role can point at a local model or a paid API by config. `local-offline` stays the default profile. **2026-12-08:** T-054 done (`2ba98ca`, `049989e`): Android client in `mobile/`. `flutter test` 14 passed `[M]`. No device run. T-058 done (`33c87e9`): encrypted backup, app DB role, CI image build, `docs/deploy.md`. `compose_smoke` exit 0 `[M]`. **T-055** evidence is in (`evals/reports/t055-pl-exit-2026-12-08.md`): suite **598** passed / **1** failed `[M]` (privacy allow-list vs `mobile/lib/audio/*.dart`). Exit stays open. T-059 done (privacy allow-list). T-060 done (`test_auth.py` **14** passed `[M]`; hosted account delete only). Next code is **T-061** (cross-user HTTP tests). **2026-12-15 T-104:** both clients share the Studio chrome (presentation only; NFR-014). Flutter History screen added. No TLS/device pass.
- **Features:** FR-083, FR-084; NFR-001…003 (profile-scoped), NFR-014…018; ADR-016…019, ADR-032.
- **Depends on:** D-14 ✓. Owner decisions D-15 (hosting), D-16 (hosted storage), D-17 (sign-in) block only their own tasks. P1 owner exit (T-034) is closed. Code tasks started with config and providers, which do not change P1 behaviour.
- **Order:** config v2 → provider registry + neutral LLM contract → egress policy → ModelManager split → first remote provider + per-provider evals → per-user data → auth → API v1 + WS v1 + uploads → runtime split → Postgres/object storage → web client on v1 → containers/TLS/CI → Flutter client → exit verify (TASKS T-038…T-055).
- **Why before P2:** P2 adds `mastery_state` and practice tables; adding `user_id` first avoids a second tenancy migration.
- **Exit criteria:** `local-offline` passes all P1 tests and evals unchanged; one role switched to a paid API by config only, with no route or engine diff; analysis on any new provider passes the locked eval gates or stays disabled; two-user isolation tests green; web + Flutter complete Talk → Review against a deployed backend over TLS; account deletion works; cost limits enforced.

## P2 — Teach & Master (grammar)  *(MVP complete, v0.2; **approved for code 2026-12-10**, tasks T-066…T-083, T-100, T-101, T-120…T-123. T-066…T-080, T-083, T-100, and T-101 done. T-081 evidence `evals/reports/t081-p2-exit-2026-12-10.md` — phase not closed. T-082 done. T-100 and T-101: web and Flutter mic WAV. T-120…T-123: typed speak, hints, personal items, unique propose (D-24, D-25).)*
- **Objective:** close the loop — practise weaknesses with teaching, gated by honest mastery; planner decides what's next.
- **Demo path (order fixed):** Talk (stays on meaning, no repeated question, follows a topic change; ADR-025) → Review (quoted text, ≤3 focus, dispute; no stored-audio playback, ADR-024 accepted) → "Practise this" (evidence, card, exercises, spoken retry, verdict "Needs more"/"Improving") → Today (≤3 actions, one cited reason each) + Progress (4 states).
- **Features:** FR-022, 024, 041–044, 050–056, 070, 086; ≥8 concept cards (`reviewed_by_owner: false` until the owner reviews; doc 10 §11.6); delayed probes; Today screen; simulated-learner tests. Design: doc 07 §10, doc 08 §2.2/§4.2/§5, doc 09 P2 tables, doc 10 §3.1/§4/§11, doc 12 §1.1.
- **Depends on:** D-09; PL per-user data (T-046 done). T-034 is owner-closed (2026-12-10). PL exit (T-055) is open and does not block these tasks. ADR-024 (temp audio) is accepted (T-076 job audio; T-077 practice clips). ADR-023 (Gemini) is postponed. FR-029 moved to P4 (DECISIONS 2026-12-11).
- **Deliverables:** Practice Engine, mastery engine live, planner, Progress screen, content validator, content cards.
- **Exit criteria:** AC-4, AC-5, AC-6; 2 weeks real use; at least 3 concepts moved Needs practice→Improving with evidence; no premature "Mastered"; owner has reviewed ≥ 8 cards (doc 05 §13).
- **Owner gates carried from P1 (T-034, closed by owner 2026-12-10):** (1) one conversation with the network disabled; (2) one week of owner use; (3) owner audit of ≥ 20 confirmed flags at ≥ 85 % valid; (4) one measured delete-all. No new evidence file. Already measured: session 18 (2026-11-24) first-audio p50 5.1 s `[M]`, review 579 s `[M]`. AC-2 is judged on quoted sentences (ADR-024).

## P4 — Vocabulary, Expression & Scenarios  *(status: **code in** 2026-12-13, T-084…T-098 done except dropped T-093; **T-099** exit open; TASKS T-084…T-099)*
- **Objective:** speak with purpose. Grow and use a personal vocabulary, practise the situations the owner cares about (interviews, meetings, presenting and Q&A), and structure a spoken answer. Every gain cites evidence from the owner's own speech.
- **Why now (owner goals, D-02):** conversational confidence, presenting to large audiences, choosing the right sentence at the right time. It runs on the shipped models and reuses P2's practice engine, planner, probes, and nudges. Pronunciation waits: S5 failed (precision 0.49 `[M]`), and no open CPU model has published learner-speech precision clearly above 0.70 `[S]` (research 2026-12-11).
- **Features in:** FR-021 scenarios (5, curated, `reviewed_by_owner: false` until the owner reads each one); FR-029 do it again (moved from P2); FR-032 full vocabulary capture; FR-058 lexicon + FSRS + productive recall; FR-060 timed talks with point-reason-example structure; FR-071 weekly summary; **FR-087 guided talk** (D-26, ADR-035). Web and Flutter both (NFR-014). FR-027 is not in this phase (S8 fail, ADR-028).
- **Features out:** FR-036 full discourse analysis (only the structure markers inside FR-060); FR-061 Ask the coach (→ P5); FR-059 listening (→ P3); paid providers (ADR-023 postponed).
- **Order:** gate 1 done → T-084, T-086 (S8 fail), T-087 (S5b fail), and T-085 done 2026-12-11 → **gate 2 approved** 2026-12-11 → migration 010 + lexicon writes (T-088) → word resources (T-089) → capture (T-090) → FSRS practice → productive recall → scenarios → timed talk + retell → weekly summary → web → Flutter → exit verify. Better ways (T-093) are dropped.
- **Depends on:** P2 code done (T-066…T-083). **T-081 is not a blocker for design or spikes.** The owner started T-091 and T-092 on 2026-12-13 before the two-week trial ended, so AC-5 evidence is mixed with lexicon practice. T-055 does not block.
- **Design constraints for T-085:** review time is already 579 s `[M]` against the 600 s bar (NFR-006), so new LLM work must not delay the Review; NLP models load in analysis only, never beside the live stack (NFR-005, 6.5 GB); no runtime network for word lists (NFR-001); only shippable word lists (CEFR-J/Octanove, wordfreq; not Oxford, EVP, or COCA `[S]`); `lexicon_item` gets `user_id` (ADR-018) and the Learner service is its only writer (ADR-002); scenario steer fits the ADR-013 brief budget; a timed talk must not end on the 2 s silence rule.
- **Exit criteria** (numbers `[E]` until T-084/T-085 confirm them): (1) owner audit of ≥ 20 captured lexicon candidates, ≥ 85 % worth learning; (2) ≥ 5 lexicon items reach "used correctly unprompted on ≥ 2 distinct days after a ≥ 7-day gap" (doc 05 §9) within 3 weeks of real use, counting only spontaneous (S0) conversation use: not FSRS reviews, practice items, or a turn right after a nudge toward that word; (3) FR-027 did not ship (S8 fail), so the suggestion audit does not apply; (4) each of the 5 scenarios run once, owner realism rating ≥ 4/5 on ≥ 4 of them, turn p50 ≤ 6 s on a scenario session (NFR-004); (5) ≥ 3 timed talks and ≥ 1 retell with the delta shown, structure-marker precision ≥ 85 % on a gold set; (6) weekly summary rated useful two weeks running; (7) no regression: full pytest green, locked evals PASS, live RSS ≤ 6.5 GB, 10-min session analysed ≤ 10 min, offline guards, two-user isolation on every new table, web + Flutter parity.

## P3 — Pronunciation & Listening  *(after P4; S5b failed 2026-12-11, so the re-scoped shape below)*
- **Objective:** phoneme-level, L1-aware pronunciation practice with honest confidence; listening via dictation/shadowing.
- **Features:** FR-033, 034, 057, 059(part); phoneme provider, tips table, replay-vs-model; pron concepts.
- **Exit criteria:** ≥70% of pronunciation flags judged valid by owner over 100 samples; measurable reduction in targeted confusions across 3 weeks. If S5 fails, re-scope to read-aloud + shadowing only.
- **S5b (T-087, done 2026-12-11):** re-scored the owner's existing 60 S5 takes with ZIPA-Cr-small and POWSM-CTC (both CC BY 4.0 `[S]`). **Fail** on both (precision 0.34 and 0.30, careful false-alarm 0.77 `[M]`; bar precision ≥ 0.70, false alarm ≤ 0.20 `[E]`). P3 is the re-scoped version: read-aloud word recognition, minimal-pair recognisability, shadowing with pitch/energy/timing compared to the Kokoro reference, plus listening (FR-059); no phoneme verdicts.

## P5 — Depth & Polish *(optional items chosen by data)*
FR-015 barge-in, FR-016 own-voice playback (D-06), FR-072 time-capsule; L1-adaptive tuning; BKT/Elo if data justify; installer/packaging; performance upgrade path (second machine/GPU on LAN, TLS+auth ADR first).

## Phase-exit review (required)
1. Run `coach-verify` (tests, evals, privacy checklist, DoD). 2. Compare delivered vs exit criteria; list gaps. 3. Update docs via `coach-docs-handoff` (status, decisions, requirement statuses). 4. Owner retro: what hurt/helped in real use. 5. Re-prioritise remaining phases using real data (`coach-plan-tasks`); owner approves next phase. 6. Tag release; refresh HANDOFF.md.

## Dependency summary
P0 → P1 → PL → P2 → (P3, P4 independent after P2; P3 first if S5 passes) → P5. S5 failed, so the order is P2 → P4 → P3 → P5 (DECISIONS 2026-12-11). Content authoring (concept cards) is a continuous track from P2 onward.
