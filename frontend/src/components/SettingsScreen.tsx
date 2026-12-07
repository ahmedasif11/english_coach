"use client";

import { FormEvent, useEffect, useState } from "react";

import {
  ApiError,
  createFact,
  deleteAccount,
  deleteAllData,
  deleteFact,
  deleteSession,
  downloadExport,
  getHealth,
  listFacts,
  listSessions,
  patchFact,
} from "@/api/client";
import { isHostedBuild } from "@/api/token";
import type { HealthResponse, ProfileFact, SessionSummary } from "@/api/types";

const KEY_MAX = 60;
const VALUE_MAX = 300;

type FactsState =
  | { kind: "loading" }
  | { kind: "ok"; facts: ProfileFact[] }
  | { kind: "error"; message: string };

type SessionsState =
  | { kind: "loading" }
  | { kind: "ok"; sessions: SessionSummary[] }
  | { kind: "error"; message: string };

type HealthState =
  | { kind: "loading" }
  | { kind: "ok"; data: HealthResponse }
  | { kind: "error"; message: string };

function asMessage(err: unknown): string {
  return err instanceof ApiError ? err.message : "Request failed";
}

export function SettingsScreen() {
  const [health, setHealth] = useState<HealthState>({ kind: "loading" });
  const [factsState, setFactsState] = useState<FactsState>({ kind: "loading" });
  const [sessionsState, setSessionsState] = useState<SessionsState>({ kind: "loading" });

  const [newKey, setNewKey] = useState("");
  const [newValue, setNewValue] = useState("");
  const [newPinned, setNewPinned] = useState(false);
  const [factFormError, setFactFormError] = useState<string | null>(null);
  const [addBusy, setAddBusy] = useState(false);

  const [editingId, setEditingId] = useState<number | null>(null);
  const [editValue, setEditValue] = useState("");
  const [editPinned, setEditPinned] = useState(false);
  const [editError, setEditError] = useState<string | null>(null);

  const [actionError, setActionError] = useState<string | null>(null);
  const [exportBusy, setExportBusy] = useState(false);
  const [pendingSessionDelete, setPendingSessionDelete] = useState<number | null>(null);
  const [deleteAllInput, setDeleteAllInput] = useState("");
  const [deleteAllBusy, setDeleteAllBusy] = useState(false);
  const [deleteAllSuccess, setDeleteAllSuccess] = useState(false);
  const [deleteAccountInput, setDeleteAccountInput] = useState("");
  const [deleteAccountBusy, setDeleteAccountBusy] = useState(false);
  const [deleteAccountSuccess, setDeleteAccountSuccess] = useState(false);

  const hosted = isHostedBuild();

  useEffect(() => {
    let cancelled = false;
    async function load() {
      try {
        const data = await getHealth();
        if (!cancelled) {
          setHealth({ kind: "ok", data });
        }
      } catch (err) {
        if (!cancelled) {
          setHealth({ kind: "error", message: asMessage(err) });
        }
      }
      try {
        const data = await listFacts();
        if (!cancelled) {
          setFactsState({ kind: "ok", facts: data.facts });
        }
      } catch (err) {
        if (!cancelled) {
          setFactsState({ kind: "error", message: asMessage(err) });
        }
      }
      try {
        const data = await listSessions(50, 0);
        if (!cancelled) {
          setSessionsState({ kind: "ok", sessions: data.sessions });
        }
      } catch (err) {
        if (!cancelled) {
          setSessionsState({ kind: "error", message: asMessage(err) });
        }
      }
    }
    void load();
    return () => {
      cancelled = true;
    };
  }, []);

  async function handleAddFact(e: FormEvent) {
    e.preventDefault();
    setFactFormError(null);
    const key = newKey.trim();
    const value = newValue.trim();
    if (!key || !value) {
      setFactFormError("Key and value are required.");
      return;
    }
    setAddBusy(true);
    try {
      const created = await createFact({ key, value, pinned: newPinned });
      setFactsState((prev) =>
        prev.kind === "ok" ? { kind: "ok", facts: [...prev.facts, created] } : prev,
      );
      setNewKey("");
      setNewValue("");
      setNewPinned(false);
    } catch (err) {
      setFactFormError(asMessage(err));
    } finally {
      setAddBusy(false);
    }
  }

  function startEdit(fact: ProfileFact) {
    setEditingId(fact.id);
    setEditValue(fact.value);
    setEditPinned(fact.pinned);
    setEditError(null);
  }

  async function saveEdit(factId: number) {
    setEditError(null);
    const value = editValue.trim();
    if (!value) {
      setEditError("Value is required.");
      return;
    }
    try {
      const updated = await patchFact(factId, { value, pinned: editPinned });
      setFactsState((prev) =>
        prev.kind === "ok"
          ? { kind: "ok", facts: prev.facts.map((f) => (f.id === factId ? updated : f)) }
          : prev,
      );
      setEditingId(null);
    } catch (err) {
      setEditError(asMessage(err));
    }
  }

  async function handleDeleteFact(factId: number) {
    setActionError(null);
    try {
      await deleteFact(factId);
      setFactsState((prev) =>
        prev.kind === "ok" ? { kind: "ok", facts: prev.facts.filter((f) => f.id !== factId) } : prev,
      );
    } catch (err) {
      setActionError(asMessage(err));
    }
  }

  async function handleExport() {
    setActionError(null);
    setExportBusy(true);
    try {
      const { blob, filename } = await downloadExport();
      const url = URL.createObjectURL(blob);
      const anchor = document.createElement("a");
      anchor.href = url;
      anchor.download = filename;
      anchor.click();
      URL.revokeObjectURL(url);
    } catch (err) {
      setActionError(asMessage(err));
    } finally {
      setExportBusy(false);
    }
  }

  async function confirmDeleteSession(sessionId: number) {
    setActionError(null);
    try {
      await deleteSession(sessionId);
      setSessionsState((prev) =>
        prev.kind === "ok"
          ? { kind: "ok", sessions: prev.sessions.filter((s) => s.id !== sessionId) }
          : prev,
      );
      setPendingSessionDelete(null);
    } catch (err) {
      setActionError(asMessage(err));
    }
  }

  async function handleDeleteAccount() {
    setActionError(null);
    setDeleteAccountSuccess(false);
    setDeleteAccountBusy(true);
    try {
      await deleteAccount();
      setDeleteAccountSuccess(true);
      setFactsState({ kind: "ok", facts: [] });
      setSessionsState({ kind: "ok", sessions: [] });
      setDeleteAccountInput("");
    } catch (err) {
      setActionError(asMessage(err));
    } finally {
      setDeleteAccountBusy(false);
    }
  }

  async function handleDeleteAll() {
    setActionError(null);
    setDeleteAllSuccess(false);
    setDeleteAllBusy(true);
    try {
      await deleteAllData({ confirm: "DELETE" });
      setDeleteAllSuccess(true);
      setFactsState({ kind: "ok", facts: [] });
      setSessionsState({ kind: "ok", sessions: [] });
      setDeleteAllInput("");
    } catch (err) {
      setActionError(asMessage(err));
    } finally {
      setDeleteAllBusy(false);
    }
  }

  const deleteAllEnabled = deleteAllInput === "DELETE" && !deleteAllBusy;
  const deleteAccountEnabled = deleteAccountInput === "DELETE" && !deleteAccountBusy;

  return (
    <main className="settings-screen">
      <h1>Settings and data</h1>
      <p>
        <a href="/">Setup</a>
        {" · "}
        <a href="/history/">History</a>
      </p>

      <section aria-labelledby="models-settings-heading">
        <h2 id="models-settings-heading">Models</h2>
        {health.kind === "loading" && <p>Loading model status…</p>}
        {health.kind === "error" && (
          <p className="status-error">
            <span className="status-label">Error:</span> {health.message}
          </p>
        )}
        {health.kind === "ok" && <ModelRoleList health={health.data} />}
      </section>

      <section aria-labelledby="voice-heading">
        <h2 id="voice-heading">Coach voice</h2>
        <p>
          The coach voice is the Kokoro default in the server model config. This screen cannot change it.
        </p>
      </section>

      <section aria-labelledby="retention-heading">
        <h2 id="retention-heading">Audio retention</h2>
        <p>
          Learner audio follows the server setting (default 90 days; 0 means after analysis; forever is
          allowed). Observations stay when audio is removed. This screen cannot change the number.
        </p>
      </section>

      <section aria-labelledby="correction-heading">
        <h2 id="correction-heading">Live correction</h2>
        <p>Corrections stay off during conversation and appear in Review. There is no toggle.</p>
      </section>

      <section aria-labelledby="facts-heading">
        <h2 id="facts-heading">Personal facts</h2>
        {factsState.kind === "loading" && <p>Loading facts…</p>}
        {factsState.kind === "error" && (
          <p className="status-error">
            <span className="status-label">Error:</span> {factsState.message}
          </p>
        )}
        {factsState.kind === "ok" && factsState.facts.length === 0 && <p>No facts yet.</p>}
        {factsState.kind === "ok" && factsState.facts.length > 0 && (
          <ul className="fact-list">
            {factsState.facts.map((fact) => (
              <li key={fact.id}>
                {editingId === fact.id ? (
                  <div className="fact-edit">
                    <p>
                      <span className="status-label">Key:</span> {fact.key}
                    </p>
                    <label htmlFor={`edit-value-${fact.id}`}>Value</label>
                    <textarea
                      id={`edit-value-${fact.id}`}
                      value={editValue}
                      maxLength={VALUE_MAX}
                      onChange={(ev) => setEditValue(ev.target.value)}
                    />
                    <label htmlFor={`edit-pinned-${fact.id}`}>
                      <input
                        id={`edit-pinned-${fact.id}`}
                        type="checkbox"
                        checked={editPinned}
                        onChange={(ev) => setEditPinned(ev.target.checked)}
                      />{" "}
                      Pinned
                    </label>
                    {editError && (
                      <p className="status-error">
                        <span className="status-label">Error:</span> {editError}
                      </p>
                    )}
                    <p>
                      <button type="button" onClick={() => void saveEdit(fact.id)}>
                        Save
                      </button>{" "}
                      <button type="button" onClick={() => setEditingId(null)}>
                        Cancel
                      </button>
                    </p>
                  </div>
                ) : (
                  <>
                    <span className="status-label">{fact.key}:</span> {fact.value}
                    {fact.pinned ? " (Pinned)" : ""}{" "}
                    <button type="button" onClick={() => startEdit(fact)}>
                      Edit
                    </button>{" "}
                    <button type="button" onClick={() => void handleDeleteFact(fact.id)}>
                      Delete
                    </button>
                  </>
                )}
              </li>
            ))}
          </ul>
        )}

        <form onSubmit={(e) => void handleAddFact(e)} aria-labelledby="facts-heading">
          <h3>Add a fact</h3>
          <label htmlFor="fact-key">Key</label>
          <input
            id="fact-key"
            value={newKey}
            maxLength={KEY_MAX}
            onChange={(ev) => setNewKey(ev.target.value)}
          />
          <label htmlFor="fact-value">Value</label>
          <textarea
            id="fact-value"
            value={newValue}
            maxLength={VALUE_MAX}
            onChange={(ev) => setNewValue(ev.target.value)}
          />
          <label htmlFor="fact-pinned">
            <input
              id="fact-pinned"
              type="checkbox"
              checked={newPinned}
              onChange={(ev) => setNewPinned(ev.target.checked)}
            />{" "}
            Pinned
          </label>
          {factFormError && (
            <p className="status-error">
              <span className="status-label">Error:</span> {factFormError}
            </p>
          )}
          <p>
            <button type="submit" disabled={addBusy}>
              Add fact
            </button>
          </p>
        </form>
      </section>

      <section aria-labelledby="export-heading">
        <h2 id="export-heading">Export</h2>
        <button type="button" disabled={exportBusy} onClick={() => void handleExport()}>
          Download my data
        </button>
      </section>

      <section aria-labelledby="sessions-heading">
        <h2 id="sessions-heading">Sessions</h2>
        {sessionsState.kind === "loading" && <p>Loading sessions…</p>}
        {sessionsState.kind === "error" && (
          <p className="status-error">
            <span className="status-label">Error:</span> {sessionsState.message}
          </p>
        )}
        {sessionsState.kind === "ok" && sessionsState.sessions.length === 0 && <p>No sessions yet.</p>}
        {sessionsState.kind === "ok" && sessionsState.sessions.length > 0 && (
          <ul className="session-list">
            {sessionsState.sessions.map((s) => (
              <li key={s.id}>
                {s.id}: {s.mode ?? "unknown"} — {s.status ?? "unknown"}
                {s.started_at ? ` (${s.started_at})` : ""}{" "}
                {pendingSessionDelete === s.id ? (
                  <button type="button" onClick={() => void confirmDeleteSession(s.id)}>
                    Confirm delete
                  </button>
                ) : (
                  <button type="button" onClick={() => setPendingSessionDelete(s.id)}>
                    Delete session
                  </button>
                )}
              </li>
            ))}
          </ul>
        )}
      </section>

      {!hosted && (
        <section aria-labelledby="delete-all-heading">
          <h2 id="delete-all-heading">Delete all data</h2>
          <p>
            This removes sessions, audio, facts, and the profile. Type DELETE to confirm, then use the button.
          </p>
          <label htmlFor="delete-all-confirm">Confirmation</label>
          <input
            id="delete-all-confirm"
            value={deleteAllInput}
            onChange={(ev) => setDeleteAllInput(ev.target.value)}
            autoComplete="off"
          />
          <p>
            <button type="button" disabled={!deleteAllEnabled} onClick={() => void handleDeleteAll()}>
              Delete all data
            </button>
          </p>
          {deleteAllSuccess && <p>All personal data deleted</p>}
        </section>
      )}

      {hosted && (
        <section aria-labelledby="delete-account-heading">
          <h2 id="delete-account-heading">Delete account</h2>
          <p>
            This permanently deletes your account and personal data on the server. Type DELETE to confirm.
          </p>
          <label htmlFor="delete-account-confirm">Confirmation</label>
          <input
            id="delete-account-confirm"
            value={deleteAccountInput}
            onChange={(ev) => setDeleteAccountInput(ev.target.value)}
            autoComplete="off"
          />
          <p>
            <button type="button" disabled={!deleteAccountEnabled} onClick={() => void handleDeleteAccount()}>
              Delete account
            </button>
          </p>
          {deleteAccountSuccess && <p>Account deleted</p>}
        </section>
      )}

      {actionError && (
        <p className="status-error">
          <span className="status-label">Error:</span> {actionError}
        </p>
      )}
    </main>
  );
}

function ModelRoleList({ health }: { health: HealthResponse }) {
  const roles = health.models.roles ?? {};
  const names = Object.keys(roles);
  if (names.length === 0) {
    return <p>No model roles reported.</p>;
  }
  return (
    <ul>
      {names.map((name) => {
        const loaded = roles[name]?.loaded;
        const state = loaded ? "loaded" : "not loaded";
        return (
          <li key={name}>
            {name}: {state}
          </li>
        );
      })}
    </ul>
  );
}