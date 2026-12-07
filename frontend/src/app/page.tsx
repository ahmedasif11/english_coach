"use client";

import { useEffect, useState } from "react";

import { tryRestoreSessionFromRefresh } from "@/api/client";
import { isHostedBuild, onAuthRequired } from "@/api/token";
import { SetupScreen } from "@/components/SetupScreen";
import { SignInScreen } from "@/components/SignInScreen";

export default function HomePage() {
  const hosted = isHostedBuild();
  const [authed, setAuthed] = useState(!hosted);
  const [checking, setChecking] = useState(hosted);

  useEffect(() => {
    if (!hosted) {
      return;
    }
    let cancelled = false;
    const unsub = onAuthRequired(() => {
      if (!cancelled) {
        setAuthed(false);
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
  }, [hosted]);

  if (checking) {
    return (
      <main>
        <p>Loading…</p>
      </main>
    );
  }

  if (!authed) {
    return <SignInScreen onSignedIn={() => setAuthed(true)} />;
  }

  return <SetupScreen />;
}