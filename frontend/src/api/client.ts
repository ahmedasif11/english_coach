import { readToken } from "@/api/token";
import type {
  DeleteAllDataBody,
  ExportDownload,
  HealthResponse,
  JobView,
  ObservationDisputeBody,
  ObservationDisputeResponse,
  ProfileFact,
  ProfileFactCreateBody,
  ProfileFactListResponse,
  ProfileFactPatchBody,
  ProfileResponse,
  ProfileUpdate,
  ReviewResponse,
  SessionCreateResponse,
  SessionListResponse,
} from "@/api/types";

export class ApiError extends Error {
  override readonly name = "ApiError";

  readonly status: number;
  readonly code: string;
  readonly retryable: boolean;

  constructor(status: number, code: string, message: string, retryable: boolean) {
    super(message);
    this.status = status;
    this.code = code;
    this.retryable = retryable;
  }
}

function healthPathWithoutToken(method: string, path: string): boolean {
  return method === "GET" && path === "/api/health";
}

function parseApiError(status: number, body: unknown): ApiError {
  if (
    typeof body === "object" &&
    body !== null &&
    "error" in body &&
    typeof (body as { error: unknown }).error === "object" &&
    (body as { error: unknown }).error !== null
  ) {
    const err = (body as { error: { code?: string; message?: string; retryable?: boolean } }).error;
    return new ApiError(
      status,
      err.code ?? `HTTP_${status}`,
      err.message ?? "Request failed",
      Boolean(err.retryable),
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

async function request<T>(path: string, init: RequestInit = {}): Promise<T> {
  const method = (init.method ?? "GET").toUpperCase();
  const headers = new Headers(init.headers);
  if (!healthPathWithoutToken(method, path)) {
    headers.set("X-Coach-Token", readToken());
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
    response = await fetch(path, { ...init, method, headers });
  } catch {
    throw new ApiError(0, "NETWORK", "Network request failed", true);
  }

  const body = await readJson(response);
  if (!response.ok) {
    throw parseApiError(response.status, body);
  }
  return body as T;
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

export function apiPost<T>(path: string, json: unknown): Promise<T> {
  return request<T>(path, {
    method: "POST",
    body: JSON.stringify(json),
  });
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

export function getHealth(): Promise<HealthResponse> {
  return apiGet<HealthResponse>("/api/health");
}

export function getProfile(): Promise<ProfileResponse> {
  return apiGet<ProfileResponse>("/api/profile");
}

export function putProfile(body: ProfileUpdate): Promise<ProfileResponse> {
  return apiPut<ProfileResponse>("/api/profile", body);
}

export function createSession(): Promise<SessionCreateResponse> {
  return apiPost<SessionCreateResponse>("/api/sessions", { mode: "conversation" });
}

export function listSessions(limit = 50, offset = 0): Promise<SessionListResponse> {
  const q = new URLSearchParams({ limit: String(limit), offset: String(offset) });
  return apiGet<SessionListResponse>(`/api/sessions?${q.toString()}`);
}

export type ReviewFetchResult =
  | { state: "ready"; review: ReviewResponse }
  | { state: "not_ready"; sessionStatus: string | null };

export async function fetchReview(sessionId: number): Promise<ReviewFetchResult> {
  const headers = new Headers();
  headers.set("X-Coach-Token", readToken());
  headers.set("Accept", "application/json");
  let response: Response;
  try {
    response = await fetch(`/api/sessions/${sessionId}/review`, { method: "GET", headers });
  } catch {
    throw new ApiError(0, "NETWORK", "Network request failed", true);
  }
  const body = await readJson(response);
  if (response.ok) {
    return { state: "ready", review: body as ReviewResponse };
  }
  if (
    response.status === 404 &&
    typeof body === "object" &&
    body !== null &&
    "error" in body &&
    typeof (body as { error: unknown }).error === "object" &&
    (body as { error: { code?: string } }).error !== null &&
    (body as { error: { code?: string } }).error.code === "REVIEW_NOT_READY"
  ) {
    const top = body as { status?: unknown };
    const status = typeof top.status === "string" ? top.status : null;
    return { state: "not_ready", sessionStatus: status };
  }
  throw parseApiError(response.status, body);
}

export function getReview(sessionId: number): Promise<ReviewResponse> {
  return apiGet<ReviewResponse>(`/api/sessions/${sessionId}/review`);
}

export function getJob(jobId: number): Promise<JobView> {
  return apiGet<JobView>(`/api/jobs/${jobId}`);
}

export function disputeObservation(
  observationId: number,
  body: ObservationDisputeBody,
): Promise<ObservationDisputeResponse> {
  return apiPost<ObservationDisputeResponse>(`/api/observations/${observationId}/dispute`, body);
}

export async function fetchTurnAudio(turnId: number): Promise<Blob> {
  const headers = new Headers();
  headers.set("X-Coach-Token", readToken());
  let response: Response;
  try {
    response = await fetch(`/api/audio/${turnId}`, { method: "GET", headers });
  } catch {
    throw new ApiError(0, "NETWORK", "Network request failed", true);
  }
  if (!response.ok) {
    const body = await readJson(response);
    throw parseApiError(response.status, body);
  }
  return response.blob();
}

export function wsProtocols(token: string): string[] {
  return ["coach.v1", `coach.token.${token}`];
}

export function listFacts(): Promise<ProfileFactListResponse> {
  return apiGet<ProfileFactListResponse>("/api/profile/facts");
}

export function createFact(body: ProfileFactCreateBody): Promise<ProfileFact> {
  return apiPost<ProfileFact>("/api/profile/facts", body);
}

export function patchFact(factId: number, body: ProfileFactPatchBody): Promise<ProfileFact> {
  return apiPatch<ProfileFact>(`/api/profile/facts/${factId}`, body);
}

export function deleteFact(factId: number): Promise<null> {
  return apiDelete<null>(`/api/profile/facts/${factId}`);
}

export async function downloadExport(): Promise<ExportDownload> {
  const headers = new Headers();
  headers.set("X-Coach-Token", readToken());
  let response: Response;
  try {
    response = await fetch("/api/export", { method: "GET", headers });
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
  return apiDelete<null>(`/api/sessions/${sessionId}`);
}

export function deleteAllData(body: DeleteAllDataBody): Promise<null> {
  return apiDelete<null>("/api/data", body);
}
