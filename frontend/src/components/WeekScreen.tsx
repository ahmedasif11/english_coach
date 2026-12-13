"use client";

import { useCallback, useEffect, useState } from "react";

import { ApiError, getWeeklySummary } from "@/api/client";
import type { WeeklySummaryResponse } from "@/api/types";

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
    void reload();
  }, [reload]);

  return (
    <main className="week-screen">
      <h1>Weekly summary</h1>
      <p>
        <a href="/today/">Today</a>
        {" · "}
        <a href="/">Setup</a>
        {" · "}
        <a href="/words/">Words</a>
        {" · "}
        <a href="/scenarios/">Scenarios</a>
      </p>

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
          <p>
            <span className="status-label">Week starting:</span> {state.summary.week_start}
          </p>
          <section aria-labelledby="week-facts-heading">
            <h2 id="week-facts-heading">Facts</h2>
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
          <section aria-labelledby="week-prose-heading">
            <h2 id="week-prose-heading">Summary</h2>
            <p>
              {state.summary.prose}
              {state.summary.prose_source === "template" && (
                <>
                  {" "}
                  <span className="status-label">(template)</span>
                </>
              )}
            </p>
          </section>
        </>
      )}
    </main>
  );
}