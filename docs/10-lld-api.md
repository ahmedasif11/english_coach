# 10 — Low-Level Design: Modules, Interfaces & API

> **Status:** Draft v0.1. **Detail level:** P1 interfaces specified fully; P2+ marked *outline* and are detailed (via `coach-architecture` skill) at the start of their phase to avoid speculative design.
> **PL (2026-12-07):** §10 is the v1 contract (ADR-016/017). The web client uses it (T-052). §5–6 stay the unversioned P1 contract.
> **P2 (2026-12-10, approved for implementation):** §3.1 fold, §4 planner, §11 practice/plan/progress routes. Tasks T-066…T-081. Stage 10b `practise` / `personal_item` as built (T-073). ADR-024 temp audio is accepted (T-076). Web and Flutter spoken practice record a mic WAV (T-100, T-101). The Gemini sketch in §10 is postponed (ADR-023); do not build it. **2026-12-19:** D-24 typed speak submit; D-25/ADR-034 generated items (T-120…T-123).
> **P4 (2026-12-11, T-085; gate 2 approved 2026-12-11):** §12 is the implementation source. T-088 implements §12.1. T-091 and T-092 implement §12.2 (2026-12-13). T-094 implements §12.3. T-095 implements §12.4. T-096 implements §12.5 (template prose; LLM hook is not called in production). T-097 and T-098 implement §12.6. No better-way route (ADR-028). **§12.8 guided talk (T-124, T-125).**
> **Summary:** Repo layout, provider Protocols, Learner Model API (single writer), mastery fold algorithm, REST/WebSocket contract, config files, error model.

## 1. Repository layout (created in P0/P1)
```
backend/
  main.py                 # FastAPI app factory, lifespan (init DB, ModelManager, job runner)
  api/{rest.py,ws.py,schemas.py}
  core/{config.py,logging.py,errors.py,clock.py}
  storage/{db.py,models.py,audio_store.py,migrations/}
  providers/{base.py,asr_*.py,tts_*.py,llm_ollama.py,gec_*.py,vad_silero.py,pron_*.py}
  models_mgr/{manager.py,registry.py,workers/}
  voice/{loop.py,turn_policy.py,chunker.py}
  conversation/{engine.py,brief.py,plan.py}
  analysis/{pipeline.py,stages/*.py,fluency.py,taxonomy.py}
  learner/{service.py,mastery.py,evidence.py,profile.py}      # ONLY writer of observation/mastery
  planner/{planner.py}
  practice/{engine.py,stages.py,items.py,evaluator.py}        # P2
  review/{builder.py,prioritise.py}
  jobs/{runner.py}
backend/tests/{unit,integration,e2e}
frontend/src/{app,components,audio,api,state}        # Next.js App Router, static export (ADR-014)
content/{concepts/,taxonomy.yaml,prompts/,scenarios/,exercises/}
config/{mastery.yaml,models.yaml,app.yaml}
evals/  scripts/  spikes/  docs/
```
Dependency rule: `api → engines → learner/providers/storage`; **engines never import each other's internals** (only via service interfaces); `learner` imports nothing from engines.

**As built (T-023, 2026-11-13):** `analysis/{divergence,audio_pcm,pipeline}.py` plus `jobs/analyze.py` `build_analyze_handler`. Divergence filter is a port of `spikes/s2_metrics.classify_divergence_candidate` (app code does not import `spikes`). `ModelManager` exposes module-level `transcribe(handle, pcm, sr)`. Stage 2 is the only writer of `turn.text_verbatim`; it does not write observations.

**As built (T-020, 2026-11-13):** `voice/{events,turn_policy,persist,loop}.py`; `chunker.py` belongs to T-022. `VoiceLoop` does not know about the transport. It has `start/on_audio/on_ptt/on_mode/on_text/close`, an injected `emit` (§6 `state`/`asr`/`error`, final captions only) and an injected `reply(LearnerTurn)` (T-022). It holds `vad` + `asr_a` handles for the session and never switches profile. Learner turn order: write WAV + `turn` row → ASR-A → update `text_display`/`words_json`/`asr_info_json`/`latency_json` → reply. ASR failure keeps the row and the audio and skips reply. Error codes: `BAD_FRAME`, `BAD_TEXT`, `ASR_FAILED`, `REPLY_FAILED`, `TURN_FAILED`. Config: `config/app.yaml` `turn_policy`.

## 2. Provider interfaces (`providers/base.py`)
```python
class ASRProvider(Protocol):
    name: str
    async def transcribe(self, pcm16: bytes, sr: int = 16000, *, hints: list[str] | None = None) -> Transcript: ...
@dataclass class Word: text: str; start_ms: int; end_ms: int; conf: float
@dataclass class Transcript: text: str; words: list[Word]; avg_conf: float; model: str; verbatim: bool

class TTSProvider(Protocol):
    async def synthesize(self, text: str, *, voice: str, speed: float = 1.0) -> AsyncIterator[bytes]: ...  # PCM16 chunks

class LLMProvider(Protocol):
    async def chat(self, messages: list[Msg], *, schema: dict | None = None, stream: bool = False,
                   options: LLMOptions) -> str | AsyncIterator[str]: ...   # think=False always
    async def prewarm(self, messages: list[Msg]) -> None: ...

class GECProvider(Protocol):
    def detect(self, sentence: str) -> list[Edit]: ...    # Edit(start,end,replacement,type,score)

class VADProvider(Protocol):
    def feed(self, frame: bytes) -> VADEvent | None: ...  # speech_start / speech_end

class PronunciationProvider(Protocol):                       # P3
    async def assess(self, pcm16: bytes, *, expected_text: str | None) -> PronResult: ...
```
All providers: async-safe, typed errors (`ProviderTimeout`, `ProviderUnavailable`), time-boxed, no network except Ollama on `127.0.0.1`.

**As built (T-015, 2026-11-11):** `GECProvider` not implemented (grammar = LLM rewrite + code diff, T-024); `PronunciationProvider` omitted (D-13). `Word.conf`/`Transcript.avg_conf` are real model scores (sherpa `ys_log_probs`; wav2vec2 CTC posteriors) and **NaN** when an engine gives none — never constants. Kokoro chunks are 24 kHz PCM16. `VADEvent.speech_start` is deferred until `min_segment_ms`, so every start has exactly one end; `VADProvider.reset()` (T-020) clears segment state between turns. **T-043:** each `acquire("vad")` is its own instance, so two streams do not share segment state. VAD timings live in `config/models.yaml` `vad:`. Heavy deps import lazily; missing deps/models → `ProviderUnavailable` (`PROVIDER_UNAVAILABLE`, 503).

