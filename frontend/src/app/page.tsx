"use client";

import { useEffect, useState } from "react";

import { tryRestoreSessionFromRefresh } from "@/api/client";
import { onAuthRequired } from "@/api/token";
import { SetupScreen } from "@/components/SetupScreen";
import { SignInScreen } from "@/components/SignInScreen";
import { SignUpScreen } from "@/components/SignUpScreen";
import { StateView } from "@/components/StateView";

type AuthView = "login" | "signup";

export default function HomePage() {
  const [authed, setAuthed] = useState(false);
  const [checking, setChecking] = useState(true);
  const [authView, setAuthView] = useState<AuthView>("login");

  useEffect(() => {
    let cancelled = false;
    const unsub = onAuthRequired(() => {
      if (!cancelled) {
        setAuthed(false);
        setAuthView("login");
      }
    });
    void (async () => {
      const ok = await tryRestoreSessionFromRefresh();
      if (!cancelled) {
        setAuthed(ok);
        setChecking(false);
      }
    })();
    return () => {
      cancelled = true;
      unsub();
    };
  }, []);

  if (checking) {
    return (
      <main id="main-content">
        <StateView variant="loading" />
      </main>
    );
  }

  if (!authed) {
    if (authView === "signup") {
      return (
        <SignUpScreen
          onSignedIn={() => setAuthed(true)}
          onBackToLogin={() => setAuthView("login")}
        />
      );
    }
    return (
      <SignInScreen
        onSignedIn={() => setAuthed(true)}
        onOpenSignUp={() => setAuthView("signup")}
      />
    );
  }

  return <SetupScreen />;
}