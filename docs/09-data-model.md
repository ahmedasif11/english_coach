# 09 — Database & Data Design

> **Status:** Draft v0.1. **`local-offline`:** PostgreSQL 16 on loopback (D-18), `foreign_keys=ON`, full-text search via generated `tsvector` + GIN on `turn`. Timestamps ISO-8601 UTC text; IDs = integer PK unless noted; JSON stored as TEXT (validated by Pydantic). Migrations via Alembic; **Phase 1 creates only P1 tables**, later phases add via migrations. §7: per-user data and `hosted` storage (PL, ADR-018, D-16).
> **Summary:** Evidence-centred schema. `observation` is the atomic fact; `mastery_state` is a derived, rebuildable cache. Audio lives on disk. The learner model is fully reconstructible from observations + config.

## 1. ER overview
```mermaid
erDiagram
  profile ||--o{ profile_fact : has
  session ||--o{ turn : contains
  session ||--o| review : produces
  session ||--o{ job : triggers
  turn ||--o{ observation : yields
  concept ||--o{ observation : about
  concept ||--|| mastery_state : summarised_by
  mastery_state ||--o{ mastery_history : logs
  concept ||--o{ exercise_item : has
  practice_run ||--o{ attempt : has
  exercise_item ||--o{ attempt : used_in
  observation ||--o{ attempt : "may originate"
  lexicon_item }o--o| turn : first_seen_in
  recommendation }o--|| concept : targets
```

