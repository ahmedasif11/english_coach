import {
  PATH_API_V1_AUDIO_TURN_ID,
  PATH_API_V1_AUTH_GOOGLE,
  PATH_API_V1_AUTH_LOGIN,
  PATH_API_V1_AUTH_LOGOUT,
  PATH_API_V1_AUTH_PASSWORD,
  PATH_API_V1_AUTH_REFRESH,
  PATH_API_V1_AUTH_REGISTER,
  PATH_API_V1_AUTH_WS_TICKET,
  PATH_API_V1_DATA,
  PATH_API_V1_EXPORT,
  PATH_API_V1_HEALTH,
  PATH_API_V1_JOBS_JOB_ID,
  PATH_API_V1_LEXICON,
  PATH_API_V1_LEXICON_ITEM_ID_KEEP,
  PATH_API_V1_LEXICON_ITEM_ID_SKIP,
  PATH_API_V1_LEARNER_MASTERY,
  PATH_API_V1_LEARNER_METRICS,
  PATH_API_V1_ME,
  PATH_API_V1_META,
  PATH_API_V1_PLAN_ITEMS_ITEM_ID_ACCEPT,
  PATH_API_V1_PLAN_ITEMS_ITEM_ID_SKIP,
  PATH_API_V1_PLAN_TODAY,
  PATH_API_V1_PRACTICE_RUNS,
  PATH_API_V1_PRACTICE_RUNS_RUN_ID,
  PATH_API_V1_PRACTICE_RUNS_RUN_ID_ADVANCE,
  PATH_API_V1_PRACTICE_RUNS_RUN_ID_ATTEMPTS,
  PATH_API_V1_PRACTICE_RUNS_RUN_ID_END,
  PATH_API_V1_PRACTICE_RUNS_RUN_ID_NEXT,
  PATH_API_V1_OBSERVATIONS_OBSERVATION_ID_DISPUTE,
  PATH_API_V1_PROFILE,
  PATH_API_V1_PROFILE_FACTS,
  PATH_API_V1_PROFILE_FACTS_FACT_ID,
  PATH_API_V1_SESSIONS,
  PATH_API_V1_SESSIONS_SESSION_ID,
  PATH_API_V1_SCENARIOS,
  PATH_API_V1_SESSIONS_SESSION_ID_END,
  PATH_API_V1_SESSIONS_SESSION_ID_REVIEW,
  PATH_API_V1_SUMMARY_WEEK,
} from "../../../clients/ts/api_v1";
import {
  apiBaseUrl,
  clearAuthStorage,
  getAccessToken,
  isHostedBuild,
  notifyAuthRequired,
  readRefreshToken,
  readToken,
  setAccessToken,
  storeRefreshToken,
} from "@/api/token";
import type {
  AudioSignedUrlResponse,
  ChangePasswordBody,
  DeleteAllDataBody,
  ExportDownload,
  HealthResponse,
  JobView,
  LexiconItem,
  LearnerMasteryRow,
  LearnerMetricsResponse,
  MeResponse,
  ObservationDisputeBody,
  ObservationDisputeResponse,
  PlanItem,
  PracticeAttemptResponse,
  PracticeRunCreateBody,
  PracticeRunCreatedResponse,
  PracticeRunStatus,
  PracticeStep,
  TodayPlanResponse,
  WeeklySummaryResponse,
  ProfileFact,
  ProfileFactCreateBody,
  ProfileFactListResponse,
  ProfileFactPatchBody,
  PatchMeBody,
  ProfileResponse,
  ProfileUpdate,
  ReviewResponse,
  ScenarioCatalogEntry,
  SessionCreateBody,
  SessionCreateResponse,
  SessionEndResponse,
  SessionListResponse,
  TokenResponse,
  WsTicketResponse,
} from "@/api/types";

export class ApiError extends Error {
  override readonly name = "ApiError";

  readonly status: number;
  readonly code: string;
  readonly retryable: boolean;
  readonly extras?: Record<string, unknown>;

  constructor(
    status: number,
    code: string,
    message: string,
    retryable: boolean,
    extras?: Record<string, unknown>,
  ) {
    super(message);
    this.status = status;
    this.code = code;
    this.retryable = retryable;
    this.extras = extras;
  }
}

export function fillApiPath(template: string, params: Record<string, string | number>): string {
  return Object.entries(params).reduce(
    (path, [key, value]) => path.replace(`{${key}}`, encodeURIComponent(String(value))),
    template,
  );
}

