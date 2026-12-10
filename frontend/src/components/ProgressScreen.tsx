"use client";

import { useEffect, useState } from "react";

import { ApiError, getLearnerMastery, getLearnerMetrics } from "@/api/client";
import type { LearnerMasteryRow, LearnerMetricsResponse } from "@/api/types";
import { MASTERY_STATE_LABELS, masteryStateLabel } from "@/lib/mastery-labels";

type LoadState =
  | { kind: "loading" }
  | {
      kind: "ok";
      mastery: LearnerMasteryRow[];
      metrics: LearnerMetricsResponse;
    }
  | { kind: "error"; message: string };

export function ProgressScreen() {
  const [state, setState] = useState<LoadState>({ kind: "loading" });

  useEffect(() => {
    let cancelled = false;
    async function load() {
      try {
        const [mastery, metrics] = await Promise.all([getLearnerMastery(), getLearnerMetrics("30d")]);
        if (!cancelled) {
          setState({ kind: "ok", mastery, metrics });
        }
      } catch (err) {
        if (!cancelled) {
          const message = err instanceof ApiError ? err.message : "Could not load progress.";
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
    <main className="progress-screen">
      <h1>Progress</h1>
      <p>
        <a href="/today/">Today</a>
        {" · "}
        <a href="/">Setup</a>
      </p>

      <section aria-labelledby="states-heading">
        <h2 id="states-heading">States</h2>
        <ul>
          {Object.values(MASTERY_STATE_LABELS).map((label) => (
            <li key={label}>{label}</li>
          ))}
        </ul>
      </section>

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

      {state.kind === "ok" && (
        <>
          <section aria-labelledby="metrics-heading">
            <h2 id="metrics-heading">Last 30 days</h2>
            <p>
              <span className="status-label">Practice minutes:</span> {state.metrics.practice_minutes}
            </p>
            {state.metrics.sessions.length === 0 ? (
              <p>No conversation days recorded yet.</p>
            ) : (
              <table className="fluency-table">
                <thead>
                  <tr>
                    <th scope="col">Date</th>
                    <th scope="col">Words</th>
                    <th scope="col">Minutes</th>
                    <th scope="col">Errors / 100w</th>
                  </tr>
                </thead>
                <tbody>
                  {state.metrics.sessions.map((row) => (
                    <tr key={row.date}>
                      <th scope="row">{row.date}</th>
                      <td>{row.words}</td>
                      <td>{row.minutes}</td>
                      <td>{row.errors_per_100w}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            )}
          </section>

          <section aria-labelledby="mastery-heading">
            <h2 id="mastery-heading">Concepts</h2>
            <ul>
              {state.mastery.map((row) => (
                <li key={row.concept_id}>
                  {row.title}: {masteryStateLabel(row.state)}
                  {row.regressed ? " (regressed)" : ""}
                  {!row.card_reviewed ? (
                    <>
                      {" "}
                      <span className="status-label">Draft card</span>
                    </>
                  ) : null}
                </li>
              ))}
            </ul>
          </section>
        </>
      )}
    </main>
  );
}