## 3. Learner Model service (`learner/service.py`) — single writer
```python
class LearnerService:
    def add_observations(self, obs: list[NewObservation]) -> list[int]: ...   # validates concept, thresholds
    def promote_or_demote(self) -> None: ...                                  # recurrence promotion (doc 05 §3.1)
    def dispute(self, observation_id: int, reason: DisputeReason, note: str|None) -> None: ...
    def recompute(self, concept_ids: list[str] | None = None) -> list[MasteryChange]: ...
    def mastery_map(self) -> list[ConceptState]: ...
    def evidence(self, concept_id: str, limit: int = 50) -> EvidenceBundle: ...   # quotes, counts, dates, why-state
    def categories_in_session(self, session_id: int) -> list[CategoryStat]: ...
    def due_probes(self, now) -> list[ProbeDue]: ...
    def profile_facts(self) -> list[Fact]: ...  # + add/edit/delete
```
**As built (T-019, 2026-11-13):** `backend/learner/` implements `add_observations` (all-or-nothing; unknown concept / bad enum / confidence ∉ [0,1] / `confirmed` without `detail.confirmed_by` / `disputed` on insert → 422 `LEARNER_VALIDATION`; default weight from doc 05 §3), `dispute` (dispute row + status `disputed` + `detail_json.history` entry; 409 if already disputed/rejected) and profile facts (`list_facts`/`add_fact`/`update_fact`/`delete_fact`; delete = tombstone `deleted=1`, `value=NULL`). Concept mirror: P1 seed `content/concepts/index.yaml` (30 IDs, gram/vocab/flu, `level` null) upserted at startup, never deleted. Single writer enforced by a static test. Not yet: mastery/evidence/probes (P2). **T-025 adds** `insert_gec_findings(...)` (builds `NewObservation`s from stage-6 findings, calls `add_observations`), read-only `session_observation_ids(session_id, detector)` and `promote_or_demote(session_id) → PromotionResult{promoted_ids}` (promotion only; demotion is a no-op in P1). `GET /audio/{turn_id}` is built: learner turns only, WAV via `FileResponse` (Range → 206), path must resolve inside `data_dir/audio`, else 404.
**P2 additions (design 2026-12-10):** `record_item_outcome(run_id, item, final_rung, outcome, scaffold, card_version, quote)` → one observation (doc 05 §5 mapping) · `insert_detector_uses(session_id, uses)` (stage 10, §4.2 of doc 08) · `recompute(user_id, concept_ids)` writes `mastery_state` + `mastery_history` · `mastery_map(user_id)` · `evidence(user_id, concept_id)` · `due_probes(user_id, now)`. All user-scoped; Practice Engine and analysis call these, never the tables.
**As built (T-069, 2026-12-10):** migration **009** adds P2 tables + `concept.card_path`. `backend/learner/evidence.py` loads confirmed observations and persists fold output. `LearnerService` implements `rebuild_mastery`, `recompute`, `mastery_map`, `evidence`, `due_probes`, `record_item_outcome`, `insert_detector_uses`; all call `fold_mastery` on recompute. Single-writer static test covers P2 ORM types. Unit tests: user-scoped mastery map, rung→observation mapping, rebuild after 009 down/up.
**As built (T-126, 2026-12-19):** `analysis/persist.py` stage 10 calls `recompute(user_id, session concept_ids)` after GEC + `correct_use` writes (idempotent path included); payload includes `mastery_changes`. `jobs/analyze.py` optional `AnalyzeDeps.planner` → `mark_stale` after stage 10. `analysis/vocab.py` uses `learner_level_for_user` with B1 selection fallback when level fields are unset.
### 3.1 Mastery fold (`learner/mastery.py`) — pure function
```
inputs: obs(user, concept, status=confirmed, ts asc), concept(level, card_version, reviewed_by_owner),
        prev_state, learner_level, cfg(config/mastery.yaml), now
counts(o) ← not card_derived(o) or (concept.reviewed_by_owner and o.detail.card_version == concept.card_version)
            # card_derived = context 'exercise' or detector 'card.*' (doc 05 §13 clarification)
obs ← [o for o in obs if counts(o)]
α,β ← prior(concept.level vs learner_level, pseudo=2)
for o in obs:  w ← cfg.weights[o.context][o.scaffold] * rung_factor(o) * 0.5**((now-o.ts)/half_life)
   rung_factor = 0.6 if o.detail.ladder_rung == 2 else 1.0           # doc 05 §5 clarification
   success if o.kind == correct_use; failure if o.kind in {error, avoidance}; self_repair/gap ignored in P2
   α += w if success else 0; β += w if failure else 0
n_eff ← (α+β) − prior_pseudo; p_mean ← α/(α+β); p_low ← beta.ppf(0.10, α, β)
indep ← [o for o in obs if o.scaffold in (S0,S1)]                    # un-decayed
(a) p_mean ≥ 0.90 and p_low ≥ 0.80
(b) len(indep) ≥ 6 and count(S0 in indep) ≥ 3
(c) successes in indep: ≥3 distinct UTC days, ≥3 distinct sessions, last−first ≥ 7 d
(d) ∃ o: context=delayed_probe, scaffold=S0, kind=correct_use, o.ts ≥ anchor(o) + 48 h
    anchor(o) = latest exercise observation of this concept before o (last_taught_at), else first S0 success
(e) last 3 of indep are correct_use
state ← unassessed if n_eff<3 · needs_practice if p_mean<0.65 · mastered if a∧b∧c∧d∧e · else improving
if prev_state=mastered and ≥2 errors in last 5 indep: state ← improving, regressed ← 1
next_probe_due ← anchor_now + 48 h if not d-since-anchor; if mastered: last pass + [7,14,30,60] d ± 1 d (hash jitter) [E]
return MasteryState(..., criteria_json={a..e with numbers})   # deterministic; no I/O
```
Numbers are D-09 / doc 05 §6 via `config/mastery.yaml`; nothing retuned. Exercises are never S0, so (b) and (d) cannot be met from Practice alone (AC-6). Anchor "else first S0 success" for never-taught concepts is a design interpretation of §6 (d) (owner may veto).
Unit tests: monotonic sanity, AC-6 property (any sequence of `exercise` observations never > Improving), regression, decay, config changes, unreviewed-card exclusion, rung-2 factor, anchor rule.

## 4. Planner (`planner/planner.py`) — pure + DB read
`plan(user_id, now, minutes) -> list[PlanItem(activity, concept_id, reason, est_min)]` per doc 05 §11. Reason strings are templated from evidence numbers (no LLM).
**P2 detail (design 2026-12-10; numbers `[E]` in `config/app.yaml` `planner:`, doc 05 §11 terms):**
- Candidates: one `practice` item per concept that has a card; one `conversation` item (its probe targets = the ≤ 2 highest-need due/weak concepts).
- `need` = doc 05 §11 map. `evidence_confidence` = min(1, confirmed observations in the last 30 days / 3) `[E]` → concepts with no confirmed evidence score 0 (cold start, doc 05 §12). `due` = 1.5 when the concept's probe is due, else 1.0 `[E]`; a due probe raises the `conversation` item, not a practice item. `variety` = 0.3 if the concept was practised today or yesterday, else 1.0 `[E]`. Conversation base score 0.5 `[E]`; fewer than 3 analyzed conversations → conversation is ranked first.
- Budget: practice 12 min, conversation 10 min `[E]`; sum ≤ `profile.available_min_per_day` (null → 20 `[E]`); always ≥ 1 item; ≤ 3 items.
- Reason: exactly one cited fact: need-driven → newest confirmed error (`quote`, date, count over the last 3 sessions); probe-driven → "Check on {title} is due (practised {date})". Stored in `recommendation.reason_json`.
- Lifecycle: `GET /plan/today` builds rows for `plan_date` (UTC date `[E]`) when none are open; analysis done, practice run end, accept and skip mark the plan stale → rebuild keeps `done`/`skipped` rows and refills the rest. Skip excludes that concept for the day and is logged. Accept on practice → client starts a run with `recommendation_id`; run end marks it `done`.