export function restUrl(path: string): string {
  const base = apiBaseUrl();
  return base ? `${base}${path}` : path;
}

export function resolveWsUrl(wsUrl: string): string {
  if (/^wss?:\/\//i.test(wsUrl)) {
    return wsUrl;
  }
  const base = apiBaseUrl();
  if (base) {
    const wsBase = base.replace(/^http:\/\//i, "ws://").replace(/^https:\/\//i, "wss://");
    return `${wsBase}${wsUrl.startsWith("/") ? wsUrl : `/${wsUrl}`}`;
  }
  if (typeof window === "undefined") {
    return wsUrl;
  }
  const proto = window.location.protocol === "https:" ? "wss:" : "ws:";
  return `${proto}//${window.location.host}${wsUrl.startsWith("/") ? wsUrl : `/${wsUrl}`}`;
}

function pathOpenWithoutAuth(method: string, path: string): boolean {
  if (method === "GET") {
    return path === PATH_API_V1_HEALTH || path === PATH_API_V1_META;
  }
  if (method === "POST") {
    return (
      path === PATH_API_V1_AUTH_REGISTER ||
      path === PATH_API_V1_AUTH_LOGIN ||
      path === PATH_API_V1_AUTH_REFRESH ||
      path === PATH_API_V1_AUTH_LOGOUT ||
      path === PATH_API_V1_AUTH_GOOGLE
    );
  }
  return false;
}

function apiErrorExtras(body: Record<string, unknown>): Record<string, unknown> | undefined {
  const extras: Record<string, unknown> = {};
  for (const [key, value] of Object.entries(body)) {
    if (key !== "error") {
      extras[key] = value;
    }
  }
  return Object.keys(extras).length > 0 ? extras : undefined;
}

function parseApiError(status: number, body: unknown): ApiError {
  if (
    typeof body === "object" &&
    body !== null &&
    "error" in body &&
    typeof (body as { error: unknown }).error === "object" &&
    (body as { error: unknown }).error !== null
  ) {
    const record = body as Record<string, unknown>;
    const err = record.error as { code?: string; message?: string; retryable?: boolean };
    return new ApiError(
      status,
      err.code ?? `HTTP_${status}`,
      err.message ?? "Request failed",
      Boolean(err.retryable),
      apiErrorExtras(record),
    );
  }
  return new ApiError(status, `HTTP_${status}`, "Request failed", false);
}

async function readJson(response: Response): Promise<unknown> {
  const text = await response.text();
  if (!text) {
    return null;
  }
  try {
    return JSON.parse(text) as unknown;
  } catch {
    return text;
  }
}

function authHeaders(): Headers {
  const headers = new Headers();
  const access = getAccessToken();
  if (access) {
    headers.set("Authorization", `Bearer ${access}`);
  } else if (!isHostedBuild()) {
    headers.set("X-Coach-Token", readToken());
  }
  return headers;
}

let refreshInFlight: Promise<void> | null = null;

async function refreshAccessToken(): Promise<void> {
  if (refreshInFlight) {
    await refreshInFlight;
    return;
  }
  const refreshToken = readRefreshToken();
  if (!refreshToken) {
    throw new ApiError(401, "UNAUTHORIZED", "Not signed in", false);
  }
  refreshInFlight = (async () => {
    let response: Response;
    try {
      response = await fetch(restUrl(PATH_API_V1_AUTH_REFRESH), {
        method: "POST",
        headers: {
          Accept: "application/json",
          "Content-Type": "application/json",
        },
        body: JSON.stringify({ refresh_token: refreshToken }),
      });
    } catch {
      throw new ApiError(0, "NETWORK", "Network request failed", true);
    }
    const body = await readJson(response);
    if (!response.ok) {
      throw parseApiError(response.status, body);
    }
    const tokens = body as TokenResponse;
    setAccessToken(tokens.access_token);
    storeRefreshToken(tokens.refresh_token);
  })();
  try {
    await refreshInFlight;
  } finally {
    refreshInFlight = null;
  }
}

type RequestOptions = {
  idempotencyKey?: string;
  skipAuth?: boolean;
  retried?: boolean;
};

async function exchange(
  path: string,
  init: RequestInit = {},
  options: RequestOptions = {},
): Promise<{ status: number; body: unknown }> {
  const method = (init.method ?? "GET").toUpperCase();
  const headers = new Headers(init.headers);
  if (!options.skipAuth && !pathOpenWithoutAuth(method, path)) {
    for (const [key, value] of authHeaders().entries()) {
      if (!headers.has(key)) {
        headers.set(key, value);
      }
    }
  }
  if (options.idempotencyKey) {
    headers.set("Idempotency-Key", options.idempotencyKey);
  }
  if (!headers.has("Accept")) {
    headers.set("Accept", "application/json");
  }
  if (
    init.body &&
    typeof init.body === "string" &&
    !headers.has("Content-Type")
  ) {
    headers.set("Content-Type", "application/json");
  }

  let response: Response;
  try {
    response = await fetch(restUrl(path), { ...init, method, headers });
  } catch {
    throw new ApiError(0, "NETWORK", "Network request failed", true);
  }

  const body = await readJson(response);
  return { status: response.status, body };
}

async function request<T>(path: string, init: RequestInit = {}, options: RequestOptions = {}): Promise<T> {
  const method = (init.method ?? "GET").toUpperCase();
  const { status, body } = await exchange(path, init, options);
  if (status >= 200 && status < 300) {
    return body as T;
  }
  if (
    status === 401 &&
    readRefreshToken() &&
    !options.skipAuth &&
    !pathOpenWithoutAuth(method, path) &&
    !options.retried
  ) {
    try {
      await refreshAccessToken();
      return request<T>(path, init, { ...options, retried: true });
    } catch {
      clearAuthStorage();
      notifyAuthRequired();
    }
  }
  throw parseApiError(status, body);
}

export function apiGet<T>(path: string): Promise<T> {
  return request<T>(path, { method: "GET" });
}

export function apiPut<T>(path: string, json: unknown): Promise<T> {
  return request<T>(path, {
    method: "PUT",
    body: JSON.stringify(json),
  });
}

export function apiPost<T>(path: string, json: unknown, options?: Pick<RequestOptions, "idempotencyKey">): Promise<T> {
  return request<T>(path, {
    method: "POST",
    body: JSON.stringify(json),
  }, options);
}

export function apiPatch<T>(path: string, json: unknown): Promise<T> {
  return request<T>(path, {
    method: "PATCH",
    body: JSON.stringify(json),
  });
}

export function apiDelete<T>(path: string, json?: unknown): Promise<T> {
  const init: RequestInit = { method: "DELETE" };
  if (json !== undefined) {
    init.body = JSON.stringify(json);
  }
  return request<T>(path, init);
}

function exportFilenameFromDisposition(header: string | null): string | null {
  if (!header) {
    return null;
  }
  const quoted = /filename="([^"]+)"/i.exec(header);
  const bare = /filename=([^\s;]+)/i.exec(header);
  const name = (quoted?.[1] ?? bare?.[1] ?? "").trim();
  if (!name) {
    return null;
  }
  if (/^english_coach_export(?:_[^/\\]+)?\.zip$/i.test(name)) {
    return name;
  }
  return null;
}