## 2. Tables (DDL sketch)
```sql
-- P1 ---------------------------------------------------------
CREATE TABLE profile(            -- single row
  id INTEGER PRIMARY KEY CHECK(id=1), display_name TEXT, l1 TEXT, target_accent TEXT,
  goals_json TEXT, interests_json TEXT, self_level TEXT, level_estimate TEXT,
  available_min_per_day INT, settings_json TEXT, created_at TEXT, updated_at TEXT);
CREATE TABLE profile_fact(       -- personal memory for conversation
  id INTEGER PRIMARY KEY, key TEXT, value TEXT, source_turn_id INT, confidence REAL,
  pinned INT DEFAULT 0, deleted INT DEFAULT 0, updated_at TEXT);
CREATE TABLE session(
  id INTEGER PRIMARY KEY, mode TEXT CHECK(mode IN('conversation','practice','baseline')),
  scenario TEXT, topic_id TEXT, concept_id TEXT, started_at TEXT, ended_at TEXT,
  status TEXT CHECK(status IN('active','ended','analyzing','analyzed','failed')),
  plan_json TEXT, brief_json TEXT, metrics_json TEXT, model_info_json TEXT);
CREATE TABLE turn(
  id INTEGER PRIMARY KEY, session_id INT REFERENCES session(id) ON DELETE CASCADE,
  idx INT, speaker TEXT CHECK(speaker IN('learner','coach')),
  text_display TEXT,            -- ASR-A (learner) or coach text
  text_verbatim TEXT,           -- ASR-B, nullable
  words_json TEXT,              -- [{w,start_ms,end_ms,conf}] for learner turns
  started_ms INT, ended_ms INT, audio_path TEXT, asr_info_json TEXT, latency_json TEXT,
  UNIQUE(session_id, idx));
-- Postgres (D-18): turn.text_search tsvector GENERATED ALWAYS AS (to_tsvector('english', coalesce(text_display, ''))) STORED + GIN index (migration 002). SQLite legacy: FTS5 turn_fts (migration 001, sqlite only).
CREATE TABLE concept(            -- mirrors content/concepts (loaded at start)
  id TEXT PRIMARY KEY, domain TEXT, title TEXT, level TEXT, prereqs_json TEXT,
  card_version TEXT, reviewed_by_owner INT DEFAULT 0);
CREATE TABLE observation(        -- ATOMIC EVIDENCE
  id INTEGER PRIMARY KEY, ts TEXT, session_id INT, turn_id INT, concept_id TEXT REFERENCES concept(id),
  kind TEXT CHECK(kind IN('error','correct_use','avoidance','self_repair','gap','pron')),
  context TEXT CHECK(context IN('conversation','exercise','delayed_probe','baseline')),
  scaffold TEXT CHECK(scaffold IN('S0','S1','S2','S3')),
  status TEXT CHECK(status IN('confirmed','suspected','disputed','rejected')),
  confidence REAL, weight REAL, span_start INT, span_end INT,
  original_text TEXT, corrected_text TEXT, explanation TEXT,
  detail_json TEXT,             -- detectors, edit ids, phones heard/expected, etc.
  detector TEXT, prompt_version TEXT, model_name TEXT, created_at TEXT);
CREATE INDEX obs_concept_ts ON observation(concept_id, ts);
CREATE TABLE dispute(
  id INTEGER PRIMARY KEY, observation_id INT REFERENCES observation(id) ON DELETE CASCADE,
  reason TEXT CHECK(reason IN('not_an_error','did_not_say','asr_wrong','other')), note TEXT, ts TEXT);
CREATE TABLE review(
  id INTEGER PRIMARY KEY, session_id INT UNIQUE REFERENCES session(id) ON DELETE CASCADE,
  content_json TEXT, generated_at TEXT, prompt_version TEXT, model_name TEXT);
CREATE TABLE job(
  id INTEGER PRIMARY KEY, type TEXT, payload_json TEXT, status TEXT
  CHECK(status IN('queued','running','done','failed','cancelled')),
  attempts INT DEFAULT 0, error TEXT, created_at TEXT, started_at TEXT, finished_at TEXT);
CREATE TABLE model_asset(
  name TEXT PRIMARY KEY, role TEXT, version TEXT, path TEXT, sha256 TEXT, licence TEXT,
  est_rss_mb INT, installed_at TEXT);
CREATE TABLE app_setting(key TEXT PRIMARY KEY, value_json TEXT);

-- P2 ---------------------------------------------------------
CREATE TABLE mastery_state(      -- DERIVED CACHE (rebuildable from observation)
  concept_id TEXT PRIMARY KEY REFERENCES concept(id),
  state TEXT CHECK(state IN('unassessed','needs_practice','improving','mastered')),
  regressed INT DEFAULT 0, alpha REAL, beta REAL, n_eff REAL, p_mean REAL, p_low REAL,
  independent_opps INT, spontaneous_opps INT, distinct_days INT, distinct_sessions INT,
  first_success_at TEXT, last_success_at TEXT, last_evidence_at TEXT,
  delayed_probe_passed INT DEFAULT 0, last_taught_at TEXT, next_probe_due TEXT,
  probe_interval_days INT, updated_at TEXT);
CREATE TABLE mastery_history(
  id INTEGER PRIMARY KEY, concept_id TEXT, ts TEXT, from_state TEXT, to_state TEXT, reason_json TEXT);
CREATE TABLE exercise_item(
  id INTEGER PRIMARY KEY, concept_id TEXT, type TEXT, scaffold TEXT, difficulty INT,
  prompt_json TEXT, answer_key_json TEXT, source TEXT CHECK(source IN('curated','generated','personal_error')),
  validated INT DEFAULT 0, created_at TEXT, source_observation_id INT);
CREATE TABLE practice_run(
  id INTEGER PRIMARY KEY, session_id INT, concept_id TEXT, stage TEXT, started_at TEXT, ended_at TEXT,
  verdict TEXT, stage_log_json TEXT);
CREATE TABLE attempt(
  id INTEGER PRIMARY KEY, practice_run_id INT, item_id INT, ts TEXT, response_text TEXT, audio_path TEXT,
  correct INT, ladder_rung INT, credit REAL, latency_ms INT, evaluator_json TEXT);
CREATE TABLE recommendation(
  id INTEGER PRIMARY KEY, created_at TEXT, concept_id TEXT, activity TEXT, reason_json TEXT, score REAL,
  status TEXT CHECK(status IN('open','accepted','skipped','done','expired')), expires_at TEXT);

-- P4 ---------------------------------------------------------
CREATE TABLE lexicon_item(
  id INTEGER PRIMARY KEY, lemma TEXT, pos TEXT, definition TEXT, example TEXT, source_turn_id INT,
  status TEXT, productive_uses INT DEFAULT 0, fsrs_due TEXT, fsrs_stability REAL, fsrs_difficulty REAL,
  fsrs_state INT, last_review TEXT);
```
`mastery_state` and `recommendation` can be dropped and recomputed at any time; observations are never mutated except `status` (via dispute/promotion), with every status change logged in `detail_json.history`.