## 5. REST API (JSON; all under `/api`, loopback only)
| Method & path | Purpose | Phase |
|---|---|---|
| `GET /health` | `profile`, `providers` per role, models, jobs (no `offline`) | P1 |
| `GET /models` / `POST /models/{role}/warm` | registry/health; manual warm | P1 |
| `GET/PUT /profile` ; `GET/POST/PATCH/DELETE /profile/facts` | coaching profile & personal memory | P1 |
| `GET/PATCH /me` ; `POST /auth/password` | account identity (email, auth_kind; password change) | PL |
| `POST /sessions` `{mode, scenario?, concept_id?, replace_active?}` → `{id, ws_url}` | start; 409 `SESSION_ACTIVE` extras; `replace_active=abandon` then create | P1 |
| `POST /sessions/{id}/end` | Finish → enqueue analysis | P1 |
| `POST /sessions/{id}/abandon` | discard: session `ended`, no job; practice run `abandoned` | PL |
| `GET /sessions` `GET /sessions/{id}` `DELETE /sessions/{id}` | history | P1 |
| `GET /sessions/{id}/review` | 404 until ready; includes `status` (`analyzing`) | P1 |
| `POST /observations/{id}/dispute` `{reason, note?}` | dispute | P1 |
| `GET /audio/{turn_id}` | learner audio (Range supported) | P1 |
| `GET /jobs/{id}` | analysis progress | P1 |
| `GET /learner/mastery` `GET /learner/concepts/{id}` `GET /learner/metrics?range=` | progress/evidence | P2 — `/api/v1` only (§11.5) |
| `GET /plan/today` `POST /plan/items/{id}/{accept\|skip}` | planner | P2 — `/api/v1` only (§11.5) |
| `GET /practice/concepts/{id}/card` `POST /practice/runs` `GET /practice/runs/{id}/next` `POST /practice/runs/{id}/attempts` | practice | P2 — `/api/v1` only (§11.5) |
| `GET /export` `DELETE /data` (typed confirm) | data ownership | P1 |
Errors: `{ "error": {"code": "MODEL_UNAVAILABLE", "message": "...", "retryable": true } }`; HTTP 4xx/5xx mapped from `core.errors`.

**As built (T-018, 2026-11-13):** every `/api` request passes Host (loopback names, no port or the configured port) → 403 `FORBIDDEN_HOST`; `Origin` if present must be `http://127.0.0.1|localhost:{port}` → 403 `FORBIDDEN_ORIGIN`; header `X-Coach-Token` = per-launch `secrets.token_urlsafe(32)` → 401 `UNAUTHORIZED` (`GET /health` exempt; token delivered to the UI in T-026). `/health` adds `models` (ModelManager.health) and `jobs {queued, running: job id|null}`. Sessions: modes `conversation|baseline` (practice = P2); end only from `active` (else 409) → `analyzing` + job; responses never include plan/brief/metrics JSON. Review not ready → 404 `REVIEW_NOT_READY` with top-level `status`. `/profile/facts` (GET list, POST 201, PATCH partial, DELETE 204) + `POST /observations/{id}/dispute` → 200 `{observation_id, dispute_id, status}` added in T-019; **T-035:** `GET /export` → zip at `exports/english_coach_export_<ts>.zip` (older ones removed) with `data.json` (`english_coach.export.v1`; profile, live facts only, sessions with turns/observations/disputes/review) + `audio/<sid>/…`; `DELETE /sessions/{id}` → 204 (409 active, live WS, or queued/running analyze job; stuck `analyzing` deletable), one transaction removing observations/disputes (Learner), its analyze job rows, session (turn/review cascade), then audio dir; `DELETE /data` (`{"confirm":"DELETE"}`) → 204 (409 live WS): stop runner, wipe personal tables (concept/model_asset kept), VACUUM, clear audio + exports, fresh runner; `/models` not yet built (`/audio` added in T-025).

**As built (T-026, 2026-11-13):** FastAPI serves the Next.js export from `frontend_dir` (default `frontend/out`) on every GET path outside `/api` and `/ws` (`api/static_ui.py`, registered last). Same Host check as `/api` → 403. `.html` responses replace every `__COACH_TOKEN__` (meta tag + RSC inline payload) with the escaped per-launch token, `Cache-Control: no-store`, nosniff / no-referrer / `X-Frame-Options: DENY`; `/_next/static/*` immutable, other assets no-cache; traversal → 404; build missing → 503 page without token. UI client (`frontend/src/api/`): same-origin `/api/...`, `X-Coach-Token` on all but `GET /health`, error envelope → `ApiError{status,code,message,retryable}` (`HTTP_<n>`, `NETWORK` fallbacks), `wsProtocols(token)`; token read once from the meta tag and cached (RSC `.txt` payloads keep the placeholder). No CSP yet.
**As built (T-052, 2026-12-07):** the UI calls `/api/v1` using path constants from `clients/ts/api_v1.ts`. Talk opens `/ws/v1` and sends `hello` before `mode`. `local-offline` (empty `NEXT_PUBLIC_API_BASE`) still uses `X-Coach-Token` and FastAPI still injects it. `hosted` does not serve the export (`GET /` is 404). A build with `NEXT_PUBLIC_API_BASE` set sends `Authorization: Bearer` and keeps the refresh token in `sessionStorage` only.

**As built (T-027, 2026-11-19):** `/` is Setup/Health: offline badge from `health.offline`, model roles from `health.models.roles` (`loaded` vs registered), job queue line, mic test (getUserMedia + 3 s MediaRecorder playback; headphones notice). `/onboarding/` PUTs `l1`, `goals` (required) and optional accent, self level, minutes/day, interests via `putProfile`.

**As built (T-028, 2026-11-19):** `/talk/` starts `POST /sessions` mode `conversation`, streams 16 kHz PCM16, plays tagged TTS, and shows analysis progress. See doc 06 §3 screen 4.

**As built (T-115, ADR-033):** `POST /sessions` and `POST /practice/runs` without `replace_active` are 409 `SESSION_ACTIVE` with extras `{session_id, mode, concept_id?, run_id?, scenario_id?}`. Same-activity resume is client navigation. `replace_active: "abandon"` or `POST /sessions/{id}/abandon` sets the session `ended` with no analyze job and any open practice run `abandoned`. Web and Flutter: Continue previous / Start this instead. Copy does not say abandoned. One `active` row and one live WebSocket per user. Pytest rest+practice slice **40** `[M]`; frontend Talk/History/SessionActivePrompt in the 117-test run `[M]` 2026-12-18. No live browser pass.

**As built (T-029, 2026-11-19):** `/history/` lists sessions. `/review/?session=<id>&job=<id>` loads `GET /sessions/{id}/review` (polls while `REVIEW_NOT_READY`) and `GET /jobs/{id}` when `job` is present (`failed`/`cancelled` stops the poll). Dispute is `POST /observations/{id}/dispute`. Learner audio is `GET /audio/{turn_id}` with the token header, then an object URL. No new API.

**As built (T-030, 2026-11-19):** `/settings/` uses existing routes only: `GET /health` (role loaded flags), `GET/POST/PATCH/DELETE /profile/facts`, `GET /export` (token header, blob download), `DELETE /sessions/{id}`, `DELETE /data` with `{"confirm":"DELETE"}`. Voice, `audio_retention_days`, and the correction toggle are not writable from the UI.