function newIdempotencyKey(): string {
  const alphabet = "ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789-_";
  const length = 32;
  const bytes = new Uint8Array(length);
  crypto.getRandomValues(bytes);
  let key = "";
  for (let i = 0; i < length; i += 1) {
    key += alphabet[bytes[i]! % alphabet.length]!;
  }
  return key;
}

export function getHealth(): Promise<HealthResponse> {
  return apiGet<HealthResponse>(PATH_API_V1_HEALTH);
}

export function getMe(): Promise<MeResponse> {
  return apiGet<MeResponse>(PATH_API_V1_ME);
}

export function patchMe(body: PatchMeBody): Promise<MeResponse> {
  return apiPatch<MeResponse>(PATH_API_V1_ME, body);
}

export function changePassword(body: ChangePasswordBody): Promise<null> {
  return apiPost<null>(PATH_API_V1_AUTH_PASSWORD, body);
}

export function getProfile(): Promise<ProfileResponse> {
  return apiGet<ProfileResponse>(PATH_API_V1_PROFILE);
}

export function putProfile(body: ProfileUpdate): Promise<ProfileResponse> {
  return apiPut<ProfileResponse>(PATH_API_V1_PROFILE, body);
}

export function createSession(
  body: SessionCreateBody = { mode: "conversation" },
): Promise<SessionCreateResponse> {
  return apiPost<SessionCreateResponse>(PATH_API_V1_SESSIONS, body, {
    idempotencyKey: newIdempotencyKey(),
  });
}

