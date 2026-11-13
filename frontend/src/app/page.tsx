"use client";

import { useEffect, useState } from "react";

import { ApiError, getHealth, getProfile } from "@/api/client";
import type { HealthResponse, ProfileResponse } from "@/api/types";

type LoadState<T> =
  | { kind: "loading" }
  | { kind: "ok"; data: T }
  | { kind: "error"; code: string; message: string };

export default function HomePage() {
  const [health, setHealth] = useState<LoadState<HealthResponse>>({ kind: "loading" });
  const [profile, setProfile] = useState<LoadState<ProfileResponse>>({ kind: "loading" });

  useEffect(() => {
    let cancelled = false;

    async function load() {
      try {
        const healthData = await getHealth();
        if (!cancelled) {
          setHealth({ kind: "ok", data: healthData });
        }
      } catch (err) {
        if (!cancelled) {
          const apiErr = err instanceof ApiError ? err : new ApiError(0, "UNKNOWN", "Failed", false);
          setHealth({
            kind: "error",
            code: apiErr.code,
            message: apiErr.message,
          });
        }
      }

      try {
        const profileData = await getProfile();
        if (!cancelled) {
          setProfile({ kind: "ok", data: profileData });
        }
      } catch (err) {
        if (!cancelled) {
          const apiErr = err instanceof ApiError ? err : new ApiError(0, "UNKNOWN", "Failed", false);
          setProfile({
            kind: "error",
            code: apiErr.code,
            message: apiErr.message,
          });
        }
      }
    }

    void load();
    return () => {
      cancelled = true;
    };
  }, []);

  return (
    <main>
      <h1>English Coach</h1>
      <p>API connectivity check (T-026 scaffold).</p>

      <section aria-labelledby="health-heading">
        <h2 id="health-heading">Health</h2>
        {health.kind === "loading" && (
          <p>
            <span className="status-label">Status:</span> loading…
          </p>
        )}
        {health.kind === "ok" && (
          <p>
            <span className="status-label">Status:</span> ok — offline{" "}
            {String(health.data.offline)}; version {health.data.version}
          </p>
        )}
        {health.kind === "error" && (
          <p className="status-error">
            <span className="status-label">Error:</span> {health.code} — {health.message}
          </p>
        )}
      </section>

      <section aria-labelledby="profile-heading">
        <h2 id="profile-heading">Profile</h2>
        {profile.kind === "loading" && (
          <p>
            <span className="status-label">Status:</span> loading…
          </p>
        )}
        {profile.kind === "ok" && (
          <p>
            <span className="status-label">Status:</span> ok — display name{" "}
            {profile.data.display_name ?? "(none)"}; goals {profile.data.goals.length}
          </p>
        )}
        {profile.kind === "error" && (
          <p className="status-error">
            <span className="status-label">Error:</span> {profile.code} — {profile.message}
          </p>
        )}
      </section>
    </main>
  );
}
