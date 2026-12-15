"use client";

import { FormEvent, useState } from "react";

import { ApiError, registerWithEmailPassword } from "@/api/client";

type SignUpScreenProps = {
  onSignedIn: () => void;
  onBackToLogin: () => void;
};

export function SignUpScreen({ onSignedIn, onBackToLogin }: SignUpScreenProps) {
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
      await registerWithEmailPassword(trimmedEmail, password);
      onSignedIn();
    } catch (err) {
      const message = err instanceof ApiError ? err.message : "Sign-up failed.";
      setError(message);
    } finally {
      setBusy(false);
    }
  }

  return (
    <main id="main-content" className="sign-in-screen panel">
      <h1>Sign up</h1>
      <form onSubmit={(e) => void handleSubmit(e)}>
        <label htmlFor="signup-email">Email</label>
        <input
          id="signup-email"
          type="email"
          autoComplete="username"
          value={email}
          onChange={(e) => setEmail(e.target.value)}
        />
        <label htmlFor="signup-password">Password</label>
        <input
          id="signup-password"
          type="password"
          autoComplete="new-password"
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
            Sign up
          </button>
        </p>
      </form>
      <p>
        <button type="button" onClick={onBackToLogin}>
          Back to log in
        </button>
      </p>
    </main>
  );
}