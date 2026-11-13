export type HealthResponse = {
  status: "ok";
  offline: true;
  version: string;
  models: Record<string, unknown>;
  jobs: Record<string, unknown>;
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
