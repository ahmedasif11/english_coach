// Generated from contracts/openapi.v1.json — do not edit.

export const PATH_API_V1_AUDIO_TURN_ID = "/api/v1/audio/{turn_id}";
export const PATH_API_V1_AUDIO_TURN_ID_FILE = "/api/v1/audio/{turn_id}/file";
export const PATH_API_V1_AUTH_GOOGLE = "/api/v1/auth/google";
export const PATH_API_V1_AUTH_LOGOUT = "/api/v1/auth/logout";
export const PATH_API_V1_AUTH_REFRESH = "/api/v1/auth/refresh";
export const PATH_API_V1_AUTH_WS-TICKET = "/api/v1/auth/ws-ticket";
export const PATH_API_V1_DATA = "/api/v1/data";
export const PATH_API_V1_EXPORT = "/api/v1/export";
export const PATH_API_V1_HEALTH = "/api/v1/health";
export const PATH_API_V1_HEALTH_READY = "/api/v1/health/ready";
export const PATH_API_V1_JOBS_JOB_ID = "/api/v1/jobs/{job_id}";
export const PATH_API_V1_ME = "/api/v1/me";
export const PATH_API_V1_META = "/api/v1/meta";
export const PATH_API_V1_OBSERVATIONS_OBSERVATION_ID_DISPUTE = "/api/v1/observations/{observation_id}/dispute";
export const PATH_API_V1_PROFILE = "/api/v1/profile";
export const PATH_API_V1_PROFILE_FACTS = "/api/v1/profile/facts";
export const PATH_API_V1_PROFILE_FACTS_FACT_ID = "/api/v1/profile/facts/{fact_id}";
export const PATH_API_V1_SESSIONS = "/api/v1/sessions";
export const PATH_API_V1_SESSIONS_SESSION_ID = "/api/v1/sessions/{session_id}";
export const PATH_API_V1_SESSIONS_SESSION_ID_END = "/api/v1/sessions/{session_id}/end";
export const PATH_API_V1_SESSIONS_SESSION_ID_REVIEW = "/api/v1/sessions/{session_id}/review";
export const PATH_API_V1_SESSIONS_SESSION_ID_TURNS = "/api/v1/sessions/{session_id}/turns";

export type HTTPValidationError = {
  detail?: ValidationError[];
};

export type HealthReadyResponse = {
  ready: boolean;
  reason?: unknown;
};

export type HealthResponse = {
  jobs: Record<string, unknown>;
  models: Record<string, unknown>;
  profile: string;
  providers: Record<string, unknown>;
  status: string;
  version: string;
};

export type JobView = {
  attempts: number;
  created_at?: unknown;
  error?: unknown;
  finished_at?: unknown;
  id: number;
  payload?: Record<string, unknown>;
  started_at?: unknown;
  status: string;
  type: string;
};

export type MetaResponse = {
  audio_in?: string[];
  audio_out?: string[];
  features?: MetaFeatures;
  min_client_version?: string;
  protocol?: number;
  voices: string[];
};

export type ObservationDisputeResponse = {
  dispute_id: number;
  observation_id: number;
  status?: string;
};

export type ProfileFactListResponse = {
  facts: ProfileFactResponse[];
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

export type ProfileResponse = {
  available_min_per_day?: unknown;
  display_name?: unknown;
  goals?: string[];
  interests?: string[];
  l1?: unknown;
  level_estimate?: unknown;
  self_level?: unknown;
  settings?: Record<string, unknown>;
  target_accent?: unknown;
  updated_at?: unknown;
};

export type SessionCreatedResponse = {
  id: number;
  ws_url: string;
};

export type SessionEndResponse = {
  job_id: number;
  session_id: number;
  status: string;
};

export type SessionListResponse = {
  limit: number;
  offset: number;
  sessions: SessionSummary[];
};

export type SessionSummary = {
  concept_id?: unknown;
  ended_at?: unknown;
  id: number;
  mode?: unknown;
  scenario?: unknown;
  started_at?: unknown;
  status?: unknown;
};

export type TokenResponse = {
  access_token: string;
  expires_in: number;
  refresh_token: string;
  token_type?: string;
};

export type TurnUploadResponse = {
  audio_path: string;
  duration_ms: number;
  id: number;
  idx: number;
};

export type WsTicketResponse = {
  expires_in: number;
  ticket: string;
};