**As built (T-042, 2026-12-07):** `GET /api/health` returns `profile` (`local-offline` | `hosted`) and `providers` (role → effective name: env override for the two LLM roles, else YAML `provider`). The `offline` field is gone. Setup badge: `local-offline` → "Offline ready"; `hosted` → "Hosted". `models.profile` stays the RAM profile (`live` / `analysis`).

## 6. WebSocket `/ws/session/{id}` (JSON text frames + binary audio)
**Client → server**
| Frame | Payload |
|---|---|
| binary | PCM16 mono 16 kHz, 20 ms frames |
| `{"t":"ptt","on":true|false}` | push-to-talk |
| `{"t":"mode","handsfree":bool}` | VAD vs PTT |
| `{"t":"text","text":"..."}` | typed input (fallback/testing) |
| `{"t":"end"}` | end session |
**Server → client**
| Frame | Payload |
|---|---|
| `{"t":"state","v":"listening|transcribing|thinking|speaking|idle"}` | state |
| `{"t":"asr","text":"…","final":bool,"turn":n}` | caption (learner) |
| `{"t":"coach","delta":"…","turn":n}` / `{"t":"coach_done","turn":n}` | caption stream |
| binary (tagged by preceding `{"t":"audio","turn":n,"sr":24000}`) | TTS PCM16 |
| `{"t":"metrics","turn":n,"asr_ms":..,"llm_first_ms":..,"tts_first_ms":..,"total_ms":..}` | latency |
| `{"t":"error","code":"…","message":"…"}` | recoverable errors |
| `{"t":"analysis","job":id,"progress":0-1}` | post-session progress |
Origin and Host validated on upgrade (DNS-rebinding defence). One active session per socket.

**As built (T-021, 2026-11-13; T-105, 2026-12-16):** Host/Origin are checked with the same rules as REST, **before** accept; failure → close 1008 (HTTP 403). Browsers can't set headers on a WebSocket, so the token is sent as a subprotocol: the client offers `["coach.v1", "coach.token.<token>"]` and the server accepts `coach.v1` only (the token is never echoed or logged). On `local-offline`, `<token>` is a 60 s WS ticket (signed-in user) or the per-launch API token (auto user). `hosted` accepts only the ticket. **One live socket per app** (shared VAD entry) → second socket gets `error SESSION_BUSY` + close 4409. Start errors → `error {code}` + close: NotFound 4404 · Conflict 4409 · ModelUnavailable 1013 · other 1011. Bad/oversized (>16 KiB) text frames → `error BAD_MESSAGE`, socket stays open. `{"t":"end"}` closes the voice loop, then runs the REST end path (→ `analyzing` + job), then sends `analysis` frames (0.5 s poll) until done (1.0, close 1000) or failed/cancelled (`ANALYSIS_FAILED`, 1011). Disconnecting without `end` leaves the session `active`.
**As built (T-050, 2026-12-07):** the live limit is one socket per user, including across API processes. A second socket for the same user is still `SESSION_BUSY` + close 4409. Two users may both be connected. The holder is a session-level advisory lock plus a `live_slot` row. `GET /api/health` stays up when migrations are behind; `GET /api/health/ready` (and `/api/v1/health/ready`) is open and returns 503 `{"ready": false, "reason": "migrations"}` until Alembic head.

**As built (T-022, 2026-11-13):** `turn` in `coach`/`coach_done`/`audio`/`metrics` is the **coach** row's idx (the `asr` frame carries the learner idx). A fresh session opens with a template greeting (coach idx 0: `coach` + `audio` + `coach_done` + `metrics`) before the first `state listening`; reconnects skip it. Per reply: `state thinking` → `coach` deltas → `audio` tag + binary pairs (≤48 000 bytes each, tag and binary sent under one lock, `state speaking` on the first piece) → `coach_done` → `metrics` → `state listening`. Metrics are ms since learner speech end: `asr_ms` (null for typed), `llm_first_ms` (first delta), `tts_first_ms` (first audio piece sent; the AC-1 number), `total_ms`. Errors: `LLM_FAILED` (no first delta within `first_token_timeout_s` twice, or stream failure), `TTS_FAILED` (captions continue). The server returns to `listening` as soon as audio is sent, so the client must hold capture until playback ends (T-028).

## 7. Configuration files
`config/models.yaml` (roles→provider, model name, quantisation, RSS estimate, budget_mb) · `config/mastery.yaml` (weights, half-life, thresholds, probe schedule; `config_version`) · `config/app.yaml` (ports, data dir, retention, VAD params, turn policy, feature flags).

**As built (T-038, 2026-12-07):** `app.yaml` `profile` is `local-offline` (default) or `hosted`. `ENGLISH_COACH_PROFILE` overrides it. Bind host must be loopback only when `profile` is `local-offline`; `hosted` may bind `0.0.0.0`. `ENGLISH_COACH_MODELS_CONFIG` overrides the `models.yaml` path. `database_url` stays loopback in both profiles.

**As built (T-039, 2026-12-07):** `models.yaml` `version: 2`. Shipped roles use `{provider, model, endpoint?, options?, est_rss_mb}`. `load_models_yaml()` in `backend/providers/models_config.py` is the only production reader. Effective values: `qwen3:4b-instruct`, `num_ctx` 4096, TTS voice `af_sarah`, grammar temperatures `[0.0, 0.5, 0.5]`. Grammar `keep_alive` still comes from `app.yaml` `conversation.keep_alive` (`30m`), not from a ModelManager token. Deployment `profile` stays in `app.yaml`. RAM `profiles` and `budgets_mb` unchanged. Provider construction is T-040.

## 8. Error & resilience model
`ProviderTimeout` → retry once → degrade (ASR-B skipped; TTS fallback to Piper; LLM fallback to smaller model; else text-only). Jobs: max 3 attempts, resumable stage checkpoints. Startup installs the socket guard (T-042): `local-offline` allows loopback only and raises `ConfigError` if a role endpoint or `ENGLISH_COACH_LLM_PROVIDER=openai` is non-loopback; `hosted` also allows hostnames from configured role endpoints (and the OpenAI base host only when that env is `openai`).

## 9. P2+ outline (to be detailed at phase start)
P2 is detailed in §11 (2026-12-10). P4 lexicon, scenarios, timed talk, and the weekly summary are §12 (2026-12-11). Still outline: LLM rubric schemas (doc 08 §5 steps 2–3) · Pronunciation provider + tips table. Item propose is ADR-034 (not outline).