export function listLexicon(status?: string): Promise<LexiconItem[]> {
  const q = status ? `?status=${encodeURIComponent(status)}` : "";
  return apiGet<LexiconItem[]>(`${PATH_API_V1_LEXICON}${q}`);
}

export function keepLexiconItem(itemId: number): Promise<LexiconItem> {
  return apiPost<LexiconItem>(
    fillApiPath(PATH_API_V1_LEXICON_ITEM_ID_KEEP, { item_id: itemId }),
    {},
  );
}

export function skipLexiconItem(itemId: number): Promise<LexiconItem> {
  return apiPost<LexiconItem>(
    fillApiPath(PATH_API_V1_LEXICON_ITEM_ID_SKIP, { item_id: itemId }),
    {},
  );
}

export function listScenarios(): Promise<ScenarioCatalogEntry[]> {
  return apiGet<ScenarioCatalogEntry[]>(PATH_API_V1_SCENARIOS);
}

export function getWeeklySummary(start?: string): Promise<WeeklySummaryResponse> {
  const q = start ? `?start=${encodeURIComponent(start)}` : "";
  return apiGet<WeeklySummaryResponse>(`${PATH_API_V1_SUMMARY_WEEK}${q}`);
}

export function endSession(sessionId: number): Promise<SessionEndResponse> {
  return apiPost<SessionEndResponse>(
    fillApiPath(PATH_API_V1_SESSIONS_SESSION_ID_END, { session_id: sessionId }),
    {},
    { idempotencyKey: newIdempotencyKey() },
  );
}

export function listSessions(limit = 50, offset = 0): Promise<SessionListResponse> {
  const q = new URLSearchParams({ limit: String(limit), offset: String(offset) });
  return apiGet<SessionListResponse>(`${PATH_API_V1_SESSIONS}?${q.toString()}`);
}

export type ReviewFetchResult =
  | { state: "ready"; review: ReviewResponse }
  | {
      state: "not_ready";
      sessionStatus: string | null;
      progress?: number;
      jobId?: number;
    };

export async function fetchReview(sessionId: number): Promise<ReviewFetchResult> {
  const path = fillApiPath(PATH_API_V1_SESSIONS_SESSION_ID_REVIEW, { session_id: sessionId });

  async function load(retried: boolean): Promise<{ status: number; body: unknown }> {
    const result = await exchange(path, { method: "GET" });
    if (result.status === 401 && readRefreshToken() && !retried) {
      try {
        await refreshAccessToken();
        return load(true);
      } catch {
        clearAuthStorage();
        notifyAuthRequired();
      }
    }
    return result;
  }

  const { status, body } = await load(false);
  if (status >= 200 && status < 300) {
    return { state: "ready", review: body as ReviewResponse };
  }
  if (
    status === 404 &&
    typeof body === "object" &&
    body !== null &&
    "error" in body &&
    typeof (body as { error: unknown }).error === "object" &&
    (body as { error: { code?: string } }).error !== null &&
    (body as { error: { code?: string } }).error.code === "REVIEW_NOT_READY"
  ) {
    const top = body as { status?: unknown; progress?: unknown; job_id?: unknown };
    const sessionStatus = typeof top.status === "string" ? top.status : null;
    let progress: number | undefined;
    if (typeof top.progress === "number" && Number.isFinite(top.progress)) {
      progress = Math.max(0, Math.min(1, top.progress));
    }
    let jobId: number | undefined;
    if (typeof top.job_id === "number" && Number.isInteger(top.job_id)) {
      jobId = top.job_id;
    }
    return {
      state: "not_ready",
      sessionStatus,
      ...(progress !== undefined ? { progress } : {}),
      ...(jobId !== undefined ? { jobId } : {}),
    };
  }
  throw parseApiError(status, body);
}

export function getReview(sessionId: number): Promise<ReviewResponse> {
  return apiGet<ReviewResponse>(
    fillApiPath(PATH_API_V1_SESSIONS_SESSION_ID_REVIEW, { session_id: sessionId }),
  );
}

export function getJob(jobId: number): Promise<JobView> {
  return apiGet<JobView>(fillApiPath(PATH_API_V1_JOBS_JOB_ID, { job_id: jobId }));
}

export function disputeObservation(
  observationId: number,
  body: ObservationDisputeBody,
): Promise<ObservationDisputeResponse> {
  return apiPost<ObservationDisputeResponse>(
    fillApiPath(PATH_API_V1_OBSERVATIONS_OBSERVATION_ID_DISPUTE, { observation_id: observationId }),
    body,
  );
}

