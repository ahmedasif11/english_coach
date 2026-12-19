# 07 — High-Level Design (System Architecture)

> **Status:** Draft v0.1 — awaiting owner approval (stack = decision D-01). Phase 0 may revise provider choices, not boundaries. §9 adds the PL `hosted` profile (D-14, ADR-016…019); §1–8 describe `local-offline`. §10 + flows C/D: P2 design, approved for implementation 2026-12-10 (T-066…T-081). ADR-024 accepted (temp audio, task T-076). ADR-023 postponed (no Gemini). §11: P4 design (T-085, ADR-026…028); approved for code 2026-12-11 (gate 2). T-088 implements the Learner writes.
> **Summary:** A single-machine **local web application**: browser UI ⇄ FastAPI backend (one process, asyncio) ⇄ Ollama + local speech models, with PostgreSQL on loopback (D-18) as the single source of truth. A **Learner Model** module owns all state; AI components sit behind provider interfaces; heavy models are managed by a **ModelManager** under a RAM budget; slow analysis runs as background **jobs**.

## 1. Architecture drivers
Offline & free (NFR-001/002) · CPU-only with ~7 GB (NFR-005) · seconds-level latency (NFR-004) · precision-first analysis (NFR-007) · one developer using Cursor (small, boundary-clear modules) · swap-able AI components (NFR-010/013).

## 2. Context diagram
```mermaid
flowchart LR
  U[Owner + headphones/mic] <--> B[Browser UI\nNext.js static export, AudioWorklet]
  B <-- "REST + WebSocket (127.0.0.1)" --> S
  subgraph Local machine
    S[FastAPI app server]
    S --> OL[Ollama\nLLM]
    S --> W[Speech workers\nASR / VAD / TTS / GEC / phonemes]
    S --> DB[(PostgreSQL + tsvector)]
    S --> FS[(Audio files)]
    S --> C[Content library\nYAML concept cards]
  end
```

## 3. Logical components
```mermaid
flowchart TB
  UI[UI] --> API[API layer: REST + WS]
  API --> VL[Voice Loop]
  API --> CE[Conversation Engine]
  API --> PE[Practice Engine]
  API --> PL[Planner]
  API --> RV[Review Builder]
  VL --> PR[(Providers: ASR · TTS · VAD)]
  CE --> LLM[(LLM provider)]
  PE --> LLM
  PE --> CL[Content Library]
  AN[Analysis Pipeline\nbackground jobs] --> PR2[(ASR-B · GEC · Pron · LLM)]
  AN --> LM
  CE --> LM[Learner Model\nevidence · mastery · profile memory]
  PE --> LM
  PL --> LM
  RV --> LM
  JOBS[Job runner] --> AN
  MM[ModelManager\nRAM budget · lazy load] --- PR
  MM --- PR2
  LM --> DB[(PostgreSQL)]
```
| Module | Responsibility | Never does |
|---|---|---|
| **Voice Loop** | Mic frames → VAD → ASR-A → emits turn text; TTS stream out; turn state machine; latency metrics | Decide pedagogy |
| **Conversation Engine** | Build Coach Brief + prompt, stream LLM reply, sentence chunking, session plan (probe/stretch targets) | Write to mastery state |
| **Analysis Pipeline** | Post-turn/-session stages: ASR-B, divergence, GEC, LLM classify, fluency metrics, (P3) pronunciation → **observations** | Run during live turn (RAM) |
| **Learner Model** | Sole writer of observations/mastery/profile facts; computes states per doc 05; evidence drill-down queries | Call LLMs |
| **Planner** | Deterministic Today plan from Learner Model | Call LLMs |
| **Practice Engine** | Run concept flow stages, select/generate/validate items, feedback ladder, adaptation | Mark Mastered directly |
| **Review Builder** | Aggregate observations → prioritised focus points + LLM prose (facts-constrained) | Invent findings |
| **Content Library** | Load/validate concept cards, taxonomy, scenarios, prompts (versioned files) | Mutate at runtime |
| **ModelManager** | Registry, checksum, licence, load/unload, memory budget, health | — |
| **Job runner** | Postgres-backed queue, retry, resume after restart | — |
| **Storage** | SQLAlchemy models, migrations, audio file store, export/delete | — |

