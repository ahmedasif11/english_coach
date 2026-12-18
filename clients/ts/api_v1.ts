// Generated from contracts/openapi.v1.json — do not edit.

export const PATH_API_V1_AUDIO_TURN_ID = "/api/v1/audio/{turn_id}";
export const PATH_API_V1_AUDIO_TURN_ID_FILE = "/api/v1/audio/{turn_id}/file";
export const PATH_API_V1_AUTH_GOOGLE = "/api/v1/auth/google";
export const PATH_API_V1_AUTH_LOGIN = "/api/v1/auth/login";
export const PATH_API_V1_AUTH_LOGOUT = "/api/v1/auth/logout";
export const PATH_API_V1_AUTH_PASSWORD = "/api/v1/auth/password";
export const PATH_API_V1_AUTH_REFRESH = "/api/v1/auth/refresh";
export const PATH_API_V1_AUTH_REGISTER = "/api/v1/auth/register";
export const PATH_API_V1_AUTH_WS_TICKET = "/api/v1/auth/ws-ticket";
export const PATH_API_V1_DATA = "/api/v1/data";
export const PATH_API_V1_EXPORT = "/api/v1/export";
export const PATH_API_V1_HEALTH = "/api/v1/health";
export const PATH_API_V1_HEALTH_READY = "/api/v1/health/ready";
export const PATH_API_V1_JOBS_JOB_ID = "/api/v1/jobs/{job_id}";
export const PATH_API_V1_LEARNER_CONCEPTS_CONCEPT_ID = "/api/v1/learner/concepts/{concept_id}";
export const PATH_API_V1_LEARNER_MASTERY = "/api/v1/learner/mastery";
export const PATH_API_V1_LEARNER_METRICS = "/api/v1/learner/metrics";
export const PATH_API_V1_LEXICON = "/api/v1/lexicon";
export const PATH_API_V1_LEXICON_ITEM_ID_KEEP = "/api/v1/lexicon/{item_id}/keep";
export const PATH_API_V1_LEXICON_ITEM_ID_SKIP = "/api/v1/lexicon/{item_id}/skip";
export const PATH_API_V1_ME = "/api/v1/me";
export const PATH_API_V1_ME_USAGE = "/api/v1/me/usage";
export const PATH_API_V1_META = "/api/v1/meta";
export const PATH_API_V1_OBSERVATIONS_OBSERVATION_ID_DISPUTE = "/api/v1/observations/{observation_id}/dispute";
export const PATH_API_V1_PLAN_ITEMS_ITEM_ID_ACCEPT = "/api/v1/plan/items/{item_id}/accept";
export const PATH_API_V1_PLAN_ITEMS_ITEM_ID_SKIP = "/api/v1/plan/items/{item_id}/skip";
export const PATH_API_V1_PLAN_TODAY = "/api/v1/plan/today";
export const PATH_API_V1_PRACTICE_CONCEPTS = "/api/v1/practice/concepts";
export const PATH_API_V1_PRACTICE_CONCEPTS_CONCEPT_ID_CARD = "/api/v1/practice/concepts/{concept_id}/card";
export const PATH_API_V1_PRACTICE_RUNS = "/api/v1/practice/runs";
export const PATH_API_V1_PRACTICE_RUNS_RUN_ID = "/api/v1/practice/runs/{run_id}";
export const PATH_API_V1_PRACTICE_RUNS_RUN_ID_ADVANCE = "/api/v1/practice/runs/{run_id}/advance";
export const PATH_API_V1_PRACTICE_RUNS_RUN_ID_ATTEMPTS = "/api/v1/practice/runs/{run_id}/attempts";
export const PATH_API_V1_PRACTICE_RUNS_RUN_ID_END = "/api/v1/practice/runs/{run_id}/end";
export const PATH_API_V1_PRACTICE_RUNS_RUN_ID_NEXT = "/api/v1/practice/runs/{run_id}/next";
export const PATH_API_V1_PROFILE = "/api/v1/profile";
export const PATH_API_V1_PROFILE_FACTS = "/api/v1/profile/facts";
export const PATH_API_V1_PROFILE_FACTS_FACT_ID = "/api/v1/profile/facts/{fact_id}";
export const PATH_API_V1_SCENARIOS = "/api/v1/scenarios";
export const PATH_API_V1_SESSIONS = "/api/v1/sessions";
export const PATH_API_V1_SESSIONS_SESSION_ID = "/api/v1/sessions/{session_id}";
export const PATH_API_V1_SESSIONS_SESSION_ID_ABANDON = "/api/v1/sessions/{session_id}/abandon";
export const PATH_API_V1_SESSIONS_SESSION_ID_END = "/api/v1/sessions/{session_id}/end";
export const PATH_API_V1_SESSIONS_SESSION_ID_REVIEW = "/api/v1/sessions/{session_id}/review";
export const PATH_API_V1_SESSIONS_SESSION_ID_TURNS = "/api/v1/sessions/{session_id}/turns";
export const PATH_API_V1_SUMMARY_WEEK = "/api/v1/summary/week";

export type LearnerConceptQuote = {
  date?: unknown;
  kind?: unknown;
  source?: unknown;
  status?: unknown;
  text: string;
};

export type LearnerMetricsDay = {
  date: string;
  errors_per_100w: number;
  minutes: number;
  words: number;
};

export type MetaFeatures = {
  practice?: boolean;
  pronunciation?: boolean;
};

export type PlanItemView = {
  activity: string;
  concept_id?: unknown;
  est_min: number;
  id: number;
  lexicon_item_id?: unknown;
  reason: PlanReasonView;
  status: string;
  title: string;
};

export type PlanReasonView = {
  date?: unknown;
  observation_id?: unknown;
  quote?: unknown;
  text: string;
};

export type PracticeRunProgress = {
  done: number;
  total: number;
};

export type ProfileFactResponse = {
  confidence: number;
  id: number;
  key: string;
  pinned: boolean;
  source_turn_id?: unknown;
  updated_at: string;
  value: string;
};

export type SessionSummary = {
  concept_id?: unknown;
  ended_at?: unknown;
  id: number;
  mode?: unknown;
  scenario?: unknown;
  scenario_id?: unknown;
  started_at?: unknown;
  status?: unknown;
  topic_id?: unknown;
};

export type ValidationError = {
  ctx?: Record<string, unknown>;
  input?: unknown;
  loc: unknown[];
  msg: string;
  type: string;
};

export type WeeklyGrammarStateChange = {
  concept_id: string;
  from_state?: unknown;
  rule: string;
  to_state?: unknown;
};

export type WeeklyLexiconCount = {
  count: number;
  lemmas?: string[];
};

export type WeeklySummaryFacts = {
  grammar_state_changes?: WeeklyGrammarStateChange[];
  lexicon_established: WeeklyLexiconCount;
  lexicon_kept: WeeklyLexiconCount;
  minutes: number;
  next_focus?: unknown;
  sessions: number;
  top_grammar_category?: unknown;
  words: number;
};