## 10. Platform phase PL — interface sketches (ADR-016, ADR-017)
**Role config v2** (`config/models.yaml`):
```yaml
version: 2
profile: local-offline            # or hosted (D-14); env ENGLISH_COACH_PROFILE overrides
roles:
  conversation_llm: {provider: ollama, model: qwen3:4b-instruct, endpoint: http://127.0.0.1:11434, options: {num_ctx: 4096, keep_alive: 30m}}
  analysis_llm:     {provider: ollama, model: qwen3:4b-instruct, endpoint: http://127.0.0.1:11434}
  # hosted example: {provider: gemini, model: <id>, credentials_env: GEMINI_API_KEY, fallback: conversation_llm_local}
  asr_a: {provider: parakeet, model: sherpa-parakeet-tdt-0.6b-v2-int8}
  asr_b: {provider: wav2vec2_worker, model: wav2vec2-base-960h}
  tts_coach: {provider: kokoro, model: kokoro-82m-onnx, options: {voice: af_sarah}}
  vad: {provider: silero, placement: server}   # or client
```
**Provider registry:** `register(name, factory, capabilities)`; `factory(role_cfg, secrets) -> Provider`. `ProviderCapabilities` = streaming, structured_output, seed, prewarm, word_timestamps, word_confidence, verbatim, audio_in, audio_out, voices. `LLMOptions` = temperature, max_tokens, seed?, stop?, `extra: dict` (vendor-only keys such as `num_ctx`). `Usage` = input_tokens, output_tokens, cached_tokens, audio_seconds, characters.
**As built (T-044, 2026-12-07):** the first remote LLM is OpenAI Chat Completions on the existing httpx client (`openai`). `ENGLISH_COACH_LLM_PROVIDER` still wins when set; otherwise the role's `provider` is used. A YAML `openai` role takes model and endpoint from the role and the key from `credentials_env` or `OPENAI_API_KEY`. No vendor SDK. The `cloud` dependency group is empty. Tests use recorded responses only.

**API v1:** same resources as §5 under `/api/v1`, plus `GET /meta`, `POST /auth/*` (D-17), `GET/PATCH/DELETE /me`, `POST /auth/password`, `POST /sessions/{id}/turns` (multipart audio upload: wav/ogg-opus/m4a-aac, ≤ 30 s, decoded to 16 kHz WAV), `GET /audio/{turn_id}` → short-lived signed URL in `hosted`. Requests that create or end sessions accept `Idempotency-Key`. Responses carry absolute `ws_url`.
**Account (ADR-032, D-22):** `GET /me` → `{display_email, auth_kind, created_at}` (`auth_kind` is `password` when `password_hash` is set, else `google`). `PATCH /me` `{display_email, current_password}` only when `auth_kind=password`; normalises email like register; updates `auth_subject`; 409 duplicate; 409 `AUTH_KIND` for Google; 401 wrong current password (same message as login). `POST /auth/password` `{current_password, new_password}`. `local-offline`: GET/PATCH `/me` allowed; DELETE `/me` and `/me/*` remain 404. `PUT /profile` is coaching fields only (FR-001), including `display_name`.
**As built (T-050, 2026-12-07):** idempotency records are rows in `idempotency_record`, so a second process replays the same create/end. No TTL. Export does not include that table.

**WS v1 `/ws/v1/session/{id}`:** auth by short-lived ticket; first client frame `{"t":"hello","v":1,"audio_in":"pcm16_16k","audio_out":["pcm16_24k","opus"],"resume_after":<turn idx|null>}`; server answers `{"t":"hello_ok","audio_out":…,"session_state":…}`. Audio out = one binary message with a small header (turn, seq, codec) instead of the JSON + binary pair. Disconnect keeps the session `active`; reconnect with `resume_after` replays missed coach text. Analysis progress also available by polling `GET /jobs/{id}`.

**Gemini role (ADR-023, postponed 2026-12-10; do not implement):**
```yaml
# hosted only; local-offline raises ConfigError on this endpoint
conversation_llm: {provider: gemini, model: <gemini model id [V]>, endpoint: https://generativelanguage.googleapis.com,
                   credentials_env: GEMINI_API_KEY, options: {temperature: 0.7, max_tokens: 160, extra: {thinking: off}}}
analysis_llm: {provider: ollama, ...}   # gemini here → ConfigError until a locked eval gate passes
```
Factory `gemini(role_cfg, secrets)`: option B = `OpenAICompatibleLlmProvider(base_url=endpoint + "/v1beta/openai", api_key=env[credentials_env], model)`; option A = own `GeminiLlmProvider` (`:streamGenerateContent?alt=sse`, `x-goog-api-key`). Either way: `last_usage` set after the stream (input, output, cached tokens), errors typed (`ProviderTimeout`, `ProviderUnavailable`), key never logged or echoed. Startup check table `EVAL_GATED = {analysis_llm: {ollama}, asr_b: {wav2vec2_worker}}` (plus `fake` rejection, ADR-020).

