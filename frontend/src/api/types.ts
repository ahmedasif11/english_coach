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

export type HealthResponse = {
  status: "ok";
  offline: true;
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
  id: string;
  ws_url: string;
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