export async function fetchTurnAudio(turnId: number): Promise<Blob> {
  const path = fillApiPath(PATH_API_V1_AUDIO_TURN_ID, { turn_id: turnId });
  const headers = authHeaders();
  let response: Response;
  try {
    response = await fetch(restUrl(path), { method: "GET", headers });
  } catch {
    throw new ApiError(0, "NETWORK", "Network request failed", true);
  }
  if (!response.ok) {
    const body = await readJson(response);
    throw parseApiError(response.status, body);
  }
  const contentType = response.headers.get("content-type") ?? "";
  if (contentType.includes("application/json")) {
    const signed = (await response.json()) as AudioSignedUrlResponse;
    let audioResp: Response;
    try {
      audioResp = await fetch(signed.url);
    } catch {
      throw new ApiError(0, "NETWORK", "Network request failed", true);
    }
    if (!audioResp.ok) {
      throw new ApiError(audioResp.status, `HTTP_${audioResp.status}`, "Could not load audio", false);
    }
    return audioResp.blob();
  }
  return response.blob();
}

export function wsProtocols(token: string): string[] {
  return ["coach.v1", `coach.token.${token}`];
}

export async function fetchWsTicket(): Promise<WsTicketResponse> {
  return apiPost<WsTicketResponse>(PATH_API_V1_AUTH_WS_TICKET, {});
}

export async function loginWithGoogleIdToken(idToken: string): Promise<void> {
  const tokens = await request<TokenResponse>(
    PATH_API_V1_AUTH_GOOGLE,
    {
      method: "POST",
      body: JSON.stringify({ id_token: idToken }),
    },
    { skipAuth: true },
  );
  setAccessToken(tokens.access_token);
  storeRefreshToken(tokens.refresh_token);
}

export async function loginWithEmailPassword(email: string, password: string): Promise<void> {
  const tokens = await request<TokenResponse>(
    PATH_API_V1_AUTH_LOGIN,
    {
      method: "POST",
      body: JSON.stringify({ email, password }),
    },
    { skipAuth: true },
  );
  setAccessToken(tokens.access_token);
  storeRefreshToken(tokens.refresh_token);
}

export async function registerWithEmailPassword(email: string, password: string): Promise<void> {
  const tokens = await request<TokenResponse>(
    PATH_API_V1_AUTH_REGISTER,
    {
      method: "POST",
      body: JSON.stringify({ email, password }),
    },
    { skipAuth: true },
  );
  setAccessToken(tokens.access_token);
  storeRefreshToken(tokens.refresh_token);
}

export async function tryRestoreSessionFromRefresh(): Promise<boolean> {
  if (getAccessToken()) {
    return true;
  }
  if (!readRefreshToken()) {
    return false;
  }
  try {
    await refreshAccessToken();
    return true;
  } catch {
    clearAuthStorage();
    return false;
  }
}

export async function logout(): Promise<void> {
  const refresh = readRefreshToken();
  if (refresh) {
    try {
      await request(
        PATH_API_V1_AUTH_LOGOUT,
        {
          method: "POST",
          body: JSON.stringify({ refresh_token: refresh }),
        },
        { skipAuth: true },
      );
    } catch {
      // Best-effort revoke on the server.
    }
  }
  clearAuthStorage();
  notifyAuthRequired();
}

export function listFacts(): Promise<ProfileFactListResponse> {
  return apiGet<ProfileFactListResponse>(PATH_API_V1_PROFILE_FACTS);
}

export function createFact(body: ProfileFactCreateBody): Promise<ProfileFact> {
  return apiPost<ProfileFact>(PATH_API_V1_PROFILE_FACTS, body);
}

export function patchFact(factId: number, body: ProfileFactPatchBody): Promise<ProfileFact> {
  return apiPatch<ProfileFact>(
    fillApiPath(PATH_API_V1_PROFILE_FACTS_FACT_ID, { fact_id: factId }),
    body,
  );
}

export function deleteFact(factId: number): Promise<null> {
  return apiDelete<null>(fillApiPath(PATH_API_V1_PROFILE_FACTS_FACT_ID, { fact_id: factId }));
}

export async function downloadExport(): Promise<ExportDownload> {
  const headers = authHeaders();
  let response: Response;
  try {
    response = await fetch(restUrl(PATH_API_V1_EXPORT), { method: "GET", headers });
  } catch {
    throw new ApiError(0, "NETWORK", "Network request failed", true);
  }
  if (!response.ok) {
    const body = await readJson(response);
    throw parseApiError(response.status, body);
  }
  const blob = await response.blob();
  const parsed = exportFilenameFromDisposition(response.headers.get("Content-Disposition"));
  const filename = parsed ?? "english_coach_export.zip";
  return { blob, filename };
}

