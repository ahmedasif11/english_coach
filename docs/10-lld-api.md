# 10 — Low-Level Design: Modules, Interfaces & API

> **Status:** Draft v0.1. **Detail level:** P1 interfaces specified fully; P2+ marked *outline* and are detailed (via `coach-architecture` skill) at the start of their phase to avoid speculative design.
> **PL (2026-12-07):** §10 is the v1 contract (ADR-016/017). The web client uses it (T-052). §5–6 stay the unversioned P1 contract.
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
### 3.1 Mastery fold (`learner/mastery.py`) — pure function
```
inputs: observations(confirmed, ts asc), concept(level), learner_level, cfg(config/mastery.yaml), now
α,β ← prior(concept.level vs learner_level, pseudo=2)
for o in obs:  w ← cfg.weights[o.context][o.scaffold] * 0.5**((now-o.ts)/half_life)
   success if o.kind in {correct_use}; failure if o.kind in {error, avoidance}
   α += w if success else 0; β += w if failure else 0
n_eff ← (α+β) − prior_pseudo; p_mean ← α/(α+β); p_low ← beta.ppf(0.10, α, β)
independent ← [o for o in obs if o.scaffold in (S0,S1)]  # un-decayed counts
criteria(a..e) per doc 05 §6 → state; regressed flag if prev=mastered and ≥2 errors in last 5 independent
return MasteryState(...)   # deterministic; no I/O
```
Unit tests: monotonic sanity, AC-6 (S2/S3 only never > Improving), regression, decay, config changes.

## 4. Planner (`planner/planner.py`) — pure + DB read
`plan(now, minutes) -> list[PlanItem(activity, concept_id, reason, est_min)]` per doc 05 §11. Reason strings are templated from evidence numbers (no LLM).

## 5. REST API (JSON; all under `/api`, loopback only)
| Method & path | Purpose | Phase |
|---|---|---|
| `GET /health` | `profile`, `providers` per role, models, jobs (no `offline`) | P1 |
| `GET /models` / `POST /models/{role}/warm` | registry/health; manual warm | P1 |
| `GET/PUT /profile` ; `GET/POST/PATCH/DELETE /profile/facts` | profile & personal memory | P1 |
| `POST /sessions` `{mode, scenario?, concept_id?}` → `{id, ws_url}` | start | P1 |
| `POST /sessions/{id}/end` | end → enqueue analysis | P1 |
| `GET /sessions` `GET /sessions/{id}` `DELETE /sessions/{id}` | history | P1 |
| `GET /sessions/{id}/review` | 404 until ready; includes `status` (`analyzing`) | P1 |
| `POST /observations/{id}/dispute` `{reason, note?}` | dispute | P1 |
| `GET /audio/{turn_id}` | learner audio (Range supported) | P1 |
| `GET /jobs/{id}` | analysis progress | P1 |
| `GET /learner/mastery` `GET /learner/concepts/{id}` `GET /learner/metrics?range=` | progress/evidence | P2 |
| `GET /plan/today` `POST /plan/items/{id}/{accept\|skip}` | planner | P2 |
| `GET /practice/concepts/{id}/card` `POST /practice/runs` `GET /practice/runs/{id}/next` `POST /practice/runs/{id}/attempts` | practice | P2 |
| `GET /export` `DELETE /data` (typed confirm) | data ownership | P1 |
Errors: `{ "error": {"code": "MODEL_UNAVAILABLE", "message": "...", "retryable": true } }`; HTTP 4xx/5xx mapped from `core.errors`.