## 3. File layout (outside the repo)
```
~/.local/share/english_coach/
  audio/<session_id>/<turn_idx>.wav       # learner audio (+ coach audio optional)
  models/<role>/<name>@<version>/…
  logs/…
  exports/…
```
**As built (T-056, D-18):** learner state lives in PostgreSQL (`ENGLISH_COACH_DATABASE_URL`, default `127.0.0.1:5433` Docker `postgres:16`). Legacy `app.sqlite` in the data dir is left untouched and not migrated; DB files are not stored under the data dir. Postgres data persists in the container’s Docker volume.
**As built (T-020, 2026-11-13):** P1 writes learner audio as 16 kHz mono 16-bit **WAV** at `audio/<session_id>/<turn_idx>.wav`. `turn.audio_path` holds that data-dir-relative path, which analysis stage 2 can decode. Opus waits for a decoder. Size is ≈1.9 MB per minute of learner speech `[E]`.
**As built (T-022):** coach rows (`speaker='coach'`) are inserted with `text_display` NULL before the LLM call, then updated with the reply and `latency_json` {asr_ms, llm_first_ms, tts_first_ms, total_ms, prefix_reset, prompt_eval_count, eval_count, error?}. No coach audio is stored. `session.brief_json` {version, text, est_tokens}, `plan_json` {steer} and `model_info_json` {llm, tts_voice, prompt_version} are written once at the first live start.
**As built (T-025):** analysis stage 11 writes `session.metrics_json` = {fluency (stage-7 metrics), vocab {distinct_words, new_words}} and upserts one `review` row per session (`content_json` = Review `review.v1`, `prompt_version` "review.v1", `model_name` null when the template summary was used). Grammar observations carry `detail_json` {confirmed_by, demoted_by, category_id, type, op, original, replacement, votes, n_samples, classifier_conf, span_conf, divergence_support, sent_idx, gmap_version}; `original_text` = sentence, `corrected_text` = sentence with only that edit applied (null if the edit can't be located). Recurrence promotion adds `detail.recurrence` and a `history` entry `by: "recurrence"`.
**As built (T-035):** `config/app.yaml` `audio_retention_days` (90; 0 = after analysis; null = forever) is swept at startup and after each analysis job (analyzed sessions only). Delete-all wipes rows and VACUUMs instead of deleting the DB file.
**As built (T-050, 2026-12-07):** the worker also sweeps every user on a timer. `ENGLISH_COACH_RETENTION_INTERVAL_S` defaults to 86400 `[E]`. The post-analysis sweep stays, so `audio_retention_days` 0 still deletes when analysis finishes. Delete-all restarts that timer. Migration 005 adds `idempotency_record` (v1 create/end replay, not exported) and `live_slot` (which session holds the user's live socket).
Retention: learner audio kept `audio_retention_days` (default 90; 0 = delete after analysis; "forever" allowed). Observations/metrics persist regardless; deleting audio sets `turn.audio_path=NULL` and flags replay unavailable.

## 4. Derived-state rebuild
`rebuild_mastery(concept_id|all)`: fold observations (status=confirmed, ts order) with weights, decay, thresholds from `config/mastery.yaml`; deterministic; used in tests (simulated learners) and when thresholds change (history rows record `config_version`).

## 5. Data lifecycle
Create (turn/obs/jobs) → derive (mastery/recommendations/review) → export (JSON + audio zip) → delete (session cascade; "delete everything" wipes DB + audio dir after confirmation). No data leaves the machine; backups are the owner's responsibility (documented `scripts/backup`).

## 6. Integrity rules
Foreign keys on; observation requires valid `concept_id`; `status='confirmed'` requires `confidence ≥ threshold` or recurrence evidence stored in `detail_json`; mastery transitions only inside Learner Model service (single writer, enforced by module API + test).

## 7. Per-user data and `hosted` storage (PL)
- **Migration 003 (ADR-018):** new `user(id, created_at, display_email, auth_subject UNIQUE, deleted_at)` (002 is Postgres `turn.text_search` per D-18). Add `user_id NOT NULL` + index to `profile` (drop `CHECK id = 1`; one profile per user), `profile_fact`, `session`, `observation`, `dispute`, `review`, `job`, `app_setting` (key becomes `(user_id, key)`). `turn` reaches its user through `session`. Existing rows go to one owner user created by the migration. `concept` and `model_asset` stay global.
**As built (T-046, 2026-12-07):** migration `003_user_scope`. Lifespan keeps that one user and a profile for them. `local-offline` routes use `app.state.user_id` and do not take a user id from the client. Recurrence, export, retention, session delete, and delete-all filter by `user_id`. A second `active` session for the same user is 409. Delete-all keeps the user row, resets the profile, and does not `VACUUM`. Sign-in is still T-047. The one-live-WebSocket limit is unchanged.
- **Scoped queries:** recurrence promotion, review recurrence boost, retention sweep, export, session delete and account delete filter by `user_id`.
- **Delete my account** replaces delete-all in `hosted`: delete the user's rows and blobs; no `VACUUM` of a shared DB.
- **Storage by profile (D-16, D-18):** `local-offline` = PostgreSQL on loopback + audio/files as §3. `hosted` = Postgres + object storage key `audio/<user>/<session>/<turn>.wav`; text search via `tsvector` (and SQLite FTS5 only in legacy sqlite migrations). One stored audio format (16 kHz mono WAV) decoded at ingest.
**As built (T-051, 2026-12-07):** that object-storage key is used only when `ENGLISH_COACH_BLOB_ENDPOINT` (plus bucket and keys) is set. The client is path-style SigV4 over `httpx` (`backend/storage/s3blob.py`). `GET /audio/{turn_id}` then returns a 120 s presigned URL. Hosted with no blob endpoint still writes `audio/<session>/<turn>.wav` through `FileBlobStore` and the HMAC `/file` URL (T-049). `local-offline` ignores a loopback blob endpoint and rejects a non-loopback one. WebSocket persist, retention, and export still use data-dir files.
- **New tables (PL):** `usage(user_id, ts, role, provider, units, unit_kind)` for cost control (NFR-018). **ADR-021:** hosted only; a row is written for a non-loopback provider `Usage` (tokens). Session cap default 600 s `[E]`. Alert is a log plus `GET /api/v1/me/usage`, not email. `refresh_token` shipped in T-047.
