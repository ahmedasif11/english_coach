# 09 — Database & Data Design

> **Status:** Draft v0.1. **`local-offline`:** PostgreSQL 16 on loopback (D-18), `foreign_keys=ON`, full-text search via generated `tsvector` + GIN on `turn`. Timestamps ISO-8601 UTC text; IDs = integer PK unless noted; JSON stored as TEXT (validated by Pydantic). Migrations via Alembic; **Phase 1 creates only P1 tables**, later phases add via migrations. §7: per-user data and `hosted` storage (PL, ADR-018, D-16). P2 design 2026-12-10: `turn.text_live` (migration 008), user-scoped P2 tables (009), temp-audio rule (ADR-024). P4 design 2026-12-11: migration 010 (ADR-027); gate 2 approved 2026-12-11; applied by T-088.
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
  -- active = live or paused (no socket). Discard without review: status ended, no analyze job
  -- (practice_run.stage abandoned). No paused/abandoned session status (ADR-033).
  plan_json TEXT, brief_json TEXT, metrics_json TEXT, model_info_json TEXT);
CREATE TABLE turn(
  id INTEGER PRIMARY KEY, session_id INT REFERENCES session(id) ON DELETE CASCADE,
  idx INT, speaker TEXT CHECK(speaker IN('learner','coach')),
  text_display TEXT,            -- ASR-A (learner) or coach text
  text_verbatim TEXT,           -- ASR-B, nullable
  text_live TEXT,               -- P2 migration 008 (ADR-025): cleaned ASR-A for conversation only; analysis never reads it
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

-- P2 (design 2026-12-10; migration 009; every personal table carries user_id per ADR-018) ----
ALTER TABLE concept ADD COLUMN card_path TEXT;   -- card_version, reviewed_by_owner already exist; mirrored from content at start
CREATE TABLE mastery_state(      -- DERIVED CACHE (rebuildable from observation)
  user_id INT NOT NULL, concept_id TEXT REFERENCES concept(id),
  state TEXT CHECK(state IN('unassessed','needs_practice','improving','mastered')),
  regressed INT DEFAULT 0, alpha REAL, beta REAL, n_eff REAL, p_mean REAL, p_low REAL,
  independent_opps INT, spontaneous_opps INT, distinct_days INT, distinct_sessions INT,
  first_success_at TEXT, last_success_at TEXT, last_evidence_at TEXT,
  delayed_probe_passed INT DEFAULT 0, last_taught_at TEXT, next_probe_due TEXT,
  probe_interval_days INT, criteria_json TEXT,   -- {a,b,c,d,e: bool + numbers} for drill-down
  config_version TEXT, updated_at TEXT, PRIMARY KEY(user_id, concept_id));
CREATE TABLE mastery_history(
  id INTEGER PRIMARY KEY, user_id INT NOT NULL, concept_id TEXT, ts TEXT, from_state TEXT, to_state TEXT,
  reason_json TEXT, config_version TEXT);
CREATE TABLE exercise_item(      -- curated rows: user_id NULL (global, loaded from content); personal rows: user_id set
  id INTEGER PRIMARY KEY, user_id INT NULL, concept_id TEXT, type TEXT CHECK(type IN('choose','fill','transform','error_spot','speak_guided','speak_free')),
  scaffold TEXT CHECK(scaffold IN('S1','S2','S3')), difficulty INT,
  prompt_json TEXT, answer_key_json TEXT, source TEXT CHECK(source IN('curated','generated','personal_error')),
  validated INT DEFAULT 0, guard_json TEXT, card_version TEXT, content_key TEXT UNIQUE, -- content_key for curated upsert
  created_at TEXT, source_observation_id INT);
CREATE TABLE practice_run(
  id INTEGER PRIMARY KEY, user_id INT NOT NULL, session_id INT REFERENCES session(id) ON DELETE CASCADE,
  concept_id TEXT, card_version TEXT, card_reviewed INT, source_observation_id INT, recommendation_id INT,
  stage TEXT CHECK(stage IN('diagnose','teach','noticing','controlled','guided','transfer','verdict','abandoned')),
  scaffold_level TEXT, item_queue_json TEXT, started_at TEXT, ended_at TEXT,
  verdict TEXT CHECK(verdict IN('improving','needs_more') OR verdict IS NULL), verdict_json TEXT, stage_log_json TEXT);
CREATE TABLE attempt(            -- no audio_path: spoken audio is temp only (ADR-024)
  id INTEGER PRIMARY KEY, practice_run_id INT REFERENCES practice_run(id) ON DELETE CASCADE, item_id INT,
  ts TEXT, try_no INT, response_text TEXT, asr_json TEXT,   -- {a_raw, b_verbatim, span_agree}
  outcome TEXT CHECK(outcome IN('correct','incorrect','not_attempted')),
  ladder_rung INT, credit REAL, final INT DEFAULT 0, observation_id INT, latency_ms INT, evaluator_json TEXT);
CREATE TABLE recommendation(
  id INTEGER PRIMARY KEY, user_id INT NOT NULL, plan_date TEXT, created_at TEXT, concept_id TEXT,
  activity TEXT CHECK(activity IN('practice','conversation')),
  reason_json TEXT,                -- {text, observation_id, quote, date} — one cited fact
  score REAL, rank INT, status TEXT CHECK(status IN('open','accepted','skipped','done','expired')), expires_at TEXT);
-- Consent for a future non-loopback conversation provider (ADR-023 postponed; do not add Gemini): app_setting row (user_id, key 'consent.<role>.<provider>', value_json {granted_at, revoked_at}). No new table.

-- P4 (migration 010, ADR-027; gate 2 approved 2026-12-11; applied by T-088) ---
-- session.mode gains 'timed_talk'. session.scenario_id TEXT NULL.
-- Migration 012 (ADR-035): session.mode also allows 'guided_talk'.
-- recommendation.activity gains 'lexicon'. recommendation.lexicon_item_id INT NULL.
-- practice_run.lexicon_item_id INT NULL.
CREATE TABLE lexicon_item(
  id INTEGER PRIMARY KEY, user_id INT NOT NULL, lemma TEXT NOT NULL,  -- lemma or normalised gap phrase
  status TEXT CHECK(status IN('proposed','learning','used_unprompted','established','skipped')),
  source TEXT CHECK(source IN('gap','above_level')),
  source_turn_id INT, source_session_id INT, zipf REAL, cefr_band TEXT,
  skip_count INT NOT NULL DEFAULT 0,
  fsrs_due TEXT, fsrs_stability REAL, fsrs_difficulty REAL, fsrs_state INT,
  fsrs_reps INT NOT NULL DEFAULT 0, last_review TEXT, established_at TEXT, created_at TEXT NOT NULL,
  UNIQUE(user_id, lemma));
CREATE TABLE lexicon_event(
  id INTEGER PRIMARY KEY, user_id INT NOT NULL,
  lexicon_item_id INT NOT NULL REFERENCES lexicon_item(id) ON DELETE CASCADE,
  session_id INT, turn_id INT,
  kind TEXT CHECK(kind IN('proposed','kept','skipped','review','qualifying_use')),
  ts TEXT NOT NULL, detail_json TEXT);
CREATE TABLE scenario_result(
  id INTEGER PRIMARY KEY, user_id INT NOT NULL, session_id INT NOT NULL,
  scenario_id TEXT NOT NULL, goal_id TEXT NOT NULL, met INT NOT NULL, quote TEXT,
  UNIQUE(session_id, goal_id));
CREATE TABLE timed_talk(
  id INTEGER PRIMARY KEY, user_id INT NOT NULL, session_id INT NOT NULL UNIQUE,
  prompt_id TEXT NOT NULL, target_s INT NOT NULL CHECK(target_s IN(60,90,120)),
  word_count INT, fillers_per_100 REAL, markers_json TEXT, retell_of_session_id INT, created_at TEXT NOT NULL);
CREATE TABLE weekly_summary(
  id INTEGER PRIMARY KEY, user_id INT NOT NULL, week_start TEXT NOT NULL,
  facts_json TEXT NOT NULL, prose TEXT,
  prose_source TEXT CHECK(prose_source IN('llm','template')),
  UNIQUE(user_id, week_start));
```
`mastery_state` and `recommendation` can be dropped and recomputed at any time; observations are never mutated except `status` (via dispute/promotion), with every status change logged in `detail_json.history`. Lexicon rows are not observations. FSRS columns stay null while status is `proposed` or `skipped`.
**Migration 010 (down drops the new tables and columns; observations untouched):** the five tables above, indexes on `user_id`, `session.scenario_id`, the `timed_talk` mode, `recommendation.activity` including `lexicon`, and the two `lexicon_item_id` columns. No better-way table (ADR-028).
**P2 observation fields (no new columns):** exercise observations put `{practice_run_id, item_id, attempt_id, ladder_rung, card_version}` in `detail_json`; detector `correct_use` puts `{opportunity_rule, card_version, span_agree, votes_unchanged}`; nudge-derived evidence puts `{nudge_coach_idx, due}`. The fold reads `card_version` to apply doc 05 §13.
**Migrations:** 008 = `turn.text_live` (nullable; old rows NULL → history falls back to `text_display`). 009 = P2 tables above + `concept.card_path` + indexes `(user_id, concept_id)` on `mastery_state`, `mastery_history`, `practice_run`, `recommendation`. 010 = P4 tables in the sketch above (gate 2 approved 2026-12-11; applied by T-088). **011 (ADR-029, T-102):** nullable `user.password_hash` for email/password accounts (`auth_subject` = `password:` + normalized email). Down-migrations drop them; observations are untouched, so `rebuild_mastery` recreates state.

## 3. File layout (outside the repo)
```
~/.local/share/english_coach/
  audio/<session_id>/<turn_idx>.wav       # learner audio (P1; removed under ADR-024)
  tmp/audio/<session_id>/<turn_idx>.wav   # ADR-024: temp, deleted when the job ends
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
**Temp-audio rule (ADR-024, accepted 2026-12-10, option A; T-076).** This replaces the retention paragraph above.
| Audio | Where | Deleted when | If deletion is missed |
|---|---|---|---|
| Conversation turn WAV | `tmp/audio/<session_id>/<turn_idx>.wav` (local) · `tmp/audio/<user>/<session>/<idx>.wav` (hosted bucket) | that session's `analyze_session` job reaches `done`, `failed` (last attempt) or `cancelled`; session delete; delete-all; delete my account | sweep deletes temp audio older than `ENGLISH_COACH_TEMP_AUDIO_TTL_S` (86400 `[E]`); hosted bucket lifecycle rule on `tmp/` (2 days `[E]`, operator runbook) |
| Practice spoken clip | same prefix, `practice/<run_id>/<attempt_id>.wav` | end of the attempt request (after scoring), success or error | same sweep |
`turn.audio_path` keeps the temp path while the file exists and is set NULL on deletion. No coach audio is stored (unchanged). `audio_retention_days` is removed from `config/app.yaml`; if present it is ignored with one warning. Storage bound: one session's learner speech ≈ 1.9 MB/min `[E]` for the job's duration (session 18 job 579 s `[M]`). Existing archived WAVs: deleted by the first sweep after upgrade (owner, 2026-12-10).

## 4. Derived-state rebuild
`rebuild_mastery(concept_id|all)`: fold observations (status=confirmed, ts order) with weights, decay, thresholds from `config/mastery.yaml`; deterministic; used in tests (simulated learners) and when thresholds change (history rows record `config_version`).

## 5. Data lifecycle
Create (turn/obs/jobs) → derive (mastery/recommendations/review) → export (JSON + audio zip) → delete (session cascade; "delete everything" wipes DB + audio dir after confirmation). **Under ADR-024:** export = `data.json` only (adds P2 rows: `practice_run`, `attempt`, personal `exercise_item`, `mastery_state`, `mastery_history`, `recommendation`; P4 rows when 010 has run: `lexicon_item`, `lexicon_event`, `scenario_result`, `timed_talk`, `weekly_summary`; no audio, temp audio is never exported); session delete (still 409 while its job is queued or running), delete-all (stops the runner first, unchanged) and delete-my-account also delete temp audio. No data leaves the machine; backups are the owner's responsibility (documented `scripts/backup`).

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
