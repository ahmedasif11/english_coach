"use client";

import { useCallback, useEffect, useState } from "react";

import { ApiError, keepLexiconItem, listLexicon, skipLexiconItem } from "@/api/client";
import type { LexiconItem } from "@/api/types";
import { StateView } from "@/components/StateView";
import { StatusChip } from "@/components/StatusChip";

type LoadState =
  | { kind: "loading" }
  | { kind: "ok"; items: LexiconItem[] }
  | { kind: "error"; message: string };

const FILTERS: Array<{ value: string; label: string }> = [
  { value: "", label: "All" },
  { value: "proposed", label: "Proposed" },
  { value: "learning", label: "Learning" },
  { value: "used_unprompted", label: "Used unprompted" },
  { value: "established", label: "Established" },
  { value: "skipped", label: "Skipped" },
];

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
    setState({ kind: "loading" });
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
    <main id="main-content" className="words-screen">
      <h1>Words</h1>
      <ul className="secondary-nav" aria-label="Secondary">
        <li>
          <a href="/today/">Today</a>
        </li>
        <li>
          <a href="/">Setup</a>
        </li>
        <li>
          <a href="/scenarios/">Scenarios</a>
        </li>
        <li>
          <a href="/week/">Week</a>
        </li>
      </ul>

      <span className="section-divider">Filter</span>
      <ul className="filter-chips" role="list">
        {FILTERS.map((f) => (
          <li key={f.value || "all"}>
            <button
              type="button"
              aria-pressed={statusFilter === f.value}
              onClick={() => setStatusFilter(f.value)}
            >
              {f.label}
            </button>
          </li>
        ))}
      </ul>

      {state.kind === "loading" && <StateView variant="loading" label="Words" />}
      {state.kind === "error" && (
        <StateView variant="error" message={state.message} onRetry={() => void reload()} />
      )}
      {actionError && (
        <StateView variant="error" message={actionError} onRetry={() => setActionError(null)} />
      )}

      {state.kind === "ok" && (
        <>
          {state.items.length === 0 ? (
            <StateView
              variant="empty"
              message="No words in this list."
              actionLabel="Back to Today"
              onAction={() => {
                window.location.href = "/today/";
              }}
            />
          ) : (
            <ul>
              {state.items.map((item) => (
                <li key={item.id} className="panel">
                  <p>
                    <span className="status-label">{item.lemma}</span>
                  </p>
                  <p>
                    <StatusChip
                      label={item.status}
                      mark="diamond"
                      confirmed={item.status === "established"}
                    />
                    {item.source ? <StatusChip label={item.source} confirmed={false} mark="ring" /> : null}
                    {item.cefr_band ? (
                      <StatusChip label={item.cefr_band} mark="square" />
                    ) : null}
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
                      </button>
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