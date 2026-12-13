"use client";

import { useCallback, useEffect, useState } from "react";

import { acceptPlanItem, ApiError, getPlanToday, skipPlanItem } from "@/api/client";
import type { PlanItem, TodayPlanResponse } from "@/api/types";

type LoadState =
  | { kind: "loading" }
  | { kind: "ok"; plan: TodayPlanResponse }
  | { kind: "error"; message: string };

function practiceHref(item: PlanItem): string | null {
  if (item.activity !== "practice" || !item.concept_id) {
    return null;
  }
  const q = new URLSearchParams({ concept: item.concept_id, recommendation: String(item.id) });
  return `/practice/?${q.toString()}`;
}

function lexiconPracticeHref(item: PlanItem): string | null {
  if (item.activity !== "lexicon" || item.lexicon_item_id == null) {
    return null;
  }
  return `/practice/?lexicon=${item.lexicon_item_id}`;
}

export function TodayScreen() {
  const [state, setState] = useState<LoadState>({ kind: "loading" });
  const [busyId, setBusyId] = useState<number | null>(null);
  const [actionError, setActionError] = useState<string | null>(null);

  const reload = useCallback(async () => {
    try {
      const plan = await getPlanToday();
      setState({ kind: "ok", plan });
    } catch (err) {
      const message = err instanceof ApiError ? err.message : "Could not load today's plan.";
      setState({ kind: "error", message });
    }
  }, []);

  useEffect(() => {
    void reload();
  }, [reload]);

  async function handleSkip(itemId: number) {
    setBusyId(itemId);
    setActionError(null);
    try {
      await skipPlanItem(itemId);
      await reload();
    } catch (err) {
      const message = err instanceof ApiError ? err.message : "Could not skip item.";
      setActionError(message);
    } finally {
      setBusyId(null);
    }
  }

  async function handleAccept(itemId: number) {
    setBusyId(itemId);
    setActionError(null);
    try {
      await acceptPlanItem(itemId);
      await reload();
    } catch (err) {
      const message = err instanceof ApiError ? err.message : "Could not accept item.";
      setActionError(message);
    } finally {
      setBusyId(null);
    }
  }

  return (
    <main className="today-screen">
      <h1>Today</h1>
      <p>
        <a href="/">Setup</a>
        {" · "}
        <a href="/progress/">Progress</a>
        {" · "}
        <a href="/words/">Words</a>
        {" · "}
        <a href="/scenarios/">Scenarios</a>
        {" · "}
        <a href="/week/">Week</a>
        {" · "}
        <a href="/talk/">Talk</a>
        {" · "}
        <a href="/talk/?mode=timed_talk">Timed talk</a>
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

      {actionError && (
        <p className="status-error">
          <span className="status-label">Error:</span> {actionError}
        </p>
      )}

      {state.kind === "ok" && (
        <>
          <p>
            <span className="status-label">Plan date:</span> {state.plan.plan_date}
          </p>
          {state.plan.items.length === 0 ? (
            <p>No items in today's plan yet.</p>
          ) : (
            <ul>
              {state.plan.items.map((item) => {
                const practiceLink = practiceHref(item) ?? lexiconPracticeHref(item);
                return (
                  <li key={item.id}>
                    <p>
                      <span className="status-label">{item.title}</span> ({item.activity},{" "}
                      {item.est_min} min, {item.status})
                    </p>
                    <p>
                      <span className="status-label">Reason:</span> {item.reason.text}
                    </p>
                    {item.activity === "conversation" && (
                      <p>
                        <a href="/talk/">Start conversation</a>
                      </p>
                    )}
                    {practiceLink && (
                      <p>
                        <a href={practiceLink}>Start practice</a>
                      </p>
                    )}
                    {(item.status === "open" || item.status === "accepted") && (
                      <p>
                        {item.status === "open" && (
                          <button
                            type="button"
                            disabled={busyId === item.id}
                            onClick={() => void handleAccept(item.id)}
                          >
                            Accept
                          </button>
                        )}
                        {item.status === "open" && " "}
                        <button
                          type="button"
                          disabled={busyId === item.id}
                          onClick={() => void handleSkip(item.id)}
                        >
                          Skip
                        </button>
                      </p>
                    )}
                  </li>
                );
              })}
            </ul>
          )}
        </>
      )}
    </main>
  );
}