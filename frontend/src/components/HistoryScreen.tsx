"use client";

import { useCallback, useEffect, useState } from "react";

import { ApiError, endSession, listSessions } from "@/api/client";
import type { SessionSummary } from "@/api/types";
import { StateView } from "@/components/StateView";
import { continueHrefForSummary } from "@/lib/sessionActive";

type LoadState =
  | { kind: "loading" }
  | { kind: "ok"; sessions: SessionSummary[] }
  | { kind: "error"; message: string };

function reviewHref(sessionId: number): string {
  return `/review/?session=${sessionId}`;
}

export function HistoryScreen() {
  const [state, setState] = useState<LoadState>({ kind: "loading" });
  const [endingId, setEndingId] = useState<number | null>(null);
  const [endError, setEndError] = useState<{ sessionId: number; message: string } | null>(null);

  const reload = useCallback(async () => {
    try {
      const data = await listSessions(50, 0);
      setState({ kind: "ok", sessions: data.sessions });
    } catch (err) {
      const message = err instanceof ApiError ? err.message : "Failed to load sessions.";
      setState({ kind: "error", message });
    }
  }, []);

  useEffect(() => {
    void reload();
  }, [reload]);

  async function handleEndSession(sessionId: number) {
    setEndingId(sessionId);
    setEndError(null);
    try {
      await endSession(sessionId);
      setState((prev) => {
        if (prev.kind !== "ok") {
          return prev;
        }
        return {
          kind: "ok",
          sessions: prev.sessions.map((s) =>
            s.id === sessionId ? { ...s, status: "analyzing" } : s,
          ),
        };
      });
    } catch (err) {
      const message = err instanceof ApiError ? err.message : "Could not end session.";
      setEndError({ sessionId, message });
    } finally {
      setEndingId(null);
    }
  }

  return (
    <main id="main-content" className="history-screen">
      <h1>Session history</h1>
      <p>
        <a href="/">Back to setup</a>
      </p>

      {state.kind === "loading" && <StateView variant="loading" label="History" />}

      {state.kind === "error" && (
        <StateView variant="error" message={state.message} onRetry={() => void reload()} />
      )}

      {state.kind === "ok" && state.sessions.length === 0 && (
        <StateView
          variant="empty"
          message="No sessions yet."
          actionLabel="Start a conversation"
          onAction={() => {
            window.location.href = "/talk/";
          }}
        />
      )}

      {state.kind === "ok" && state.sessions.length > 0 && (
        <ul className="session-list">
          {state.sessions.map((s) => (
            <li key={s.id} className="panel">
              <a href={reviewHref(s.id)}>
                Session {s.id}: {s.mode ?? "unknown"} — {s.status ?? "unknown"}
                {s.started_at ? ` (${s.started_at})` : ""}
              </a>{" "}
              <span className="status-label">
                <a href={reviewHref(s.id)}>Open review</a>
              </span>
              {s.status === "active" && (
                <>
                  {" "}
                  <a href={continueHrefForSummary(s)}>Continue</a>{" "}
                  <button
                    type="button"
                    disabled={endingId === s.id}
                    onClick={() => void handleEndSession(s.id)}
                  >
                    End session
                  </button>
                </>
              )}
              {s.status === "analyzing" && (
                <StateView variant="jobRunning" label="Analysis" />
              )}
              {endError?.sessionId === s.id && (
                <StateView variant="error" message={endError.message} />
              )}
            </li>
          ))}
        </ul>
      )}
    </main>
  );
}