export function deleteSession(sessionId: number): Promise<null> {
  return apiDelete<null>(fillApiPath(PATH_API_V1_SESSIONS_SESSION_ID, { session_id: sessionId }));
}

export function deleteAllData(body: DeleteAllDataBody): Promise<null> {
  return apiDelete<null>(PATH_API_V1_DATA, body);
}

export function deleteAccount(): Promise<null> {
  return apiDelete<null>(PATH_API_V1_ME);
}

export function getPlanToday(): Promise<TodayPlanResponse> {
  return apiGet<TodayPlanResponse>(PATH_API_V1_PLAN_TODAY);
}

export function acceptPlanItem(itemId: number): Promise<PlanItem> {
  return apiPost<PlanItem>(
    fillApiPath(PATH_API_V1_PLAN_ITEMS_ITEM_ID_ACCEPT, { item_id: itemId }),
    {},
  );
}

export function skipPlanItem(itemId: number): Promise<PlanItem> {
  return apiPost<PlanItem>(
    fillApiPath(PATH_API_V1_PLAN_ITEMS_ITEM_ID_SKIP, { item_id: itemId }),
    {},
  );
}

export function getLearnerMastery(): Promise<LearnerMasteryRow[]> {
  return apiGet<LearnerMasteryRow[]>(PATH_API_V1_LEARNER_MASTERY);
}

export function getLearnerMetrics(range = "30d"): Promise<LearnerMetricsResponse> {
  const q = new URLSearchParams({ range });
  return apiGet<LearnerMetricsResponse>(`${PATH_API_V1_LEARNER_METRICS}?${q.toString()}`);
}

export function createPracticeRun(body: PracticeRunCreateBody): Promise<PracticeRunCreatedResponse> {
  return apiPost<PracticeRunCreatedResponse>(
    PATH_API_V1_PRACTICE_RUNS,
    body,
    { idempotencyKey: newIdempotencyKey() },
  );
}

export function getPracticeRun(runId: number): Promise<PracticeRunStatus> {
  return apiGet<PracticeRunStatus>(
    fillApiPath(PATH_API_V1_PRACTICE_RUNS_RUN_ID, { run_id: runId }),
  );
}

export function getPracticeNext(runId: number): Promise<PracticeStep> {
  return apiGet<PracticeStep>(
    fillApiPath(PATH_API_V1_PRACTICE_RUNS_RUN_ID_NEXT, { run_id: runId }),
  );
}

export function advancePracticeRun(
  runId: number,
  action: "start" | "continue" | "back",
): Promise<PracticeStep> {
  return apiPost<PracticeStep>(
    fillApiPath(PATH_API_V1_PRACTICE_RUNS_RUN_ID_ADVANCE, { run_id: runId }),
    { action },
  );
}

export function submitPracticeAttempt(
  runId: number,
  itemId: number,
  answer: string,
): Promise<PracticeAttemptResponse> {
  return apiPost<PracticeAttemptResponse>(
    fillApiPath(PATH_API_V1_PRACTICE_RUNS_RUN_ID_ATTEMPTS, { run_id: runId }),
    { item_id: itemId, answer },
  );
}

export async function submitPracticeAttemptAudio(
  runId: number,
  itemId: number,
  audio: Blob,
  filename: string,
): Promise<PracticeAttemptResponse> {
  const path = fillApiPath(PATH_API_V1_PRACTICE_RUNS_RUN_ID_ATTEMPTS, { run_id: runId });
  const form = new FormData();
  form.append("item_id", String(itemId));
  form.append("audio", audio, filename);
  const headers = authHeaders();
  let response: Response;
  try {
    response = await fetch(restUrl(path), { method: "POST", headers, body: form });
  } catch {
    throw new ApiError(0, "NETWORK", "Network request failed", true);
  }
  const body = await readJson(response);
  if (!response.ok) {
    throw parseApiError(response.status, body);
  }
  return body as PracticeAttemptResponse;
}

export function endPracticeRun(runId: number): Promise<{ stage: string }> {
  return apiPost<{ stage: string }>(
    fillApiPath(PATH_API_V1_PRACTICE_RUNS_RUN_ID_END, { run_id: runId }),
    {},
  );
}