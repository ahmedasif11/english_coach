import { ApiError } from "@/api/client";

export type SessionActiveExtras = {
  sessionId: number;
  mode: string;
  conceptId: string | null;
  runId: number | null;
  scenarioId: string | null;
};

export function isSessionActiveError(err: unknown): err is ApiError {
  return err instanceof ApiError && err.status === 409 && err.code === "SESSION_ACTIVE";
}

export function parseSessionActiveExtras(
  extras: Record<string, unknown> | undefined,
): SessionActiveExtras | null {
  if (!extras) {
    return null;
  }
  const rawSessionId = extras.session_id;
  const sessionId =
    typeof rawSessionId === "number"
      ? rawSessionId
      : typeof rawSessionId === "string"
        ? Number(rawSessionId)
        : NaN;
  if (!Number.isFinite(sessionId)) {
    return null;
  }
  const mode = typeof extras.mode === "string" ? extras.mode : "";
  const conceptId = typeof extras.concept_id === "string" ? extras.concept_id : null;
  const scenarioId = typeof extras.scenario_id === "string" ? extras.scenario_id : null;
  const rawRunId = extras.run_id;
  const runId =
    typeof rawRunId === "number"
      ? rawRunId
      : typeof rawRunId === "string"
        ? Number(rawRunId)
        : null;
  return {
    sessionId,
    mode,
    conceptId,
    runId: runId !== null && Number.isFinite(runId) ? runId : null,
    scenarioId,
  };
}

/** URL to resume the paused session (Continue previous). */
export function continueHrefForActive(extras: SessionActiveExtras): string {
  if (extras.mode === "practice") {
    if (extras.runId !== null) {
      return `/practice/?run=${extras.runId}`;
    }
    if (extras.conceptId) {
      return `/practice/?concept=${encodeURIComponent(extras.conceptId)}`;
    }
  }
  if (extras.mode === "guided_talk") {
    return `/talk/?mode=guided_talk&session=${extras.sessionId}`;
  }
  if (extras.mode === "timed_talk") {
    return `/talk/?mode=timed_talk&session=${extras.sessionId}`;
  }
  return `/talk/?session=${extras.sessionId}`;
}

export function continueHrefForSummary(session: {
  id: number;
  mode: string | null;
  concept_id: string | null;
}): string {
  const mode = session.mode ?? "";
  if (mode === "practice" && session.concept_id) {
    return `/practice/?concept=${encodeURIComponent(session.concept_id)}`;
  }
  return `/talk/?session=${session.id}`;
}