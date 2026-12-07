export class CoachTokenError extends Error {
  override readonly name = "CoachTokenError";

  constructor(message: string) {
    super(message);
  }
}

const REFRESH_STORAGE_KEY = "coach.refresh";

let cachedToken: string | null = null;
let accessToken: string | null = null;
const authRequiredListeners = new Set<() => void>();

/** Clear the module token cache (Vitest only). */
export function resetTokenCacheForTests(): void {
  cachedToken = null;
}

export function resetAuthStateForTests(): void {
  accessToken = null;
  authRequiredListeners.clear();
}

export function apiBaseUrl(): string {
  const raw = process.env.NEXT_PUBLIC_API_BASE?.trim() ?? "";
  return raw.replace(/\/$/, "");
}

export function isHostedBuild(): boolean {
  return apiBaseUrl().length > 0;
}

export function getAccessToken(): string | null {
  return accessToken;
}

export function setAccessToken(token: string | null): void {
  accessToken = token;
}

export function readRefreshToken(): string | null {
  if (typeof sessionStorage === "undefined") {
    return null;
  }
  return sessionStorage.getItem(REFRESH_STORAGE_KEY);
}

export function storeRefreshToken(token: string): void {
  sessionStorage.setItem(REFRESH_STORAGE_KEY, token);
}

export function clearAuthStorage(): void {
  accessToken = null;
  if (typeof sessionStorage !== "undefined") {
    sessionStorage.removeItem(REFRESH_STORAGE_KEY);
  }
}

export function onAuthRequired(listener: () => void): () => void {
  authRequiredListeners.add(listener);
  return () => {
    authRequiredListeners.delete(listener);
  };
}

export function notifyAuthRequired(): void {
  for (const listener of authRequiredListeners) {
    listener();
  }
}

function readTokenFromDocument(doc: Document): string {
  const meta = doc.querySelector('meta[name="coach-token"]');
  if (!meta) {
    throw new CoachTokenError("coach-token meta element is missing");
  }
  const content = meta.getAttribute("content");
  if (!content || content === "__COACH_TOKEN__") {
    throw new CoachTokenError("UI was not served by the backend (token placeholder)");
  }
  return content;
}

/**
 * Read the per-launch API token from the coach-token meta tag (local-offline UI only).
 * When called with no argument, caches the first valid token for the page lifetime
 * (client navigations may briefly restore the build placeholder in the DOM).
 */
export function readToken(doc?: Document): string {
  if (isHostedBuild()) {
    throw new CoachTokenError("launch token is not used on the hosted build");
  }
  if (doc !== undefined) {
    return readTokenFromDocument(doc);
  }
  if (cachedToken !== null) {
    return cachedToken;
  }
  const token = readTokenFromDocument(document);
  cachedToken = token;
  return token;
}