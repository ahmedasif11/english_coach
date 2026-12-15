"use client";

import { useEffect, useState } from "react";

import { ApiError, getHealth, getProfile } from "@/api/client";
import type { HealthResponse, ProfileResponse } from "@/api/types";
import { MicTest } from "@/components/MicTest";
import { StateView } from "@/components/StateView";
import { StatusChip } from "@/components/StatusChip";

const ROLE_LABELS: Record<string, string> = {
  conversation_llm: "Conversation model",
  analysis_llm: "Analysis model",
  asr_a: "Speech recognition (live)",
  asr_b: "Speech recognition (review)",
  tts_coach: "Coach voice",
  vad: "Voice activity",
};

type LoadState<T> =
  | { kind: "loading" }
  | { kind: "ok"; data: T }
  | { kind: "error"; code: string; message: string };

function asError(err: unknown): { code: string; message: string } {
  if (err instanceof ApiError) {
    return { code: err.code, message: err.message };
  }
  return { code: "UNKNOWN", message: "Failed" };
}

export function SetupScreen() {
  const [health, setHealth] = useState<LoadState<HealthResponse>>({ kind: "loading" });
  const [profile, setProfile] = useState<LoadState<ProfileResponse>>({ kind: "loading" });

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
          setHealth({ kind: "error", ...asError(err) });
        }
      }
      try {
        const data = await getProfile();
        if (!cancelled) {
          setProfile({ kind: "ok", data });
        }
      } catch (err) {
        if (!cancelled) {
          setProfile({ kind: "error", ...asError(err) });
        }
      }
    }
    void load();
    return () => {
      cancelled = true;
    };
  }, []);

  const profileReady =
    profile.kind === "ok" && Boolean(profile.data.l1) && profile.data.goals.length > 0;

  return (
    <main id="main-content">
      <h1>English Coach</h1>
      <p>Setup check before the first conversation.</p>

      <section className="panel" aria-labelledby="offline-heading">
        <h2 id="offline-heading" className="section-label">
          Offline
        </h2>
        {health.kind === "loading" && <StateView variant="loading" />}
        {health.kind === "error" && (
          <StateView
            variant="error"
            message={`coach unreachable — ${health.code}: ${health.message}`}
          />
        )}
        {health.kind === "ok" && (
          <p>
            <StatusChip
              label={
                health.data.profile === "local-offline" ? "Offline ready" : "Hosted"
              }
              confirmed
            />{" "}
            <span className="status-label">Version</span> {health.data.version}
          </p>
        )}
      </section>

      <section className="panel" aria-labelledby="models-heading">
        <h2 id="models-heading" className="section-label">
          Models
        </h2>
        {health.kind === "loading" && <StateView variant="loading" label="Models" />}
        {health.kind === "error" && (
          <p>Model status unavailable until the coach answers.</p>
        )}
        {health.kind === "ok" && <ModelList health={health.data} />}
      </section>

      <MicTest />

      <p>
        <a href="/today/">Today</a>
        {" · "}
        <a href="/progress/">Progress</a>
        {" · "}
        <a href="/history/">History</a>
        {" · "}
        <a href="/words/">Words</a>
        {" · "}
        <a href="/scenarios/">Scenarios</a>
        {" · "}
        <a href="/week/">Week</a>
        {" · "}
        <a href="/settings/">Settings</a>
      </p>

      <section className="panel" aria-labelledby="next-heading">
        <h2 id="next-heading" className="section-label">
          Profile
        </h2>
        {profile.kind === "loading" && <StateView variant="loading" label="Profile" />}
        {profile.kind === "error" && (
          <StateView variant="error" message={`${profile.code} — ${profile.message}`} />
        )}
        {profile.kind === "ok" && profileReady && (
          <>
            <p>
              <span className="status-label">Saved:</span> {profile.data.l1}; goal{" "}
              {profile.data.goals[0]}
            </p>
            <p>
              <a href="/talk/">Start conversation</a>
            </p>
          </>
        )}
        {profile.kind === "ok" && !profileReady && <p>L1 and goal are still needed.</p>}
        <p>
          <a href="/onboarding/">{profileReady ? "Edit profile" : "Continue to profile"}</a>
        </p>
        <p>The intro conversation is the next screen, after this profile is saved.</p>
      </section>
    </main>
  );
}

function ModelList({ health }: { health: HealthResponse }) {
  const roles = health.models.roles ?? {};
  const names = Object.keys(roles);
  const queued = health.jobs.queued ?? 0;
  const running = health.jobs.running ?? null;
  return (
    <>
      {names.length === 0 && <p>No model roles reported.</p>}
      {names.length > 0 && (
        <ul>
          {names.map((name) => {
            const role = roles[name];
            const label = ROLE_LABELS[name] ?? name;
            const state = role?.loaded ? "loaded" : "registered, not loaded";
            return (
              <li key={name}>
                {label}: {state}
              </li>
            );
          })}
        </ul>
      )}
      <p>
        Jobs queued: {queued}. Running: {running === null ? "none" : String(running)}.
      </p>
    </>
  );
}
