"use client";

import { FormEvent, useCallback, useEffect, useRef, useState } from "react";

import { ApiError, loginWithEmailPassword, loginWithGoogleIdToken } from "@/api/client";

type SignInScreenProps = {
  onSignedIn: () => void;
  onOpenSignUp: () => void;
  /** Override env for tests; production uses NEXT_PUBLIC_GOOGLE_CLIENT_ID. */
  googleClientId?: string;
  /** Test seam: skip GIS and run this when the Google button is pressed. */
  onGoogleSignInTest?: () => Promise<void>;
};

declare global {
  interface Window {
    google?: {
      accounts: {
        id: {
          initialize: (config: {
            client_id: string;
            callback: (response: { credential: string }) => void;
          }) => void;
          renderButton: (
            parent: HTMLElement,
            options: { type?: string; theme?: string; size?: string; text?: string },
          ) => void;
        };
      };
    };
  }
}

function resolvedGoogleClientId(override?: string): string {
  return override ?? process.env.NEXT_PUBLIC_GOOGLE_CLIENT_ID ?? "";
}

export function SignInScreen({
  onSignedIn,
  onOpenSignUp,
  googleClientId: googleClientIdProp,
  onGoogleSignInTest,
}: SignInScreenProps) {
  const googleClientId = resolvedGoogleClientId(googleClientIdProp);
  const googleEnabled = googleClientId.length > 0;
  const googleButtonRef = useRef<HTMLDivElement>(null);
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const [gisReady, setGisReady] = useState(false);

  const handleGoogleCredential = useCallback(
    async (credential: string) => {
      setError(null);
      setBusy(true);
      try {
        await loginWithGoogleIdToken(credential);
        onSignedIn();
      } catch (err) {
        const message = err instanceof ApiError ? err.message : "Sign-in failed.";
        setError(message);
      } finally {
        setBusy(false);
      }
    },
    [onSignedIn],
  );

  useEffect(() => {
    if (!googleEnabled || onGoogleSignInTest) {
      return;
    }
    const existing = document.querySelector('script[data-coach-gis="sign-in"]');
    if (existing) {
      setGisReady(true);
      return;
    }
    const script = document.createElement("script");
    script.src = "https://accounts.google.com/gsi/client";
    script.async = true;
    script.defer = true;
    script.dataset.coachGis = "sign-in";
    script.onload = () => setGisReady(true);
    document.head.appendChild(script);
  }, [googleEnabled, onGoogleSignInTest]);

  useEffect(() => {
    if (!googleEnabled || onGoogleSignInTest || !gisReady || !googleButtonRef.current) {
      return;
    }
    const g = window.google?.accounts?.id;
    if (!g) {
      return;
    }
    g.initialize({
      client_id: googleClientId,
      callback: (response) => {
        void handleGoogleCredential(response.credential);
      },
    });
    googleButtonRef.current.replaceChildren();
    g.renderButton(googleButtonRef.current, {
      type: "standard",
      theme: "outline",
      size: "large",
      text: "continue_with",
    });
  }, [googleEnabled, googleClientId, gisReady, handleGoogleCredential, onGoogleSignInTest]);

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
        {googleEnabled && onGoogleSignInTest ? (
          <button
            type="button"
            disabled={busy}
            onClick={() => void onGoogleSignInTest()}
          >
            Sign up with Google
          </button>
        ) : null}
        {googleEnabled && !onGoogleSignInTest ? <div ref={googleButtonRef} /> : null}
        {!googleEnabled ? (
          <button type="button" disabled aria-disabled="true" title="Not configured">
            Sign up with Google
          </button>
        ) : null}
      </p>
      <p>
        <button type="button" onClick={onOpenSignUp}>
          Create an account
        </button>
      </p>
    </main>
  );
}