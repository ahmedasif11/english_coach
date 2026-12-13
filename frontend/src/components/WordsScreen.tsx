"use client";

import { useCallback, useEffect, useState } from "react";

import { ApiError, keepLexiconItem, listLexicon, skipLexiconItem } from "@/api/client";
import type { LexiconItem } from "@/api/types";

type LoadState =
  | { kind: "loading" }
  | { kind: "ok"; items: LexiconItem[] }
  | { kind: "error"; message: string };

function practiceHref(itemId: number): string {
  return `/practice/?lexicon=${itemId}`;
}

export function WordsScreen() {
  const [statusFilter, setStatusFilter] = useState<string>("");
  const [state, setState] = useState<LoadState>({ kind: "loading" });
  const [busyId, setBusyId] = useState<number | null>(null);
  const [actionError, setActionError] = useState<string | null>(null);

  const reload = useCallback(async () => {
    try {
      const items = await listLexicon(statusFilter || undefined);
      setState({ kind: "ok", items });
    } catch (err) {
      const message = err instanceof ApiError ? err.message : "Could not load words.";
      setState({ kind: "error", message });
    }
  }, [statusFilter]);

  useEffect(() => {
    void reload();
  }, [reload]);

  async function handleKeep(itemId: number) {
    setBusyId(itemId);
    setActionError(null);
    try {
      await keepLexiconItem(itemId);
      await reload();
    } catch (err) {
      const message = err instanceof ApiError ? err.message : "Could not keep word.";
      setActionError(message);
    } finally {
      setBusyId(null);
    }
  }

  async function handleSkip(itemId: number) {
    setBusyId(itemId);
    setActionError(null);
    try {
      await skipLexiconItem(itemId);
      await reload();
    } catch (err) {
      const message = err instanceof ApiError ? err.message : "Could not skip word.";
      setActionError(message);
    } finally {
      setBusyId(null);
    }
  }

  return (
    <main className="words-screen">
      <h1>Words</h1>
      <p>
        <a href="/today/">Today</a>
        {" · "}
        <a href="/">Setup</a>
        {" · "}
        <a href="/scenarios/">Scenarios</a>
        {" · "}
        <a href="/week/">Week</a>
      </p>

      <p>
        <label htmlFor="words-status-filter">
          <span className="status-label">Status:</span>
        </label>{" "}
        <select
          id="words-status-filter"
          value={statusFilter}
          onChange={(e) => setStatusFilter(e.target.value)}
        >
          <option value="">All</option>
          <option value="proposed">Proposed</option>
          <option value="learning">Learning</option>
          <option value="used_unprompted">Used unprompted</option>
          <option value="established">Established</option>
          <option value="skipped">Skipped</option>
        </select>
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
          {state.items.length === 0 ? (
            <p>No words in this list.</p>
          ) : (
            <ul>
              {state.items.map((item) => (
                <li key={item.id}>
                  <p>
                    <span className="status-label">{item.lemma}</span> ({item.status}
                    {item.source ? `, ${item.source}` : ""})
                  </p>
                  {item.fsrs_due && (
                    <p>
                      <span className="status-label">Due:</span> {item.fsrs_due}
                    </p>
                  )}
                  {item.status === "proposed" && (
                    <p>
                      <button
                        type="button"
                        disabled={busyId === item.id}
                        onClick={() => void handleKeep(item.id)}
                      >
                        Keep
                      </button>{" "}
                      <button
                        type="button"
                        disabled={busyId === item.id}
                        onClick={() => void handleSkip(item.id)}
                      >
                        Skip
                      </button>
                    </p>
                  )}
                  {(item.status === "learning" ||
                    item.status === "used_unprompted" ||
                    item.status === "established") && (
                    <p>
                      <a href={practiceHref(item.id)}>Practice this word</a>
                    </p>
                  )}
                </li>
              ))}
            </ul>
          )}
        </>
      )}
    </main>
  );
}