## 11. Phase P2 — Practice, mastery, planner, Progress (design 2026-12-10; approved for implementation)
### 11.1 Practice stage machine (`practice/engine.py`, persisted in `practice_run`)
```
diagnose ──start──► teach ──continue──► noticing ──continue──► controlled ──► guided ──► transfer ──► verdict
   │cancel            (no own errors → skip noticing)        │3 consecutive rung-3 fails ─────────────► verdict (needs_more)
   └──► abandoned ◄── POST /end from any stage (observations already written stay)
```
| Stage | Content | Exit |
|---|---|---|
| diagnose | ≤ 3 confirmed observations for the concept (quote, date) + counts; none → "No mistakes recorded yet" | learner taps Start |
| teach | card `explain`, forms, contrast, ✓/✗ examples with `why`, common mistakes, L1 note for `profile.l1` (else `default`); "draft card" badge if unreviewed | Continue |
| noticing | ≤ 3 own sentences `original_text` → `corrected_text`, source observation first (text only) | Continue |
| controlled | 8 items: personal error-spot items first, then S3 (choose, error_spot) → S2 (fill, transform), ≥ 2 contrast items | queue empty, or adaptation |
| guided | 2 `speak_guided` (S2, structure named), spoken or typed (D-24), ladder | done |
| transfer | 1 `speak_free` (S1, topic only); one generic retry ("Tell me a bit more") and no form hint, so S1 holds | done |
| verdict | doc 05 §7 rule; evidence lines; `recompute`; recommendation → done | — |
**Adaptation (doc 05 §7, numbers unchanged, `config/mastery.yaml` `practice:`):** rolling accuracy over the last 6 items ≥ 85 % → skip the remaining S3 items (scaffold down one level); ≤ 50 % → re-show the card's `when` section and add 2 S3 items (queue cap 12); 3 consecutive rung-3 fails → stop the run with "Needs more" and the planner offers it again next day.
**Ladder (doc 05 §5):** try 1 wrong → rung 1 prompt (card `ladder.prompt[type]`; speak_guided = form clue on the same item); try 2 wrong → rung 2 hint (item `hint`; empty → form clue, never blank chrome; speak_free stays generic); try 3 wrong → rung 3 explicit answer + card `why`; that item is re-queued once at the end of the stage. Credit 1.0 / 0.6 / 0.2. One observation per item from the final rung (doc 05 §5), written by `record_item_outcome`. Feedback text comes from card templates only; no LLM on submit.
**As built (T-074):** `backend/practice/engine.py` (`PracticeEngine`: `create_run`, `get_step`, `advance`, `submit_attempt`, `pass_spoken_item`, `end_run`), `items.py` queue build, `evaluator.py` text scoring. Observations only via `LearnerService.record_item_outcome`; `recompute` at verdict. Spoken items in this task use `pass_spoken_item` (no ASR). Verdict never `mastered`. Adaptation mutates only the queue tail after the item just finished; each item re-queues at most once per stage (`requeued_item_ids`). 16 pytest `[M]` 2026-12-10.
### 11.2 Items and guards (`practice/items.py`)
Sources (D-25, ADR-034), in order: (1) personal-error from the run’s `source_observation_id` when stage 10b `personal_item` is true, else from recent confirmed observations that passed 10b; (2) generated items from one `analysis_llm` propose at `create_run` that pass G1–G5 and whose hashes are not in the last 5 ended runs for this user+concept; (3) curated `seed_items` (≥ 10 per card) to fill remaining slots. Fail closed to (3). HTTP `POST /practice/runs` must build (1) in production, not only in unit fixtures.
**As built (T-122, 2026-12-19):** `resolve_personal_error_spot_items` in `items.py`; `create_run` loads them when the caller omits `personal_items`. 10b flags come from `review.content_json` `focus[].personal_item`. Source observation 404 if other user. Engine+API pytest **44** `[M]`.
**As built (T-123, 2026-12-19):** `backend/practice/propose.py` + `content/prompts/practice_propose.yaml` (`practice_propose.v1`). `create_app` injects `PracticeProposer` (`analysis_llm`, 8 s `[E]`, ≤2 G2 corrector calls). Merge personal → generated → seeds. Hashes in `stage_log_json.served_hashes`. Timeout/invalid → seeds. Propose+engine+API+guards+lifespan pytest **80** `[M]`.
| Guard | Check | When |
|---|---|---|
| G1 unique key | `choose`: exactly one keyed option; `fill`/`transform`: accepted answers after normalisation do not match any distractor | content validation + load |
| G2 correct = 0 edits | the keyed correct sentence gets 0 corrector edits (analysis model, temperature 0) | content validation at dev time (stored in `guard_json` with model + prompt version); personal items: stage 10b |
| G3 intended error | the incorrect sentence's edit category ∈ card `detector.error_categories` | content validation; personal items: by construction |
| G4 no leakage | normalised answer is not a substring of prompt, instructions or hint text before rung 3 | load |
| G5 type/scaffold/difficulty | `choose`/`error_spot` S3 · `fill`/`transform` S2 · `speak_guided` S2 · `speak_free` S1; difficulty in card `difficulty_range: [min, max]` | load |
An item without passing guards at the current `card_version` is discarded and logged in `stage_log_json`.
**As built (T-070):** `backend/practice/items.py` plus `scripts/validate_content`. G2 reads stored `guard_json` (`edit_count` 0, `model`, `prompt_version`, `card_version`). `--live` exits 2 and does not call a model. Pytest uses fixtures only.
### 11.3 Evaluator (`practice/evaluator.py`) — deterministic only in P2
Choice/text: normalised match against the key (case, punctuation, contractions `don't`=`do not`). Spoken: doc 08 §5 P2 scope (ASR-B verbatim for the check, ASR-A for display, `confirmed` only when the A/B span agrees). Upload: same rules as `POST /sessions/{id}/turns` (wav / ogg-opus / m4a-aac, ≤ 30 s, decoded to 16 kHz); the temp clip is deleted before the response returns (ADR-024). A typed JSON `answer` scores `speak_guided` / `speak_free` even when ASR-B is up (D-24). Typed guided = `score_spoken_transcripts` on the pasted string. Typed free = not_attempted / no observation. ASR-B unavailable still shows "spoken check unavailable" then the same typed path. 409 only when both audio and text are missing.
**As built (T-120, 2026-12-19):** `_submit_spoken_typed_answer` when ASR-B is up; empty JSON answer still 409 `spoken items require audio or a typed answer`. `test_practice_spoken.py` **13** passed `[M]`.
**As built (T-077):** multipart attempts call `submit_spoken_attempt` (JSON still `submit_attempt`). ASR-B is pre-acquired in `_enter_next_stage` when leaving `controlled`, and released on verdict or `end_run`. `you_said` is optional on the attempt response. OpenAPI snapshot unchanged. 37 practice pytest `[M]` 2026-12-10 (`test_practice_spoken.py` plus engine and API).
**As built (T-100):** the web exercise records on Record (`getUserMedia` with echo cancellation, the Talk AudioWorklet, silent gain). Samples are 16 kHz mono PCM16, capped at 30 s, wrapped as `practice.wav`, and posted with the existing multipart attempt. Stop, the cap, Leave, and unmount release the mic. A typed answer still submits when there is no recording. The clip is not played. Frontend **96** Vitest `[M]` 2026-12-11. No browser mic pass.
**As built (T-101):** Flutter Practice records through the existing `PcmCapture`, wraps the PCM16 frames as `practice.wav` (16 kHz mono, 30 s cap), and posts the same multipart attempt. Stop, the cap, Leave, and dispose stop the capture. A typed answer still submits when there is no recording. The clip is not played. `flutter test` **26** passed `[M]` 2026-12-11. No device run.
**As built (T-114):** Leave ends the run and leaves the screen; AppBar/system back does the same. `SESSION_ACTIVE` on `POST /practice/runs` adds top-level resume hints; same-concept practice resumes via `GET …/next`. `advance` action `back` and `can_go_back` on run status (hidden after any item submission). Web and Flutter bind typed answers to controllers. **32** practice pytest; Flutter practice **9**; frontend PracticeScreen **10** Vitest `[M]` 2026-12-18.
### 11.4 Delayed probe
`recompute` sets `next_probe_due` (§3.1). `due_probes` feeds the planner `due` factor and the conversation item's probe targets. In the Talk session, nudges follow doc 08 §2.2; `nudges[].due` is frozen at session start so the scaffold tag (doc 05 §3) is reproducible. A failed probe is an `error` observation like any other.
### 11.5 `/api/v1` routes (bearer in `hosted`, launch token in `local-offline`; `user_id` from auth only; another user's id → 404)
| Method & path | Body → response |
|---|---|
| `GET /practice/concepts` | → `[{concept_id, title, level, card_version, reviewed_by_owner, state}]` |
| `GET /practice/concepts/{id}/card` | → card view (teach sections; no answer keys) · 404 `NO_CARD` |
| `POST /practice/runs` (`Idempotency-Key`) | `{concept_id, source_observation_id?, recommendation_id?, replace_active?}` → 201 `{run_id, session_id, stage}` · 409 `SESSION_ACTIVE` (top-level `session_id`, `mode`, `concept_id?`, `run_id?`, `scenario_id?`) · `replace_active=abandon` discards the other session then creates · 404 `NO_CARD` |
| `GET /practice/runs/{id}` | → `{stage, progress{done,total}, scaffold_level, card_reviewed, verdict?, can_go_back?}` |
| `GET /practice/runs/{id}/next` | → one step: `diagnose{evidence[]}` · `teach{sections}` · `noticing{pairs[]}` · `item{item_id, type, prompt, instructions?, incorrect_sentence?, choices?, spoken}` · `verdict{verdict, evidence[]}` |
| `POST /practice/runs/{id}/advance` | `{action: start\|continue\|back}` for non-item stages → next step (`back` only before any item attempt) |
| `POST /practice/runs/{id}/attempts` | JSON `{item_id, answer}` or multipart `{item_id, audio}` → `{outcome, rung, credit?, feedback{kind: prompt\|hint\|explicit, text}, you_said?, next: retry\|advance}` |
| `POST /practice/runs/{id}/end` | → `{stage: abandoned}` |
| `GET /plan/today` | → `{plan_date, items[{id, activity, concept_id?, title, reason{text, observation_id?, quote?, date}, est_min, status}]}` |
| `POST /plan/items/{id}/accept` · `/skip` | → item |
| `GET /learner/mastery` | → concepts with a card or ≥ 1 confirmed observation: `[{concept_id, title, state, regressed, card_reviewed, n_eff, last_evidence_at}]` |
| `GET /learner/concepts/{id}` | → `{state, why, criteria{a..e}, counts{context×scaffold}, quotes[{text, date, kind, status, source}], history[]}` |
| `GET /learner/metrics?range=30d` | → `{sessions[{date, words, minutes, errors_per_100w}], practice_minutes}` (FR-070) |
| `PUT /me/consent` (hosted only; 404 in `local-offline`) | `{role, provider, granted}` → `{role, provider, granted_at?}` (ADR-023 postponed; do not build with Gemini) |
A practice run is a `session` row with mode `practice` and `concept_id`; it ends as `ended` (no analysis job). `review.v1` stays additive: each focus point gains `practise: {concept_id, observation_id} \| null` (null → button hidden: no card) and, under ADR-024, `audio: false`. No new WS frames. OpenAPI snapshot and generated TS/Dart clients are regenerated (ADR-017).
**As built (T-073):** each focus point also has `personal_item` (bool). `practise` is set when a card file exists; `personal_item` is true only after the stage 10b corrector accepts `corrected_text`. `audio: false` is still T-076.
**As built (T-079, 2026-12-10):** web `/today/`, `/practice/`, `/progress/`. Review shows **Practise this** only when `practise` is non-null (`/practice/?concept=&observation=`). Today Accept is for status `open`; Skip for `open` or `accepted`. Teach renders `examples.correct` strings only. 86 frontend Vitest `[M]`. No browser pass (app was not running).
**As built (T-080, 2026-12-10):** Flutter Today, Practice, and Progress (`7b67665`). Review **Practise this** only when `practise.concept_id` is set. Same Accept/Skip and teach rules as the web. Spoken items are a typed JSON answer (no new plugin, no playback). `flutter test` **19** passed `[M]`. No device run.
**As built (T-106, 2026-12-17):** Flutter `TokenStore` hydrates `coach.refresh` from `TokenVault` (`SecureTokenVault` on non-web; `MemoryTokenVault` in tests and Flutter web). `main()` calls `restoreSession()` before `runApp`. Refresh 401 clears the vault; other restore failures keep it. `flutter test` **44** passed `[M]`. No device run.
**As built (T-075, 2026-12-10):** `/api/v1/practice/*` routes are live (JSON attempts; multipart attempts → 422 `AUDIO_LATER`). Creating a run opens `session` mode `practice` and does not enqueue `analyze_session`; `POST /practice/runs/{id}/end` and ending a practice session set `ended`. OpenAPI + TS/Dart clients regenerated.
**As built (T-077, 2026-12-10):** multipart attempts score the clip (doc 08 §5). The `AUDIO_LATER` branch is gone.
**As built (T-078, 2026-12-10):** `GET /plan/today`, `POST /plan/items/{id}/accept|skip`, `GET /learner/mastery`, `GET /learner/concepts/{id}`, `GET /learner/metrics?range=30d`. Scoring is the §4 formula from `config/app.yaml` `planner:` (no LLM). Rebuild keeps `done` / `skipped` / `accepted` and refills within the remaining minute budget. Stale flag is `app_setting` `plan_stale`, set when analysis finishes, a practice run ends or reaches verdict, and on accept/skip. Mastery list includes every card concept (unassessed when there is no row). 11 planner pytest + OpenAPI snapshot `[M]`.
### 11.6 P2 grammar cards (≥ 8; `reviewed_by_owner: false` until the owner reviews)
`gram.verb.past_simple` · `gram.verb.present_perfect` · `gram.verb.progressive` (stative) · `gram.verb.sv_agreement` · `gram.noun.articles` · `gram.noun.plural_countable` · `gram.prep.dependent` (*discuss about*) · `gram.order.questions` (embedded questions). Chosen from D-02 Urdu-L1 transfer and the categories the P1 analysis already confirms (doc 08 §4.2 refinement). Each card adds to doc 05 §13: `refine` rules, `detector.opportunity` token rule, `probe_topics` (topic-only steers), `ladder.prompt` templates, ≥ 10 seed items.
### 11.7 Config added (no D-09 number changes)
`config/mastery.yaml`: `practice:` (doc 05 §7 adaptation values as written) · `config/app.yaml`: `planner:` (§4 `[E]`), `conversation.repeat_filter` (0.6 / 0.8 / 4 words `[E]`), `conversation.nudge` (turn ≥ 3, gap 4, ≤ 2 per target, ≥ 4 words `[E]`), `practice.paraphrase: false`; env `ENGLISH_COACH_TEMP_AUDIO_TTL_S` (ADR-024).
### 11.8 Implementation impact (task ids assigned 2026-12-10 in TASKS.md; this table is unchanged)
| Slice | Modules | Migrations | Tests (doc 12 §1.1) | Blocked by |
|---|---|---|---|---|
| Live text + reply rules | `voice/` (clean after ASR-A), `conversation/{history,brief,engine,plan}.py` (history reads `text_live`, conv.v2, repeat filter, nudges), `content/prompts/coach_conversation.yaml` | 008 `turn.text_live` | clean rules, static no-read, repeat filter, nudge, history bytes | — |
| Mastery fold + Learner P2 API | `learner/{mastery,service,evidence}.py`, `config/mastery.yaml` `practice:` | 009 (mastery tables) | fold unit + AC-6 property, simulated learner | — |
| Cards + content validator | `content/concepts/cards/*.yaml` (8), `grammar_map` `gmap.v2` refine rules, `scripts/validate_content` (G1–G5, G2/G3 with the analysis model at dev time) | concept `card_path` (009) | content QA | owner card review for mastery effect |
| Analysis P2 | `analysis/{grammar,persist,review}.py`: refine, detector `correct_use`, nudge scaffold, stage 10b, `practise` field | — | stage tests, locked evals, wall-time bench | fold |
| Practice Engine + routes | `practice/{engine,items,evaluator}.py`, `api/` v1 routes, session mode `practice`, ASR-B pre-acquire | 009 (`practice_run`, `attempt`, `exercise_item`) | stage machine, guards, evaluator, routes, isolation | fold, cards |
| Planner + Today/Progress | `planner/planner.py`, `api/` plan/learner routes, frontend `/today/`, `/progress/`, `/practice/`, Review button enabled; Flutter later | 009 (`recommendation`) | planner, simulated learner, E2E | fold, practice |
| Temp audio | `voice/persist.py`, `storage/{audio_store,retention,export}.py`, `jobs/analyze.py` terminal hook, `api` audio route 404, Review `audio:false`, Settings retention text, web/Flutter hide playback | none (`audio_path` reused) | temp-audio rows | **ADR-024** |
| Gemini | do not build (ADR-023 postponed) | — | — | **ADR-023 postponed** |
| Contract | OpenAPI + WS snapshots, regenerated `clients/ts`, `clients/dart` | — | snapshot | each route slice |
Live-path cost `[E]`: < 1 ms clean + < 1 ms filter per turn; ≈ 0.4 s extra prefill on ≤ 4 nudge turns per session; no new model or dependency on the live path (peak 5.5 GB `[M]` P0 unchanged).

