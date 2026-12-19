# 01 — Product Vision & Objectives

> **Status:** Draft v0.1 — awaiting owner approval · **Owner:** Ahmed · **Last updated:** 2026-12-06 (D-14: P7 and non-goals)
> **Summary:** A private, free, offline AI speaking coach whose core asset is a *Learner Model* (evidence-based memory of how you actually speak). Two experiences — **Conversation** (natural talk, silent analysis, rich review) and **Practice** (teach → practise → verify mastery) — are connected by a closed loop. Mastery is proven by independent use in later free speech, not by finishing exercises.

## 1. The problem

Learners with decent passive English plateau because:
1. **Nobody tracks their *specific, recurring* mistakes.** Teachers forget; apps teach a generic course; chatbots forget everything between chats.
2. **Feedback arrives at the wrong time.** Inline correction breaks fluency; no correction fossilises errors.
3. **"Completed the lesson" is mistaken for "learned it."** Real mastery = correct, unprompted use in spontaneous speech, days later.
4. **Speaking practice is expensive, embarrassing, or cloud-metered** (subscriptions, minutes caps, voice data on someone else's server).

## 2. Vision

> A personal English teacher that lives on your computer, listens to how you really speak, remembers every pattern, teaches exactly what you need, and only says "mastered" when you have proved it.

**Core principles**
| # | Principle | Consequence |
|---|---|---|
| P1 | **Learner Model first** | Everything reads/writes one evidence-based model; the LLM never "remembers" — the app does. |
| P2 | **Closed loop** | Conversation finds weaknesses → Practice fixes them → later Conversation verifies transfer. |
| P3 | **Mastery is earned** | Thresholds on independent, spontaneous, spaced evidence (see doc 05). |
| P4 | **Precision over recall** | One false "you made an error" costs more trust than a missed error. Show confidence; let the user dispute. |
| P5 | **Intelligibility over imitation** | Goal = clear, confident, natural English — not erasing your accent. |
| P6 | **LLM proposes, code disposes** | Small local LLMs hallucinate; curated content + deterministic validators guard teaching, scoring, and state. |
| P7 | **Local, free, private, honest** | Default `local-offline` profile: no paid API, no cloud AI at runtime. A `hosted` profile may use paid providers per role, only with the user's consent (D-14). Limitations are shown, never hidden. |
| P8 | **Small loops, real use** | Ship thin vertical slices; the owner uses them daily and the data drives the next phase. |

## 3. Refined experience model (improves the original two-mode idea)

| Experience | Purpose | When |
|---|---|---|
| **Today** (home) | One screen: "what should I do now?" — planner picks warm-up retrieval, one practice target, one conversation, with *evidence-cited reasons*. | Always |
| **Conversation** | Natural voice talk; no interruptions; silent analysis; covert elicitation of weak structures; scenarios later. Ends with a **Review**. | Daily |
| **Guided talk** | Same voice talk, plus a grammar-only “try this” after the learner turn, then the conversation continues. Finish still produces Review. Opt-in; default Talk stays silent. | When the learner wants live grammar noticing |
| **Practice** | Structured teach → check → practise → transfer for one concept (grammar, pronunciation, vocabulary, fluency, communication). | When planner/Review recommends |
| **Review** (post-conversation) | ≤3 prioritised focus points with your own sentences, replayable audio, positives, fluency numbers, recommended practice. | After each conversation |
| **Progress** | Mastery map (Needs practice / Improving / Mastered), trends, evidence drill-down. | Weekly |
| *Later:* Express (impromptu talks), Listening/Shadowing, Time-capsule (re-do a prompt monthly) | Fill the gaps in "thinking in English" and listening. | Phases 3–5 |

**Original requirements → where they live**: grammar → Practice+Conversation; pronunciation → Practice (P3) + free-speech flags; fluency → metrics every session; vocabulary → Lexicon (P4); listening → Practice (P3); "thinking in English" → Express + Conversation challenge ladder; confidence → low-stakes loop, positive evidence in every Review, visible progress.

## 4. Objectives and success measures (owner-centred)

| Objective | Measure (revisit after each phase) |
|---|---|
| Daily habit | ≥5 days/week, ≥15 min, sustained 6 weeks (self-reported + logged). |
| Recurring errors shrink | Errors per 100 spoken words in the top-3 categories ↓ ≥30% over 8 weeks (conversation mode, same-length samples). |
| Fluency up | Articulation rate and mean length of run ↑; filler rate ↓ (objective, from word timestamps). |
| Trust | ≥85% of "confirmed" grammar flags judged valid by owner (weekly 20-item audit). |
| Mastery is honest | No concept marked Mastered that regresses within 14 days > 15% of the time. |
| Practical | Owner reports more confidence in a real meeting/interview/call (monthly 1–5 self-rating + a time-capsule recording). |

## 5. Non-goals (explicitly out)
Social/leaderboards, avatars/video, multi-language learning, exam-score prediction (IELTS/TOEFL), "native-like accent" scoring. *(Accounts, a deployed backend, an Android app and paid-provider integrations moved into scope as phase PL by D-14, 2026-12-06.)*

## 6. Honest positioning
We will **not** beat commercial apps on voice latency, model intelligence, content breadth, or polish. We win on: **depth of personalisation, transparent mastery, data ownership, zero cost, and offline use.** See doc 02 (market) and doc 03 (feasibility limits).
