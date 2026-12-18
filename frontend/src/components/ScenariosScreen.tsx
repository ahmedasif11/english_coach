"use client";

import { useEffect, useState } from "react";

import { ApiError, createSession, listScenarios } from "@/api/client";
import type { ScenarioCatalogEntry } from "@/api/types";
import { SessionActivePrompt } from "@/components/SessionActivePrompt";
import { StateView } from "@/components/StateView";
import { isSessionActiveError } from "@/lib/sessionActive";
import { StatusChip } from "@/components/StatusChip";

type LoadState =
  | { kind: "loading" }
  | { kind: "ok"; scenarios: ScenarioCatalogEntry[] }
  | { kind: "error"; message: string };

type Level = "easier" | "default" | "harder";

export function ScenariosScreen() {
  const [state, setState] = useState<LoadState>({ kind: "loading" });
  const [levels, setLevels] = useState<Record<string, Level>>({});
  const [busyId, setBusyId] = useState<string | null>(null);
  const [startError, setStartError] = useState<string | null>(null);
  const [sessionActiveExtras, setSessionActiveExtras] = useState<Record<string, unknown> | null>(
    null,
  );
  const [pendingScenarioId, setPendingScenarioId] = useState<string | null>(null);

  useEffect(() => {
    let cancelled = false;
    async function load() {
      try {
        const scenarios = await listScenarios();
        if (!cancelled) {
          const initial: Record<string, Level> = {};
          for (const s of scenarios) {
            initial[s.id] = "default";
          }
          setLevels(initial);
          setState({ kind: "ok", scenarios });
        }
      } catch (err) {
        if (!cancelled) {
          const message = err instanceof ApiError ? err.message : "Could not load scenarios.";
          setState({ kind: "error", message });
        }
      }
    }
    void load();
    return () => {
      cancelled = true;
    };
  }, []);

  async function handleStart(scenarioId: string, replaceActive?: "abandon") {
    setBusyId(scenarioId);
    setStartError(null);
    setSessionActiveExtras(null);
    const level = levels[scenarioId] ?? "default";
    try {
      const session = await createSession({
        mode: "conversation",
        scenario_id: scenarioId,
        level,
        ...(replaceActive ? { replace_active: replaceActive } : {}),
      });
      window.location.href = `/talk/?session=${session.id}`;
    } catch (err) {
      if (isSessionActiveError(err)) {
        setSessionActiveExtras(err.extras ?? {});
        setPendingScenarioId(scenarioId);
        setBusyId(null);
        return;
      }
      const message = err instanceof ApiError ? err.message : "Could not start scenario.";
      setStartError(message);
      setBusyId(null);
    }
  }

  return (
    <main id="main-content" className="scenarios-screen">
      <h1>Scenarios</h1>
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
          <a href="/week/">Week</a>
        </li>
      </ul>

      {state.kind === "loading" && <StateView variant="loading" label="Scenarios" />}
      {state.kind === "error" && <StateView variant="error" message={state.message} />}
      {startError && <StateView variant="error" message={startError} />}
      {sessionActiveExtras && pendingScenarioId && (
        <SessionActivePrompt
          extras={sessionActiveExtras}
          busy={busyId === pendingScenarioId}
          onStartInstead={() => void handleStart(pendingScenarioId, "abandon")}
        />
      )}

      {state.kind === "ok" && state.scenarios.length === 0 && (
        <StateView
          variant="empty"
          message="No scenarios available."
          actionLabel="Back to Today"
          onAction={() => {
            window.location.href = "/today/";
          }}
        />
      )}

      {state.kind === "ok" && (
        <ul>
          {state.scenarios.map((scenario) => (
            <li key={scenario.id} className="panel">
              <h2>{scenario.title}</h2>
              <p>{scenario.steer}</p>
              <p className="status-label">Goals</p>
              <ul>
                {scenario.goals.map((goal) => (
                  <li key={goal.id}>{goal.text}</li>
                ))}
              </ul>
              <p>
                <span className="status-label">Level:</span>
              </p>
              <ul className="filter-chips" role="list">
                {(["easier", "default", "harder"] as const).map((lvl) => (
                  <li key={lvl}>
                    <button
                      type="button"
                      aria-pressed={(levels[scenario.id] ?? "default") === lvl}
                      onClick={() =>
                        setLevels((prev) => ({
                          ...prev,
                          [scenario.id]: lvl,
                        }))
                      }
                    >
                      {lvl === "easier" ? "Easier" : lvl === "harder" ? "Harder" : "Default"}
                    </button>
                  </li>
                ))}
              </ul>
              <p>
                <StatusChip label={levels[scenario.id] ?? "default"} mark="ring" />
              </p>
              <p>
                <button
                  type="button"
                  className="btn-primary"
                  disabled={busyId === scenario.id}
                  onClick={() => void handleStart(scenario.id)}
                >
                  Start scenario
                </button>
              </p>
            </li>
          ))}
        </ul>
      )}
    </main>
  );
}