## 4. Key runtime flows
**A. Conversation turn (live)** — see doc 08 §2 for timings.
`UI audio → WS → VAD endpoint → ASR-A → persist turn (+audio) → Brief+history → LLM stream → sentence chunker → TTS → WS audio → UI`. Nothing else runs concurrently except lightweight writes. **P2 (ADR-025):** after ASR-A, code writes `turn.text_live` (cleaned) beside raw `text_display`; history and the caption use `text_live`; a repeat filter sits between the chunker and TTS; an occasional probe nudge is appended to the learner message (doc 08 §2.2). Under ADR-024 (accepted) the WAV is a temp file, deleted when the analysis job ends. The running app still stores it until that task is built.
**B. Post-session analysis (background)** — `session.end → job(analyze_session)` → unload TTS/ASR-A/LLM-chat → ASR-B per turn → divergence candidates → GEC → LLM classify/explain (JSON schema) → fluency metrics → create observations (`suspected`/`confirmed`) → Learner Model recompute → Review Builder → `review.ready` event. **P2:** inputs are raw `text_display` + `text_verbatim`, never `text_live`. Stage 10 also writes detector `correct_use` observations and refines coarse concepts (doc 08 §4.2); then `recompute` (mastery fold) and the planner refresh. Under ADR-024 the job end deletes the session's temp audio.
**C. Practice run (P2)** — Review "Practise this" / Today item → `POST /api/v1/practice/runs` (session mode `practice`) → optional one `analysis_llm` propose at create (ADR-034, ≤8 s `[E]`) → stage machine `diagnose → teach → noticing → controlled → guided → transfer → verdict` (doc 10 §11.1) → each item: personal-error, generated, or curated after G1–G5 → answer: choice/text, typed speak, or a recorded clip (HTTP upload → ASR-A + ASR-B, temp audio deleted after scoring) → deterministic evaluator → feedback ladder from card templates → `attempt` row → one observation per item via Learner Model (context `exercise`, S3/S2/S1) → run end → `recompute` → verdict "Improving"/"Needs more" (never Mastered) → planner refresh. No LLM on submit.
**D. Delayed probe (P2)** — `recompute` sets `next_probe_due` = last teach/practice + 48 h (then 7→14→30→60 d once Mastered) → planner shows a "Talk" item whose reason names the due check → Conversation Engine puts the concept in the session's ≤2 probe targets → ≤2 hidden topic-only nudges (ADR-025) recorded in `plan_json.nudges` → analysis tags the next learner turn S0 `delayed_probe` (due) or S1 (not due) (doc 05 §3) → Learner Model → fold criterion (d).

## 5. Technology stack (provisional)
| Layer | Choice | Reason |
|---|---|---|
| UI | Next.js (App Router) + React + TypeScript, static export served by FastAPI, minimal CSS (Tailwind optional) — D-11, ADR-014 | Browser provides mic, AEC, playback, visualisation; owner choice; static export keeps one backend process and offline runtime |
| Audio in browser | `getUserMedia` (echoCancellation on), AudioWorklet → PCM16 16 kHz frames over WS | No native install |
| Backend | Python 3.12 (uv), FastAPI, asyncio, Pydantic v2 | ML ecosystem; typed schemas |
| Concurrency | asyncio + subprocess workers for heavy ML (isolate crashes/RAM) | Simple; no Redis/Celery |
| LLM | Ollama HTTP API (`/api/chat`, JSON-schema `format`, `think:false`) | Owner preference |
| DB | PostgreSQL 16 (Docker on loopback) via SQLAlchemy 2 + Alembic, psycopg 3 | Local, transactional, loopback-only (D-18) |
| Content | YAML/JSON in repo (`content/`) validated by Pydantic | Reviewable, versioned |
| Packaging | `scripts/bootstrap` (uv + Ollama pulls + model fetch + checksum) | NFR-011 |
| Alternatives rejected | Electron/Tauri (extra weight; wrap later if wanted) · Pipecat/LiveKit (framework overhead; DIY loop is ~400 lines and we need custom turn/analysis hooks) · Postgres/Redis/vector DB (unnecessary) · cloud anything |

## 6. Deployment & process model
One command `scripts/run` starts: Ollama (system service, already running) · FastAPI (uvicorn, 127.0.0.1:8765) · serves built UI. Worker subprocesses are spawned by ModelManager on demand. PostgreSQL (`english-coach-pg` on `127.0.0.1:5433`, D-18) holds learner state; data dir `~/.local/share/english_coach/` (audio, logs, exports); models dir `~/.local/share/english_coach/models/` (never in repo).

**As built (T-031, 2026-11-19):** `scripts/bootstrap` is still the only non-loopback network entry. After the LLM pulls it fetches Kokoro, Parakeet, Silero, and wav2vec2 ASR-B (`spikes/out/models/`) and runs `pnpm install --frozen-lockfile && pnpm build`. `scripts/run` checks `uv`, loopback Ollama, and `frontend/out/index.html`, starts `english-coach-pg` when Docker is available, then `uv run --group speech --group pron python -m backend.main` (the `websockets` package is a runtime dependency; without it Uvicorn answers the Talk upgrade with 404; without the `pron` group the ASR-B worker cannot import torch). Bootstrap runs `uv sync --group speech --group pron` so that install is not a runtime download. `--check` stops after those checks. SHA-256 of model files is not recorded yet.

