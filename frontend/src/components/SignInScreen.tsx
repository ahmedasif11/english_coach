"use client";

import { FormEvent, useState } from "react";

import { ApiError, loginWithGoogleIdToken } from "@/api/client";

type SignInScreenProps = {
  onSignedIn: () => void;
};

export function SignInScreen({ onSignedIn }: SignInScreenProps) {
  const [idToken, setIdToken] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  async function handleSubmit(event: FormEvent) {
    event.preventDefault();
    setError(null);
    const trimmed = idToken.trim();
    if (!trimmed) {
      setError("ID token is required.");
      return;
    }
    setBusy(true);
    try {
      await loginWithGoogleIdToken(trimmed);
      onSignedIn();
    } catch (err) {
      const message = err instanceof ApiError ? err.message : "Sign-in failed.";
      setError(message);
    } finally {
      setBusy(false);
    }
  }

  return (
    <main className="sign-in-screen">
      <h1>Sign in</h1>
      <p>
        Paste the Google-shaped ID token issued for this app. The UI does not load Google scripts or open
        external sign-in pages.
      </p>
      <form onSubmit={(e) => void handleSubmit(e)}>
        <label htmlFor="google-id-token">ID token</label>
        <textarea
          id="google-id-token"
          value={idToken}
          onChange={(e) => setIdToken(e.target.value)}
          autoComplete="off"
          rows={6}
        />
        {error && (
          <p className="status-error">
            <span className="status-label">Error:</span> {error}
          </p>
        )}
        <p>
          <button type="submit" disabled={busy}>
            Sign in
          </button>
        </p>
      </form>
    </main>
  );
}