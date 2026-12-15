"use client";

import { useCallback, useEffect, useState } from "react";

import { ApiError, getWeeklySummary } from "@/api/client";
import type { WeeklySummaryResponse } from "@/api/types";
import { StateView } from "@/components/StateView";
import { StatusChip } from "@/components/StatusChip";

type LoadState =
  | { kind: "loading" }
  | { kind: "ok"; summary: WeeklySummaryResponse }
  | { kind: "error"; message: string };

export function WeekScreen() {
  const [weekStart, setWeekStart] = useState("");
  const [state, setState] = useState<LoadState>({ kind: "loading" });

  const reload = useCallback(async () => {
    try {
      const summary = await getWeeklySummary(weekStart || undefined);
      setState({ kind: "ok", summary });
    } catch (err) {
      const message = err instanceof ApiError ? err.message : "Could not load weekly summary.";
      setState({ kind: "error", message });
    }
  }, [weekStart]);

  useEffect(() => {
    setState({ kind: "loading" });
    void reload();
  }, [reload]);

  const emptyWeek =
    state.kind === "ok" &&
    state.summary.facts.sessions === 0 &&
    state.summary.facts.minutes === 0 &&
    !state.summary.prose;

  return (
    <main id="main-content" className="week-screen">
      <h1>Weekly summary</h1>
      <ul className="secondary-nav" aria-label="Secondary">
        <li>
          <a href="/today/">Today</a>
        </li>
        <li>
          <a href="/">Setup</a>
        </li>
        <li>
          <a href="/words/">Words</a>
        </li>
        <li>
          <a href="/scenarios/">Scenarios</a>
        </li>
      </ul>

      <p>
        <label htmlFor="week-start">
          <span className="status-label">Week start (optional):</span>
        </label>{" "}
        <input
          id="week-start"
          type="date"
          value={weekStart}
          onChange={(e) => setWeekStart(e.target.value)}
        />
      </p>

      {state.kind === "loading" && <StateView variant="loading" label="Week" />}
      {state.kind === "error" && (
        <StateView variant="error" message={state.message} onRetry={() => void reload()} />
      )}

      {state.kind === "ok" && emptyWeek && (
        <StateView
          variant="empty"
          message="No activity recorded for this week yet."
          actionLabel="Start a conversation"
          onAction={() => {
            window.location.href = "/talk/";
          }}
        />
      )}

      {state.kind === "ok" && !emptyWeek && (
        <>
          <p>
            <span className="status-label">Week starting:</span> {state.summary.week_start}
          </p>
          <section className="panel" aria-labelledby="week-facts-heading">
            <h2 id="week-facts-heading" className="section-label">
              Facts
            </h2>
            <ul>
              <li>Minutes: {state.summary.facts.minutes}</li>
              <li>Sessions: {state.summary.facts.sessions}</li>
              <li>Words: {state.summary.facts.words}</li>
              <li>Words kept: {state.summary.facts.lexicon_kept.count}</li>
              <li>Words established: {state.summary.facts.lexicon_established.count}</li>
              {state.summary.facts.top_grammar_category && (
                <li>
                  Top grammar focus: {state.summary.facts.top_grammar_category.category_id} (
                  {state.summary.facts.top_grammar_category.count})
                </li>
              )}
              {state.summary.facts.next_focus && (
                <li>
                  Next focus: {state.summary.facts.next_focus.title} —{" "}
                  {state.summary.facts.next_focus.reason}
                </li>
              )}
            </ul>
          </section>
          <section className="panel" aria-labelledby="week-prose-heading">
            <h2 id="week-prose-heading" className="section-label">
              Summary
            </h2>
            <p>
              {state.summary.prose}
              {state.summary.prose_source === "template" && (
                <>
                  {" "}
                  <span className="status-label">(template)</span>
                </>
              )}
              {state.summary.prose_source === "llm" && (
                <>
                  {" "}
                  <StatusChip label="llm" />
                </>
              )}
            </p>
          </section>
        </>
      )}
    </main>
  );
}