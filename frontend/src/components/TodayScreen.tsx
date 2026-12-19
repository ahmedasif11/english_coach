"use client";

import { useCallback, useEffect, useState } from "react";

import { acceptPlanItem, ApiError, getPlanToday, skipPlanItem } from "@/api/client";
import type { PlanItem, TodayPlanResponse } from "@/api/types";
import { StateView } from "@/components/StateView";
import { StatusChip } from "@/components/StatusChip";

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

  const items =
    state.kind === "ok" ? state.plan.items.slice(0, 3) : [];

  return (
    <main id="main-content" className="today-screen">
      <h1>Today</h1>
      <ul className="secondary-nav" aria-label="More screens">
        <li>
          <a href="/">Setup</a>
        </li>
        <li>
          <a href="/progress/">Progress</a>
        </li>
        <li>
          <a href="/words/">Words</a>
        </li>
        <li>
          <a href="/scenarios/">Scenarios</a>
        </li>
        <li>
          <a href="/week/">Week</a>
        </li>
        <li>
          <a href="/talk/?mode=timed_talk">Timed talk</a>
        </li>
        <li>
          <a href="/talk/?mode=guided_talk">Coach me</a>
        </li>
        <li>
          <a href="/history/">History</a>
        </li>
        <li>
          <a href="/settings/">Settings</a>
        </li>
      </ul>

      {state.kind === "loading" && <StateView variant="loading" label="Plan" />}

      {state.kind === "error" && (
        <StateView variant="error" message={state.message} onRetry={() => void reload()} />
      )}

      {actionError && (
        <StateView variant="error" message={actionError} onRetry={() => setActionError(null)} />
      )}

      {state.kind === "ok" && (
        <>
          <p>
            <span className="status-label">Plan date:</span> {state.plan.plan_date}
          </p>
          {items.length === 0 ? (
            <StateView
              variant="empty"
              message="No items in today's plan yet."
              actionLabel="Start a conversation"
              onAction={() => {
                window.location.href = "/talk/";
              }}
            />
          ) : (
            <ul className="plan-list">
              {items.map((item) => {
                const practiceLink = practiceHref(item) ?? lexiconPracticeHref(item);
                return (
                  <li key={item.id} className="panel plan-item">
                    <p className="plan-item__title">{item.title}</p>
                    <p>
                      <StatusChip label={item.activity} />
                      <StatusChip label={`${item.est_min} min`} mark="ring" />
                      <StatusChip
                        label={item.status}
                        confirmed={item.status === "accepted"}
                        mark="diamond"
                      />
                    </p>
                    <p>
                      <span className="status-label">Reason:</span>{" "}
                      <StatusChip label={item.reason.text} confirmed={false} />
                    </p>
                    {item.activity === "conversation" && (
                      <p>
                        <a className="btn-primary" href="/talk/">
                          Start conversation
                        </a>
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