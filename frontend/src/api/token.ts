export class CoachTokenError extends Error {
  override readonly name = "CoachTokenError";

  constructor(message: string) {
    super(message);
  }
}

let cachedToken: string | null = null;

/** Clear the module token cache (Vitest only). */
export function resetTokenCacheForTests(): void {
  cachedToken = null;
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
 * Read the per-launch API token from the coach-token meta tag.
 * When called with no argument, caches the first valid token for the page lifetime
 * (client navigations may briefly restore the build placeholder in the DOM).
 */
export function readToken(doc?: Document): string {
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
