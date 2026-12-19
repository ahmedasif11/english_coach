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

export type MeResponse = {
  display_email: string | null;
  auth_kind: "password" | "google";
  created_at: string;
};

export type PatchMeBody = {
  display_email: string;
  current_password: string;
};

export type ChangePasswordBody = {
  current_password: string;
  new_password: string;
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

export type SessionCreateBody = {
  mode: "conversation" | "baseline" | "practice" | "timed_talk" | "guided_talk";
  scenario_id?: string;
  level?: "easier" | "default" | "harder";
  prompt_id?: string;
  duration_s?: number;
  replace_active?: "abandon";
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

export type ReviewV1PractiseLink = {
  concept_id: string;
  observation_id: number;
};

export type ReviewV1FocusItem = {
  label?: string;
  why?: string;
  count?: number;
  concept_id?: string;
  practise?: ReviewV1PractiseLink | null;
  examples?: ReviewV1FocusExample[];
};

export type ReviewV1LexiconCandidate = {
  id: number;
  lemma: string;
  source?: string | null;
  cefr_band?: string | null;
  zipf?: number | null;
};

export type ReviewV1ScenarioGoal = {
  id: string;
  met: boolean;
  quote?: string | null;
};

export type ReviewV1Marker = {
  id: string;
  present: boolean;
  quote?: string | null;
};

export type ReviewV1RetellDelta = {
  word_count: number;
  fillers_per_100: number;
  markers_gained: string[];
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
  lexicon_candidates?: ReviewV1LexiconCandidate[];
  lexicon_nudges?: Array<{ lemma: string }>;
  scenario_goals?: ReviewV1ScenarioGoal[];
  markers?: ReviewV1Marker[];
  retell_delta?: ReviewV1RetellDelta;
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

export type PlanReason = {
  text: string;
  observation_id?: number | null;
  quote?: string | null;
  date?: string | null;
};

export type PlanItem = {
  id: number;
  activity: string;
  concept_id?: string | null;
  lexicon_item_id?: number | null;
  title: string;
  reason: PlanReason;
  est_min: number;
  status: string;
};

export type TodayPlanResponse = {
  plan_date: string;
  items: PlanItem[];
};

export type LearnerMasteryRow = {
  concept_id: string;
  title: string;
  state: string;
  regressed: boolean;
  card_reviewed: boolean;
  n_eff?: number | null;
  last_evidence_at?: string | null;
};

export type LearnerMetricsDay = {
  date: string;
  words: number;
  minutes: number;
  errors_per_100w: number;
};

export type LearnerMetricsResponse = {
  sessions: LearnerMetricsDay[];
  practice_minutes: number;
};

export type PracticeRunCreatedResponse = {
  run_id: number;
  session_id: number;
  stage: string;
};

export type PracticeRunCreateBody = {
  concept_id?: string;
  lexicon_item_id?: number;
  source_observation_id?: number | null;
  recommendation_id?: number | null;
  replace_active?: "abandon";
};

export type LexiconItem = {
  id: number;
  lemma: string;
  status: string;
  source?: string | null;
  cefr_band?: string | null;
  zipf?: number | null;
  fsrs_due?: string | null;
};

export type ScenarioCatalogEntry = {
  id: string;
  title: string;
  reviewed_by_owner: boolean;
  goals: Array<{ id: string; text: string }>;
  steer: string;
  level_steers: { easier: string; default: string; harder: string };
};

export type WeeklySummaryFacts = {
  minutes: number;
  sessions: number;
  words: number;
  grammar_state_changes: Array<{
    concept_id: string;
    rule: string;
    from_state?: string | null;
    to_state?: string | null;
  }>;
  lexicon_kept: { count: number; lemmas: string[] };
  lexicon_established: { count: number; lemmas: string[] };
  top_grammar_category?: { category_id: string; count: number } | null;
  next_focus?: { activity: string; title: string; reason: string } | null;
};

export type WeeklySummaryResponse = {
  week_start: string;
  facts: WeeklySummaryFacts;
  prose: string;
  prose_source: "llm" | "template";
};

export type PracticeRunProgress = {
  done: number;
  total: number;
};

export type PracticeRunStatus = {
  stage: string;
  progress: PracticeRunProgress;
  scaffold_level?: string | null;
  card_reviewed: boolean;
  verdict?: "improving" | "needs_more" | null;
  can_go_back?: boolean;
};

export type PracticeFeedback = {
  kind: "prompt" | "hint" | "explicit";
  text: string;
};

export type PracticeAttemptResponse = {
  outcome: string;
  rung?: number;
  credit?: number;
  feedback?: PracticeFeedback;
  you_said?: string;
  next: "retry" | "advance";
};

export type PracticeDiagnoseStep = {
  kind: "diagnose";
  evidence: Array<Record<string, unknown>>;
};

export type PracticeTeachStep = {
  kind: "teach";
  sections: Record<string, unknown>;
};

export type PracticeNoticingStep = {
  kind: "noticing";
  pairs: Array<{ original_text: string; corrected_text: string }>;
};

export type PracticeItemStep = {
  kind: "item";
  item_id: number;
  type: string;
  prompt: string;
  spoken: boolean;
  instructions?: string;
  incorrect_sentence?: string;
  choices?: Array<{ text: string }>;
};

export type PracticeVerdictStep = {
  kind: "verdict";
  verdict: "improving" | "needs_more";
  evidence: Array<Record<string, unknown>>;
};

export type PracticeAbandonedStep = {
  kind: "abandoned";
  stage: "abandoned";
};

export type PracticeStep =
  | PracticeDiagnoseStep
  | PracticeTeachStep
  | PracticeNoticingStep
  | PracticeItemStep
  | PracticeVerdictStep
  | PracticeAbandonedStep;
