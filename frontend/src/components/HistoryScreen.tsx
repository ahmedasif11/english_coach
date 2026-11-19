"use client";

import { useEffect, useState } from "react";

import { ApiError, listSessions } from "@/api/client";
import type { SessionSummary } from "@/api/types";

type LoadState =
  | { kind: "loading" }
  | { kind: "ok"; sessions: SessionSummary[] }
  | { kind: "error"; message: string };

function reviewHref(sessionId: number): string {
  return `/review/?session=${sessionId}`;
}

export function HistoryScreen() {
  const [state, setState] = useState<LoadState>({ kind: "loading" });

  useEffect(() => {
    let cancelled = false;
    async function load() {
      try {
        const data = await listSessions(50, 0);
        if (!cancelled) {
          setState({ kind: "ok", sessions: data.sessions });
        }
      } catch (err) {
        if (!cancelled) {
          const message = err instanceof ApiError ? err.message : "Failed to load sessions.";
          setState({ kind: "error", message });
        }
      }
    }
    void load();
    return () => {
      cancelled = true;
    };
  }, []);

  return (
    <main className="history-screen">
      <h1>Session history</h1>
      <p>
        <a href="/">Back to setup</a>
      </p>

      {state.kind === "loading" && (
        <p>
          <span className="status-label">Status:</span> loading…
        </p>
      )}

      {state.kind === "error" && (
        <p className="status-error">
          <span className="status-label">Error:</span> {state.message}
        </p>
      )}

      {state.kind === "ok" && state.sessions.length === 0 && <p>No sessions yet.</p>}

      {state.kind === "ok" && state.sessions.length > 0 && (
        <ul className="session-list">
          {state.sessions.map((s) => (
            <li key={s.id}>
              <a href={reviewHref(s.id)}>
                Session {s.id}: {s.mode ?? "unknown"} — {s.status ?? "unknown"}
                {s.started_at ? ` (${s.started_at})` : ""}
              </a>
            </li>
          ))}
        </ul>
      )}
    </main>
  );
}