**As built (T-018, 2026-11-13):** every `/api` request passes Host (loopback names, no port or the configured port) → 403 `FORBIDDEN_HOST`; `Origin` if present must be `http://127.0.0.1|localhost:{port}` → 403 `FORBIDDEN_ORIGIN`; header `X-Coach-Token` = per-launch `secrets.token_urlsafe(32)` → 401 `UNAUTHORIZED` (`GET /health` exempt; token delivered to the UI in T-026). `/health` adds `models` (ModelManager.health) and `jobs {queued, running: job id|null}`. Sessions: modes `conversation|baseline` (practice = P2); end only from `active` (else 409) → `analyzing` + job; responses never include plan/brief/metrics JSON. Review not ready → 404 `REVIEW_NOT_READY` with top-level `status`. `/profile/facts` (GET list, POST 201, PATCH partial, DELETE 204) + `POST /observations/{id}/dispute` → 200 `{observation_id, dispute_id, status}` added in T-019; **T-035:** `GET /export` → zip at `exports/english_coach_export_<ts>.zip` (older ones removed) with `data.json` (`english_coach.export.v1`; profile, live facts only, sessions with turns/observations/disputes/review) + `audio/<sid>/…`; `DELETE /sessions/{id}` → 204 (409 active, live WS, or queued/running analyze job; stuck `analyzing` deletable), one transaction removing observations/disputes (Learner), its analyze job rows, session (turn/review cascade), then audio dir; `DELETE /data` (`{"confirm":"DELETE"}`) → 204 (409 live WS): stop runner, wipe personal tables (concept/model_asset kept), VACUUM, clear audio + exports, fresh runner; `/models` not yet built (`/audio` added in T-025).

**As built (T-026, 2026-11-13):** FastAPI serves the Next.js export from `frontend_dir` (default `frontend/out`) on every GET path outside `/api` and `/ws` (`api/static_ui.py`, registered last). Same Host check as `/api` → 403. `.html` responses replace every `__COACH_TOKEN__` (meta tag + RSC inline payload) with the escaped per-launch token, `Cache-Control: no-store`, nosniff / no-referrer / `X-Frame-Options: DENY`; `/_next/static/*` immutable, other assets no-cache; traversal → 404; build missing → 503 page without token. UI client (`frontend/src/api/`): same-origin `/api/...`, `X-Coach-Token` on all but `GET /health`, error envelope → `ApiError{status,code,message,retryable}` (`HTTP_<n>`, `NETWORK` fallbacks), `wsProtocols(token)`; token read once from the meta tag and cached (RSC `.txt` payloads keep the placeholder). No CSP yet.
**As built (T-052, 2026-12-07):** the UI calls `/api/v1` using path constants from `clients/ts/api_v1.ts`. Talk opens `/ws/v1` and sends `hello` before `mode`. `local-offline` (empty `NEXT_PUBLIC_API_BASE`) still uses `X-Coach-Token` and FastAPI still injects it. `hosted` does not serve the export (`GET /` is 404). A build with `NEXT_PUBLIC_API_BASE` set sends `Authorization: Bearer` and keeps the refresh token in `sessionStorage` only.

**As built (T-027, 2026-11-19):** `/` is Setup/Health: offline badge from `health.offline`, model roles from `health.models.roles` (`loaded` vs registered), job queue line, mic test (getUserMedia + 3 s MediaRecorder playback; headphones notice). `/onboarding/` PUTs `l1`, `goals` (required) and optional accent, self level, minutes/day, interests via `putProfile`.

**As built (T-028, 2026-11-19):** `/talk/` starts `POST /sessions` mode `conversation`, streams 16 kHz PCM16, plays tagged TTS, and shows analysis progress. See doc 06 §3 screen 4.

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

**As built (T-021, 2026-11-13):** Host/Origin are checked with the same rules as REST, **before** accept; failure → close 1008 (HTTP 403). Browsers can't set headers on a WebSocket, so the token is sent as a subprotocol: the client offers `["coach.v1", "coach.token.<api_token>"]` and the server accepts `coach.v1` only (the token is never echoed or logged). **One live socket per app** (shared VAD entry) → second socket gets `error SESSION_BUSY` + close 4409. Start errors → `error {code}` + close: NotFound 4404 · Conflict 4409 · ModelUnavailable 1013 · other 1011. Bad/oversized (>16 KiB) text frames → `error BAD_MESSAGE`, socket stays open. `{"t":"end"}` closes the voice loop, then runs the REST end path (→ `analyzing` + job), then sends `analysis` frames (0.5 s poll) until done (1.0, close 1000) or failed/cancelled (`ANALYSIS_FAILED`, 1011). Disconnecting without `end` leaves the session `active`.
**As built (T-050, 2026-12-07):** the live limit is one socket per user, including across API processes. A second socket for the same user is still `SESSION_BUSY` + close 4409. Two users may both be connected. The holder is a session-level advisory lock plus a `live_slot` row. `GET /api/health` stays up when migrations are behind; `GET /api/health/ready` (and `/api/v1/health/ready`) is open and returns 503 `{"ready": false, "reason": "migrations"}` until Alembic head.