## 12. Phase P4 — lexicon, scenarios, timed talk, weekly summary (design 2026-12-11, T-085)
Gate 2 approved 2026-12-11. Tasks cite this section. There is no better-way route or stage (ADR-028, T-093 dropped). **§12.8 guided talk (D-26, ADR-035).**
### 12.1 Learner service (T-088)
`propose_lexicon(user_id, candidates)` writes at most 8 `proposed` rows `[E]`, skips a lemma already `skipped` or with `skip_count` ≥ 3, and does not schedule. `keep_lexicon` / `skip_lexicon` are the only transitions out of `proposed` (`skip` increments `skip_count`; the third sets `skipped`). `record_lexicon_review` calls `learner/vocab_schedule.py` and stores the returned `VocabCard` fields. `record_qualifying_use` applies doc 05 §9.1 and ignores `proposed` and `skipped`. `due_lexicon(user_id, now)` returns kept items whose `fsrs_due` ≤ now. `replace_scenario_results(user_id, session_id, rows)` writes `scenario_result` only. `upsert_timed_talk(user_id, session_id, row)` writes `timed_talk` only. `upsert_weekly_summary(user_id, week_start, facts, prose, prose_source)` writes `weekly_summary` only. No method here writes `observation`. The scenario-goal LLM and the weekly-summary LLM return proposals; these methods store the code-checked rows.
### 12.2 Practice and planner (T-091, T-092)
A due lemma is a `recommendation` with `activity: lexicon`, `concept_id` null, `lexicon_item_id` set, `need` 0.6 `[E]`, reason text naming the lemma and the due date. `POST /practice/runs` accepts `lexicon_item_id` instead of `concept_id` (one of the two required). The run asks for one spoken or typed sentence that contains the lemma. The lemma in the answer → good, or hard if a hint was shown `[E]`; missing lemma → again. That review is not a qualifying use. A conversation nudge toward the lemma is the existing stretch-target path (doc 05 §10); the next learner turn does not count. T-091 and T-092 do not merge until the T-081 two-week trial ends.
### 12.3 Scenarios (T-094)
`content/scenarios/<id>.yaml`: `id`, `title`, `reviewed_by_owner`, `goals[{id, text}]`, `steer` (one sentence), `level_steers.{easier, default, harder}`. Ids: `scn.interview`, `scn.meeting`, `scn.small_talk`, `scn.phone`, `scn.presentation_qa` (doc 05 §9.2). `POST /api/v1/sessions` accepts optional `scenario_id` and `level`. Unknown id → 422. `scenario_id` and `topic_id` together → 422. The free-text `scenario` column stays unused for this id (ADR-022).
**As built (T-094, 2026-12-12):** `level` is stored as `plan_json.scenario_level` (no new column). `GET` session includes `scenario_id`. `GET /scenarios` is still T-097.
### 12.4 Timed talk and retell (T-095)
`content/timed_talk/prompts.yaml`: `id`, `kind` (`opinion|process|event`), `text`, `reviewed_by_owner`. `content/timed_talk/markers.yaml`: cue lists for point, reason, example. `POST /api/v1/sessions` with `mode: timed_talk`, `prompt_id`, `duration_s` ∈ {60, 90, 120}, optional `retell_of_session_id` (same prompt required). WS: after `hello`, audio until `end_turn` or the server timer; server sends `talk_end` with `reason: user|timer`. No VAD hangover end (doc 08 §2.3). Review of a retell adds `retell_delta: {word_count, fillers_per_100, markers_gained[]}` copied from the two `timed_talk` rows. No sentence that is not one of those numbers.
**As built (T-095, 2026-12-12):** three prompts, cue lists plus a digits-only example token, one PCM buffer, close template, stage-8 `markers`, stage-10 upsert, `retell_delta` as this minus original. `GET` for timed talk is still T-097. **69** pytest `[M]`.
### 12.5 Weekly summary (T-096)
`GET /api/v1/summary/week?start=` builds `facts_json` from stored minutes, sessions, words, §6 state changes, lexicon kept/established counts, top grammar category count, and the planner's top item plus its one-line reason (doc 05 §9.5). One optional LLM paragraph is stored only when every number in it occurs in `facts_json`; otherwise `prose_source: template`. This route is not part of `analyze_session`.
### 12.6 Routes and clients (T-097, T-098)
Bearer or launch token, `user_id` from auth, other user's id → 404. OpenAPI and both clients regenerate (ADR-017).

