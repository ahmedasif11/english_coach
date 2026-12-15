"use client";

import { FormEvent, useState } from "react";

import { ApiError, loginWithEmailPassword } from "@/api/client";

type SignInScreenProps = {
  onSignedIn: () => void;
  onOpenSignUp: () => void;
};

export function SignInScreen({ onSignedIn, onOpenSignUp }: SignInScreenProps) {
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  async function handleSubmit(event: FormEvent) {
    event.preventDefault();
    setError(null);
    const trimmedEmail = email.trim();
    if (!trimmedEmail || !password) {
      setError("Email and password are required.");
      return;
    }
    setBusy(true);
    try {
      await loginWithEmailPassword(trimmedEmail, password);
      onSignedIn();
    } catch (err) {
      const message = err instanceof ApiError ? err.message : "Sign-in failed.";
      setError(message);
    } finally {
      setBusy(false);
    }
  }

  return (
    <main id="main-content" className="sign-in-screen panel">
      <h1>Log in</h1>
      <form onSubmit={(e) => void handleSubmit(e)}>
        <label htmlFor="login-email">Email</label>
        <input
          id="login-email"
          type="email"
          autoComplete="username"
          value={email}
          onChange={(e) => setEmail(e.target.value)}
        />
        <label htmlFor="login-password">Password</label>
        <input
          id="login-password"
          type="password"
          autoComplete="current-password"
          value={password}
          onChange={(e) => setPassword(e.target.value)}
        />
        {error && (
          <p className="status-error">
            <span className="status-label">Error:</span> {error}
          </p>
        )}
        <p>
          <button type="submit" className="btn-primary" disabled={busy}>
            Log in
          </button>
        </p>
      </form>
      <p>
        <button type="button" disabled aria-disabled="true" title="Not available">
          Sign up with Google
        </button>
      </p>
      <p className="google-unavailable">Not available</p>
      <p>
        <button type="button" onClick={onOpenSignUp}>
          Create an account
        </button>
      </p>
    </main>
  );
}