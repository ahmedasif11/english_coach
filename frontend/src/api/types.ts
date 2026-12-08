export type ModelRoleHealth = {
  loaded: boolean;
  refcount: number;
  est_rss_mb: number;
  last_used: number;
};

export type ModelsHealth = {
  profile?: string;
  budget_mb?: number;
  charged_mb?: number;
  roles?: Record<string, ModelRoleHealth>;
};

export type DeploymentProfile = "local-offline" | "hosted";

export type HealthResponse = {
  status: "ok";
  profile: DeploymentProfile;
  providers: Record<string, string>;
  version: string;
  models: ModelsHealth;
  jobs: { queued?: number; running?: number | null };
};

export type ProfileResponse = {
  display_name: string | null;
  l1: string | null;
  target_accent: string | null;
  goals: string[];
  interests: string[];
  self_level: string | null;
  level_estimate: string | null;
  available_min_per_day: number | null;
  settings: Record<string, unknown>;
  updated_at: string | null;
};

export type ProfileUpdate = {
  display_name?: string | null;
  l1?: string | null;
  target_accent?: string | null;
  goals?: string[];
  interests?: string[];
  self_level?: string | null;
  available_min_per_day?: number | null;
};

export type SessionCreateResponse = {
  id: number;
  ws_url: string;
};

export type SessionEndResponse = {
  session_id: number;
  status: "analyzing";
  job_id: number;
};

export type SessionSummary = {
  id: number;
  mode: string | null;
  scenario: string | null;
  concept_id: string | null;
  started_at: string | null;
  ended_at: string | null;
  status: string | null;
};

export type SessionListResponse = {
  sessions: SessionSummary[];
  limit: number;
  offset: number;
};

export type ReviewV1FocusExample = {
  observation_id?: number;
  turn_id?: number | null;
  turn_idx?: number;
  sentence?: string;
  corrected?: string | null;
  audio?: boolean;
};

export type ReviewV1FocusItem = {
  label?: string;
  why?: string;
  count?: number;
  examples?: ReviewV1FocusExample[];
};

export type ReviewV1Content = {
  version: string;
  session?: {
    duration_ms?: number;
    words?: number;
  };
  notices?: string[];
  summary?: { text?: string; source?: string };
  focus?: ReviewV1FocusItem[];
  also_noticed?: Array<{ label?: string; count?: number }>;
  positives?: Array<{ text?: string }>;
  fluency?: {
    this?: Record<string, number | null | undefined>;
    baseline?: Record<string, number | null | undefined>;
    baseline_sessions?: number;
  };
  vocab?: { new_words?: Array<{ word?: string }> };
};

export type ReviewResponse = {
  session_id: number;
  status: string | null;
  content: ReviewV1Content;
  generated_at: string | null;
};

export type JobView = {
  id: number;
  type: string;
  status: string;
  attempts: number;
  error: string | null;
  payload: Record<string, unknown>;
  created_at: string | null;
  started_at: string | null;
  finished_at: string | null;
};

export type ObservationDisputeReason = "not_an_error" | "did_not_say" | "asr_wrong" | "other";

export type ObservationDisputeBody = {
  reason: ObservationDisputeReason;
  note?: string | null;
};

export type ObservationDisputeResponse = {
  observation_id: number;
  dispute_id: number;
  status: "disputed";
};

export type VoiceState = "listening" | "transcribing" | "thinking" | "speaking" | "idle";

export type MetricsFrame = {
  t: "metrics";
  turn: number;
  asr_ms: number | null;
  llm_first_ms: number | null;
  tts_first_ms: number | null;
  total_ms: number;
};

export type ProfileFact = {
  id: number;
  key: string;
  value: string;
  pinned: boolean;
  source_turn_id: number | null;
  confidence: number;
  updated_at: string;
};

export type ProfileFactListResponse = {
  facts: ProfileFact[];
};

export type ProfileFactCreateBody = {
  key: string;
  value: string;
  pinned: boolean;
};

export type ProfileFactPatchBody = {
  value: string;
  pinned: boolean;
};

export type DeleteAllDataBody = {
  confirm: "DELETE";
};

export type ExportDownload = {
  blob: Blob;
  filename: string;
};

export type TokenResponse = {
  access_token: string;
  refresh_token: string;
  expires_in: number;
  token_type: string;
};

export type WsTicketResponse = {
  ticket: string;
  expires_in: number;
};

export type AudioSignedUrlResponse = {
  url: string;
  expires_in: number;
};