| Method & path | Body → response |
|---|---|
| `GET /lexicon?status=` | → `[{id, lemma, status, source, cefr_band, zipf, fsrs_due}]` |
| `POST /lexicon/{id}/keep` · `/skip` | → the item · 409 unless `proposed` |
| `GET /scenarios` | → catalog without hiding goals (the checklist is what the learner practises) |
| `GET /summary/week` | → `{week_start, facts, prose, prose_source}` |

`review.v1` gains `lexicon_candidates` (≤ 5, gaps first `[E]`), `scenario_goals[{id, met, quote}]`, `markers[{id, present, quote}]`, and `retell_delta` when those apply. It does not gain a rewrite list. Web routes: `/words/`, `/scenarios/`, `/talk/?mode=timed_talk`, `/week/`. Flutter uses the same routes and the same Review fields (NFR-014). Spoken lexicon practice stays the typed-or-upload attempt the practice API already has.
### 12.7 What each implementation row cites
| Task | Section |
|---|---|
| T-088 | §12.1, doc 09 migration 010, ADR-027 |
| T-089 | ADR-026, doc 08 §4.3 (`lemma_band.tsv`, attribution file) |
| T-090 | doc 08 §4.3 candidates |
| T-091 | §12.2 (after the T-081 trial) |
| T-092 | §12.2 qualifying-use exclusion, doc 08 §4.3 |
| T-093 | dropped (ADR-028) |
| T-094 | §12.3, doc 08 §2.3 |
| T-095 | §12.4, doc 08 §2.3 and §4.3 markers. Not split: one `timed_talk` row covers the turn policy, the markers, and the retell |
| T-096 | §12.5 |
| T-097 | §12.6 web paths |
| T-098 | §12.6 Flutter |
| T-099 | ROADMAP P4 exit, doc 12 §1.2 |
| T-124 | §12.8 mode + live GEC + WS |
| T-125 | §12.8 Flutter + web launch |

### 12.8 Guided talk (D-26, ADR-035, ADR-036, ADR-037)
`POST /api/v1/sessions` `mode: guided_talk`. 422 if `scenario_id`, `prompt_id`, `duration_s`, or `retell_of_session_id` is set. `topic_id` allowed. Same VoiceLoop as conversation. After prewarm, live path scans up to `guided_talk.max_scan_sentences` (default 3) sentences; corrector timeout `guided_talk.corrector_timeout_s` (default 8 s). WS adds server JSON `{"t":"correction","turn":<int>,"original":"<str>","corrected":"<str>","note?":"<str>","explanation?":"<str>"}` only in this mode when the live diff is non-empty. TTS: lead-in + corrected at `correction_tts_speed` + beat (ADR-036) on the **learner** turn id (binary header unchanged). Default Talk must not emit `t: correction`. Resume does not replay correction frames. Finish → `analyze_session` like conversation. Planner minutes count `guided_talk` with `conversation`. `contracts/ws.v1.json` updated for optional fields; OpenAPI unchanged. Static: live path does not `acquire("analysis_llm")`.
