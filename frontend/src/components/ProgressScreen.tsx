"use client";

import { useEffect, useState } from "react";

import { ApiError, getLearnerMastery, getLearnerMetrics } from "@/api/client";
import type { LearnerMasteryRow, LearnerMetricsResponse } from "@/api/types";
import { StateView } from "@/components/StateView";
import { StatusChip } from "@/components/StatusChip";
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
    <main id="main-content" className="progress-screen">
      <h1>Progress</h1>
      <ul className="secondary-nav" aria-label="Secondary">
        <li>
          <a href="/today/">Today</a>
        </li>
        <li>
          <a href="/">Setup</a>
        </li>
      </ul>

      <section className="panel" aria-labelledby="states-heading">
        <h2 id="states-heading" className="section-label">
          States
        </h2>
        <ul>
          {Object.values(MASTERY_STATE_LABELS).map((label) => (
            <li key={label}>
              <StatusChip label={label} mark="diamond" />
            </li>
          ))}
        </ul>
      </section>

      {state.kind === "loading" && <StateView variant="loading" label="Progress" />}

      {state.kind === "error" && <StateView variant="error" message={state.message} />}

      {state.kind === "ok" && (
        <>
          <section className="panel" aria-labelledby="metrics-heading">
            <h2 id="metrics-heading" className="section-label">
              Last 30 days
            </h2>
            <p>
              <span className="status-label">Practice minutes:</span> {state.metrics.practice_minutes}
            </p>
            {state.metrics.sessions.length === 0 ? (
              <StateView
                variant="empty"
                message="No conversation days recorded yet."
                actionLabel="Start a conversation"
                onAction={() => {
                  window.location.href = "/talk/";
                }}
              />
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

          <section className="panel" aria-labelledby="mastery-heading">
            <h2 id="mastery-heading" className="section-label">
              Concepts
            </h2>
            <ul>
              {state.mastery.map((row) => (
                <li key={row.concept_id}>
                  {row.title}:{" "}
                  <StatusChip
                    label={masteryStateLabel(row.state)}
                    confirmed={row.state === "mastered"}
                    mark="square"
                  />
                  {row.regressed ? " (regressed)" : ""}
                  {!row.card_reviewed ? (
                    <>
                      {" "}
                      <StatusChip label="Draft card" confirmed={false} />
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