**As built (T-022, 2026-11-13):** `turn` in `coach`/`coach_done`/`audio`/`metrics` is the **coach** row's idx (the `asr` frame carries the learner idx). A fresh session opens with a template greeting (coach idx 0: `coach` + `audio` + `coach_done` + `metrics`) before the first `state listening`; reconnects skip it. Per reply: `state thinking` → `coach` deltas → `audio` tag + binary pairs (≤48 000 bytes each, tag and binary sent under one lock, `state speaking` on the first piece) → `coach_done` → `metrics` → `state listening`. Metrics are ms since learner speech end: `asr_ms` (null for typed), `llm_first_ms` (first delta), `tts_first_ms` (first audio piece sent; the AC-1 number), `total_ms`. Errors: `LLM_FAILED` (no first delta within `first_token_timeout_s` twice, or stream failure), `TTS_FAILED` (captions continue). The server returns to `listening` as soon as audio is sent, so the client must hold capture until playback ends (T-028).

## 7. Configuration files
`config/models.yaml` (roles→provider, model name, quantisation, RSS estimate, budget_mb) · `config/mastery.yaml` (weights, half-life, thresholds, probe schedule; `config_version`) · `config/app.yaml` (ports, data dir, retention, VAD params, turn policy, feature flags).

**As built (T-038, 2026-12-07):** `app.yaml` `profile` is `local-offline` (default) or `hosted`. `ENGLISH_COACH_PROFILE` overrides it. Bind host must be loopback only when `profile` is `local-offline`; `hosted` may bind `0.0.0.0`. `ENGLISH_COACH_MODELS_CONFIG` overrides the `models.yaml` path. `database_url` stays loopback in both profiles.

**As built (T-039, 2026-12-07):** `models.yaml` `version: 2`. Shipped roles use `{provider, model, endpoint?, options?, est_rss_mb}`. `load_models_yaml()` in `backend/providers/models_config.py` is the only production reader. Effective values: `qwen3:4b-instruct`, `num_ctx` 4096, TTS voice `af_sarah`, grammar temperatures `[0.0, 0.5, 0.5]`. Grammar `keep_alive` still comes from `app.yaml` `conversation.keep_alive` (`30m`), not from a ModelManager token. Deployment `profile` stays in `app.yaml`. RAM `profiles` and `budgets_mb` unchanged. Provider construction is T-040.

## 8. Error & resilience model
`ProviderTimeout` → retry once → degrade (ASR-B skipped; TTS fallback to Piper; LLM fallback to smaller model; else text-only). Jobs: max 3 attempts, resumable stage checkpoints. Startup installs the socket guard (T-042): `local-offline` allows loopback only and raises `ConfigError` if a role endpoint or `ENGLISH_COACH_LLM_PROVIDER=openai` is non-loopback; `hosted` also allows hostnames from configured role endpoints (and the OpenAI base host only when that env is `openai`).

## 9. P2+ outline (to be detailed at phase start)
Practice Engine stage machine and item generation/validation (doc 05 §7) · Content loader/validator CLI · Evaluator rubric schemas · Review prioritisation tests · Progress queries · Pronunciation provider + tips table · Lexicon/FSRS service · Express/Scenario engines.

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

**API v1:** same resources as §5 under `/api/v1`, plus `GET /meta`, `POST /auth/*` (D-17), `DELETE /me`, `POST /sessions/{id}/turns` (multipart audio upload: wav/ogg-opus/m4a-aac, ≤ 30 s, decoded to 16 kHz WAV), `GET /audio/{turn_id}` → short-lived signed URL in `hosted`. Requests that create or end sessions accept `Idempotency-Key`. Responses carry absolute `ws_url`.
**As built (T-050, 2026-12-07):** idempotency records are rows in `idempotency_record`, so a second process replays the same create/end. No TTL. Export does not include that table.

**WS v1 `/ws/v1/session/{id}`:** auth by short-lived ticket; first client frame `{"t":"hello","v":1,"audio_in":"pcm16_16k","audio_out":["pcm16_24k","opus"],"resume_after":<turn idx|null>}`; server answers `{"t":"hello_ok","audio_out":…,"session_state":…}`. Audio out = one binary message with a small header (turn, seq, codec) instead of the JSON + binary pair. Disconnect keeps the session `active`; reconnect with `resume_after` replays missed coach text. Analysis progress also available by polling `GET /jobs/{id}`.
