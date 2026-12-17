"use client";

import { FormEvent, useEffect, useState } from "react";

import {
  ApiError,
  changePassword,
  createFact,
  deleteAccount,
  deleteAllData,
  deleteFact,
  deleteSession,
  downloadExport,
  getHealth,
  getMe,
  getProfile,
  listFacts,
  listSessions,
  patchFact,
  patchMe,
  putProfile,
} from "@/api/client";
import { isHostedBuild } from "@/api/token";
import type { HealthResponse, ProfileFact, ProfileUpdate, SessionSummary } from "@/api/types";
import { StateView } from "@/components/StateView";

const KEY_MAX = 60;
const VALUE_MAX = 300;
const LEVELS = ["A2", "B1", "B2", "C1"] as const;
const ACCENTS = ["General American", "British", "either"] as const;

type AccountState =
  | { kind: "loading" }
  | { kind: "error"; message: string }
  | { kind: "ok" };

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
  const [accountState, setAccountState] = useState<AccountState>({ kind: "loading" });
  const [authKind, setAuthKind] = useState<"password" | "google">("password");
  const [headerEmail, setHeaderEmail] = useState<string | null>(null);
  const [displayName, setDisplayName] = useState("");
  const [email, setEmail] = useState("");
  const [emailPassword, setEmailPassword] = useState("");
  const [l1, setL1] = useState("");
  const [goal, setGoal] = useState("");
  const [accent, setAccent] = useState("");
  const [selfLevel, setSelfLevel] = useState("");
  const [minutes, setMinutes] = useState("");
  const [interests, setInterests] = useState("");
  const [youError, setYouError] = useState<string | null>(null);
  const [profileError, setProfileError] = useState<string | null>(null);
  const [saveProfileBusy, setSaveProfileBusy] = useState(false);
  const [saveEmailBusy, setSaveEmailBusy] = useState(false);
  const [profileSavedMessage, setProfileSavedMessage] = useState<string | null>(null);
  const [emailSavedMessage, setEmailSavedMessage] = useState<string | null>(null);
  const [showChangePassword, setShowChangePassword] = useState(false);
  const [currentPassword, setCurrentPassword] = useState("");
  const [newPassword, setNewPassword] = useState("");
  const [changePasswordBusy, setChangePasswordBusy] = useState(false);
  const [changePasswordError, setChangePasswordError] = useState<string | null>(null);
  const [passwordSavedMessage, setPasswordSavedMessage] = useState<string | null>(null);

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
  const isPasswordAuth = authKind === "password";

  function buildProfilePutBody(): ProfileUpdate {
    const l1Value = l1.trim();
    const goalValue = goal.trim();
    const body: ProfileUpdate = {
      display_name: displayName.trim(),
      l1: l1Value,
      goals: [goalValue],
    };
    if (accent) {
      body.target_accent = accent;
    }
    if (selfLevel) {
      body.self_level = selfLevel;
    }
    const minutesText = minutes.trim();
    if (minutesText !== "") {
      body.available_min_per_day = Number.parseInt(minutesText, 10);
    }
    const interestList = interests
      .split(",")
      .map((item) => item.trim())
      .filter((item) => item.length > 0);
    if (interestList.length > 0) {
      body.interests = interestList;
    }
    return body;
  }

  async function loadAccount() {
    setAccountState({ kind: "loading" });
    try {
      const [me, profile] = await Promise.all([getMe(), getProfile()]);
      setAuthKind(me.auth_kind);
      setHeaderEmail(me.display_email);
      setEmail(me.display_email ?? "");
      setDisplayName(profile.display_name ?? "");
      setL1(profile.l1 ?? "");
      setGoal(profile.goals[0] ?? "");
      const accentValue = profile.target_accent ?? "";
      setAccent(ACCENTS.includes(accentValue as (typeof ACCENTS)[number]) ? accentValue : "");
      const levelValue = profile.self_level ?? "";
      setSelfLevel(LEVELS.includes(levelValue as (typeof LEVELS)[number]) ? levelValue : "");
      setMinutes(
        profile.available_min_per_day === null ? "" : String(profile.available_min_per_day),
      );
      setInterests(profile.interests.join(", "));
      setAccountState({ kind: "ok" });
    } catch (err) {
      setAccountState({ kind: "error", message: asMessage(err) });
    }
  }

  async function handleSaveProfile(e: FormEvent) {
    e.preventDefault();
    setProfileSavedMessage(null);
    const l1Value = l1.trim();
    const goalValue = goal.trim();
    if (!l1Value || !goalValue) {
      setProfileError("Native language and main goal are required.");
      return;
    }
    const minutesText = minutes.trim();
    if (minutesText !== "") {
      const parsed = Number.parseInt(minutesText, 10);
      if (!Number.isInteger(parsed) || parsed < 0 || parsed > 1440) {
        setProfileError("Minutes per day must be a whole number from 0 to 1440.");
        return;
      }
    }
    setSaveProfileBusy(true);
    setProfileError(null);
    try {
      await putProfile(buildProfilePutBody());
      setProfileSavedMessage("Profile saved");
    } catch (err) {
      setProfileError(asMessage(err));
    } finally {
      setSaveProfileBusy(false);
    }
  }

  async function handleSaveEmail(e: FormEvent) {
    e.preventDefault();
    setEmailSavedMessage(null);
    const emailValue = email.trim();
    if (!emailValue) {
      setYouError("Email is required.");
      return;
    }
    if (emailPassword.length < 8) {
      setYouError("Enter your current password (8 characters or more).");
      return;
    }
    setSaveEmailBusy(true);
    setYouError(null);
    try {
      const me = await patchMe({
        display_email: emailValue,
        current_password: emailPassword,
      });
      setHeaderEmail(me.display_email);
      setEmail(me.display_email ?? emailValue);
      setEmailPassword("");
      setEmailSavedMessage("Email updated");
    } catch (err) {
      setYouError(asMessage(err));
    } finally {
      setSaveEmailBusy(false);
    }
  }

  async function handleChangePassword(e: FormEvent) {
    e.preventDefault();
    setPasswordSavedMessage(null);
    if (currentPassword.length < 8 || currentPassword.length > 128) {
      setChangePasswordError("Current password must be 8–128 characters.");
      return;
    }
    if (newPassword.length < 8 || newPassword.length > 128) {
      setChangePasswordError("New password must be 8–128 characters.");
      return;
    }
    setChangePasswordBusy(true);
    setChangePasswordError(null);
    try {
      await changePassword({
        current_password: currentPassword,
        new_password: newPassword,
      });
      setCurrentPassword("");
      setNewPassword("");
      setShowChangePassword(false);
      setPasswordSavedMessage("Password updated");
    } catch (err) {
      setChangePasswordError(asMessage(err));
    } finally {
      setChangePasswordBusy(false);
    }
  }

  useEffect(() => {
    void loadAccount();
  }, []);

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
    <main id="main-content" className="settings-screen">
      <h1>Settings and data</h1>
      <p>
        <a href="/">Setup</a>
        {" · "}
        <a href="/history/">History</a>
      </p>

      {accountState.kind === "loading" && <StateView variant="loading" label="Account" />}
      {accountState.kind === "error" && (
        <StateView
          variant="error"
          message={accountState.message}
          onRetry={() => void loadAccount()}
        />
      )}
      {accountState.kind === "ok" && (
        <>
          <section aria-labelledby="you-heading">
            <h2 id="you-heading">You</h2>
            {displayName.trim() && headerEmail ? (
              <p>
                {displayName.trim()} — {headerEmail}
              </p>
            ) : null}
            <label htmlFor="settings-display-name">Display name</label>
            <input
              id="settings-display-name"
              value={displayName}
              onChange={(ev) => setDisplayName(ev.target.value)}
              autoComplete="name"
            />
            {isPasswordAuth ? (
              <>
                <form onSubmit={(e) => void handleSaveEmail(e)} aria-labelledby="you-heading">
                  <label htmlFor="settings-email">Email</label>
                  <input
                    id="settings-email"
                    type="email"
                    value={email}
                    onChange={(ev) => setEmail(ev.target.value)}
                    autoComplete="email"
                  />
                  <label htmlFor="settings-email-password">Current password (to change email)</label>
                  <input
                    id="settings-email-password"
                    type="password"
                    value={emailPassword}
                    onChange={(ev) => setEmailPassword(ev.target.value)}
                    autoComplete="current-password"
                  />
                  <p>
                    <button type="submit" disabled={saveEmailBusy}>
                      {saveEmailBusy ? "Saving…" : "Update email"}
                    </button>
                  </p>
                  {emailSavedMessage && <p>{emailSavedMessage}</p>}
                </form>
                <p>
                  <button
                    type="button"
                    onClick={() => {
                      setShowChangePassword((prev) => !prev);
                      setChangePasswordError(null);
                      setPasswordSavedMessage(null);
                    }}
                  >
                    Change password
                  </button>
                </p>
                {showChangePassword && (
                  <form onSubmit={(e) => void handleChangePassword(e)}>
                    <label htmlFor="settings-current-password">Current password</label>
                    <input
                      id="settings-current-password"
                      type="password"
                      value={currentPassword}
                      onChange={(ev) => setCurrentPassword(ev.target.value)}
                      autoComplete="current-password"
                    />
                    <label htmlFor="settings-new-password">New password</label>
                    <input
                      id="settings-new-password"
                      type="password"
                      value={newPassword}
                      onChange={(ev) => setNewPassword(ev.target.value)}
                      autoComplete="new-password"
                    />
                    {changePasswordError && (
                      <p className="status-error">
                        <span className="status-label">Error:</span> {changePasswordError}
                      </p>
                    )}
                    <p>
                      <button type="submit" disabled={changePasswordBusy}>
                        {changePasswordBusy ? "Saving…" : "Update password"}
                      </button>
                    </p>
                  </form>
                )}
                {passwordSavedMessage && <p>{passwordSavedMessage}</p>}
              </>
            ) : (
              <>
                <p>
                  <span className="status-label">Email:</span> {headerEmail ?? email}
                </p>
                <p>Managed by Google</p>
              </>
            )}
            {youError && (
              <p className="status-error">
                <span className="status-label">Error:</span> {youError}
              </p>
            )}
          </section>

          <section aria-labelledby="learning-heading">
            <h2 id="learning-heading">Learning</h2>
            <form onSubmit={(e) => void handleSaveProfile(e)} aria-labelledby="learning-heading">
              <label htmlFor="settings-l1">Native language</label>
              <input
                id="settings-l1"
                value={l1}
                onChange={(ev) => setL1(ev.target.value)}
                autoComplete="language"
              />
              <label htmlFor="settings-goal">Main goal</label>
              <textarea
                id="settings-goal"
                value={goal}
                onChange={(ev) => setGoal(ev.target.value)}
                rows={3}
              />
              <label htmlFor="settings-accent">Target accent</label>
              <select
                id="settings-accent"
                value={accent}
                onChange={(ev) => setAccent(ev.target.value)}
              >
                <option value="">Either / not sure</option>
                {ACCENTS.map((item) => (
                  <option key={item} value={item}>
                    {item}
                  </option>
                ))}
              </select>
              <label htmlFor="settings-level">Self level</label>
              <select
                id="settings-level"
                value={selfLevel}
                onChange={(ev) => setSelfLevel(ev.target.value)}
              >
                <option value="">Not set</option>
                {LEVELS.map((item) => (
                  <option key={item} value={item}>
                    {item}
                  </option>
                ))}
              </select>
              <label htmlFor="settings-minutes">Minutes per day</label>
              <input
                id="settings-minutes"
                inputMode="numeric"
                value={minutes}
                onChange={(ev) => setMinutes(ev.target.value.replace(/\D/g, ""))}
              />
              <label htmlFor="settings-interests">Interests (comma-separated)</label>
              <input
                id="settings-interests"
                value={interests}
                onChange={(ev) => setInterests(ev.target.value)}
              />
              {profileError && (
                <p className="status-error">
                  <span className="status-label">Error:</span> {profileError}
                </p>
              )}
              {profileSavedMessage && <p>{profileSavedMessage}</p>}
              <p>
                <button type="submit" disabled={saveProfileBusy}>
                  {saveProfileBusy ? "Saving…" : "Save profile"}
                </button>
              </p>
            </form>
          </section>
        </>
      )}

      <section aria-labelledby="models-settings-heading">
        <h2 id="models-settings-heading">Models</h2>
        {health.kind === "loading" && <StateView variant="loading" label="Models" />}
        {health.kind === "error" && (
          <StateView variant="error" message={health.message} />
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
          Learner speech is not stored after analysis finishes. Review quotes your words as text only.
          Observations and metrics stay. This screen cannot change retention.
        </p>
      </section>

      <section aria-labelledby="correction-heading">
        <h2 id="correction-heading">Live correction</h2>
        <p>Corrections stay off during conversation and appear in Review. There is no toggle.</p>
      </section>

      <section aria-labelledby="facts-heading">
        <h2 id="facts-heading">Personal facts</h2>
        {factsState.kind === "loading" && <StateView variant="loading" label="Facts" />}
        {factsState.kind === "error" && (
          <StateView variant="error" message={factsState.message} />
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
        {exportBusy && <StateView variant="jobRunning" label="Export" />}
        <button type="button" disabled={exportBusy} onClick={() => void handleExport()}>
          Download my data
        </button>
      </section>

      <section aria-labelledby="sessions-heading">
        <h2 id="sessions-heading">Sessions</h2>
        {sessionsState.kind === "loading" && <StateView variant="loading" label="Sessions" />}
        {sessionsState.kind === "error" && (
          <StateView variant="error" message={sessionsState.message} />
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