## 7. Cross-cutting
- **Config:** `config/*.yaml` (mastery thresholds, model budgets, prompts versions) loaded at start; changes logged to DECISIONS.
- **Observability (local only):** structured logs; per-turn latency timeline; model RSS; shown in a hidden debug panel; no telemetry.
- **Error handling:** every provider call has timeout + typed error; UI degrades to text-only; analysis stages are idempotent and resumable.
- **Versioning:** DB migrations; prompt/content versions stored on observations/reviews for reproducibility.
- **Extensibility seams:** provider Protocols (ASR, TTS, LLM, GEC, Pronunciation, VAD); `ModelManager` registry; new domains add concept YAML + detectors + exercise types, not core changes.

## 8. Architectural decisions (see DECISIONS.md)
ADR-001 local web app · ADR-002 Learner Model single writer · ADR-003 dual-pass ASR · ADR-004 LLM proposes/code disposes · ADR-005 sequential model loading · ADR-006 rule+Beta mastery (no BKT yet) · ADR-007 curated content library · ADR-008 SQLite only · ADR-009 Python 3.12 via uv.

## 9. Platform phase PL — `hosted` profile (D-14)
`local-offline` keeps §2–6 unchanged. `hosted` changes the deployment shape, not the module boundaries:
```
web app (static, own host) ─┐                         ┌─ local pool: Ollama / Parakeet / Kokoro / Silero / wav2vec2 (ADR-005 budget)
Flutter Android app ────────┼─ HTTPS/WSS ─ API (stateless, /api/v1, /ws/v1) ─┤
                            │        │                └─ remote clients: Gemini / Claude / … (limits, retry, breaker)
                            │        └─ job queue ─ worker process (analysis) ─ same provider layer
                            └─ auth (D-17)      DB: Postgres (D-16) · audio: object storage
```

| Concern | `local-offline` | `hosted` | Source |
|---|---|---|---|
| Providers | local only | per role, local or API, config only | ADR-016 |
| Clients | web UI served by FastAPI, token in HTML | web + Flutter on generated v1 clients; UI deployed separately | ADR-017 |
| Users | one auto-created user | accounts; every query scoped by `user_id` | ADR-018, D-17 |
| Processes | API + worker may share one process | API replicas + separate worker; migrations as deploy step | ADR-019 |
| Storage | Postgres on loopback + files in data dir | Postgres + object storage | D-16, D-18 |
| Network | loopback only (offline guard) | TLS in; egress allow-list from configured providers | D-14, doc 11 §6 |
| Hosting | `scripts/run` | containers (D-15) | D-15 |

**As built (T-050, 2026-12-07):** `local-offline` still starts the job loop inside the API (`ENGLISH_COACH_EMBED_WORKER` defaults true) and still migrates on start. `hosted` does not migrate on start. `python -m backend.migrate` applies Alembic head. `python -m backend.worker` runs the job loop and exits 1 with `migrations` on stderr when the schema is behind. `GET /api/health/ready` is open and returns 503 until the schema is at head. One live socket per user, held with Postgres advisory lock class `8401`.
**As built (T-052, 2026-12-07):** the Next.js app calls `/api/v1` and `/ws/v1`. `local-offline` still serves the static export and injects the launch token. `hosted` does not serve HTML. A hosted web build sets `NEXT_PUBLIC_API_BASE` and uses bearer tokens (refresh in `sessionStorage`).
**As built (T-107, 2026-12-17):** Google Sign-In is wired (D-21). Clients post `{id_token}` to `/api/v1/auth/google`. GIS loads only when `NEXT_PUBLIC_GOOGLE_CLIENT_ID` is set. Flutter uses `google_sign_in` and `GOOGLE_SERVER_CLIENT_ID`. The API checks HMAC (tests) then RS256 JWKS.
**As built (T-106, 2026-12-17):** Flutter Android keeps the refresh token in the OS keystore (`flutter_secure_storage`, key `coach.refresh`) and restores the console on cold start via `POST /auth/refresh` (D-20). Web `sessionStorage` is unchanged.
**As built (T-053, 2026-12-07):** `deploy/compose.yaml` (project `english-coach-hosted`) runs one app image, Postgres on `127.0.0.1:5434`, MinIO on `127.0.0.1:9000`, and Caddy on `https://127.0.0.1:8443` with `tls internal`. API, worker, migrate, and Caddy use host networking so the database URL stays loopback. `scripts/compose_smoke` migrates, then requires HTTP 200 from `/api/v1/health` (`profile` `hosted`) and `/api/v1/health/ready` on both ports. The dev container `english-coach-pg` stays on 5433. No speech weights in the image. Official `minio/minio` could not be pulled here; the stack uses `bitnamilegacy/minio:2024.11.7`.
**As built (T-051, 2026-12-07):** hosted object storage is optional. With `ENGLISH_COACH_BLOB_ENDPOINT`, bucket, and keys set, HTTP turn uploads go to a path-style S3 bucket and playback returns a 120 s presigned GET. Without that endpoint, hosted still stores files and signs the app `/file` URL. `local-offline` always uses files. WebSocket audio, retention, and export still read and delete files in the data dir.

