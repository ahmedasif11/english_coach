"use client";

import { useEffect, useState } from "react";

import { ApiError, createSession, listScenarios } from "@/api/client";
import type { ScenarioCatalogEntry } from "@/api/types";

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

  async function handleStart(scenarioId: string) {
    setBusyId(scenarioId);
    setStartError(null);
    const level = levels[scenarioId] ?? "default";
    try {
      const session = await createSession({
        mode: "conversation",
        scenario_id: scenarioId,
        level,
      });
      window.location.href = `/talk/?session=${session.id}`;
    } catch (err) {
      const message = err instanceof ApiError ? err.message : "Could not start scenario.";
      setStartError(message);
      setBusyId(null);
    }
  }

  return (
    <main className="scenarios-screen">
      <h1>Scenarios</h1>
      <p>
        <a href="/today/">Today</a>
        {" · "}
        <a href="/">Setup</a>
        {" · "}
        <a href="/words/">Words</a>
        {" · "}
        <a href="/week/">Week</a>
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
      {startError && (
        <p className="status-error">
          <span className="status-label">Error:</span> {startError}
        </p>
      )}

      {state.kind === "ok" && (
        <ul>
          {state.scenarios.map((scenario) => (
            <li key={scenario.id}>
              <h2>{scenario.title}</h2>
              <p>{scenario.steer}</p>
              <p className="status-label">Goals</p>
              <ul>
                {scenario.goals.map((goal) => (
                  <li key={goal.id}>{goal.text}</li>
                ))}
              </ul>
              <p>
                <label htmlFor={`level-${scenario.id}`}>
                  <span className="status-label">Level:</span>
                </label>{" "}
                <select
                  id={`level-${scenario.id}`}
                  value={levels[scenario.id] ?? "default"}
                  onChange={(e) =>
                    setLevels((prev) => ({
                      ...prev,
                      [scenario.id]: e.target.value as Level,
                    }))
                  }
                >
                  <option value="easier">Easier</option>
                  <option value="default">Default</option>
                  <option value="harder">Harder</option>
                </select>
              </p>
              <p>
                <button
                  type="button"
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