Invariants kept in both: Learner Model is the single writer (ADR-002); LLM proposes, code disposes (ADR-004); routes and engines talk to roles, never to a vendor SDK.

## 10. Phase P2 — Teach & Master (design 2026-12-10, approved for implementation)
Demo path, in order: Talk (ADR-025 reply rules) → Review (quoted text, ≤3 focus, dispute; no playback under ADR-024) → "Practise this" (flow C) → Today (≤3 items, one evidence-cited reason each) + Progress (Unassessed / Needs practice / Improving / Mastered).
| Module | P2 job | Never does |
|---|---|---|
| Practice Engine (`practice/`) | stage machine, item selection, guards check at load, one `analysis_llm` propose at `create_run` (ADR-034), deterministic evaluator, ladder text from card | call an LLM on submit or GET next; write observations itself (calls Learner Model) |
| Learner Model (`learner/`) | `record_attempt_outcome`, detector `correct_use`, `recompute` (fold), `evidence`, `due_probes` | call engines or LLMs |
| Planner (`planner/`) | Today plan from mastery + due probes + recent activity; persist `recommendation` rows | call an LLM; change state |
| Content Library | ≥ 8 grammar cards (`content/concepts/cards/*.yaml`, `reviewed_by_owner: false` until the owner reviews), curated items, refinement rules | mutate at runtime |
| Conversation Engine | probe targets from planner, nudge schedule, repeat filter, `text_live` | write state |
**Model/RAM per surface `[E]`:** Talk unchanged (peak 5.5 GB `[M]` P0). Practice: one `analysis_llm` propose at create then LRU-evict before ASR-B; ASR-A 1240 + ASR-B 1300 = 2540 MB, no TTS, no VAD (clips uploaded). Idle Ollama evicted before ASR-B (ADR-019 ceiling 6500).
**Hosted Gemini (ADR-023, postponed 2026-12-10):** do not add a `gemini` provider. The sketch stays for a later decision. `analysis_llm` stays the gated local model.

## 11. Phase P4 — Vocabulary, scenarios, timed talk (design 2026-12-11, T-085; approved for code 2026-12-11, gate 2)
No better-way stage (S8 fail, ADR-028). Live Talk RAM is unchanged (peak 5.5 GB `[M]`). Stage 8 adds simplemma (~50 MB `[S]`) inside the analysis worker only (ADR-026).
| Module | P4 job | Never does |
|---|---|---|
| Analysis stage 8 | Gap cues and above-level lemmas → lexicon candidates; timed-talk markers from cue lists | Call an LLM for vocabulary or markers; import simplemma outside the worker |
| Learner Model | Writes lexicon rows, FSRS state, qualifying uses, scenario results, timed-talk rows, weekly facts | Treat a lexicon event as an observation or as §6 Mastered |
| Conversation Engine | One `SCENARIO:` brief line, or a timed-talk template close | Put the scenario id in the `scenario` column; end a timed talk on 2 s of silence |
| Planner | A due kept lemma is a Today item (`activity: lexicon`, need 0.6 `[E]`) | Schedule a proposed or skipped lemma |
| Review Builder | ≤5 lexicon candidates, scenario goals, marker quotes, retell delta | Show a rewrite suggestion |
**Flow B addition:** after fluency, stage 8 proposes candidates and (timed talk only) markers. Stage 10 asks the Learner Model to store them. Stage 11 publishes Review, then may fill scenario goals only when the job is under 570 s `[E]` (ADR-028). **Flow E (timed talk):** mic stays open across silences until the learner ends or `target_s` elapses → template close → the same analysis job. **Flow F (weekly):** `GET` builds facts from stored counts; the analysis job does not. **Flow G (guided talk, ADR-035):** same as conversation, plus one live Stage A corrector + TTS template before the partner reply; analysis job unchanged.
