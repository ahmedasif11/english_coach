"use client";

import { useEffect, useState, type FormEvent } from "react";

import { ApiError, getProfile, putProfile } from "@/api/client";
import type { ProfileUpdate } from "@/api/types";

const LEVELS = ["A2", "B1", "B2", "C1"] as const;

export function OnboardingForm() {
  const [l1, setL1] = useState("");
  const [goal, setGoal] = useState("");
  const [accent, setAccent] = useState("");
  const [level, setLevel] = useState("");
  const [minutes, setMinutes] = useState("");
  const [interests, setInterests] = useState("");
  const [status, setStatus] = useState("Profile: loading");
  const [saving, setSaving] = useState(false);

  useEffect(() => {
    let cancelled = false;
    async function load() {
      try {
        const profile = await getProfile();
        if (cancelled) {
          return;
        }
        setL1(profile.l1 ?? "");
        setGoal(profile.goals[0] ?? "");
        setAccent(profile.target_accent ?? "");
        setLevel(profile.self_level ?? "");
        setMinutes(
          profile.available_min_per_day === null ? "" : String(profile.available_min_per_day),
        );
        setInterests(profile.interests.join(", "));
        setStatus("Profile: ready to edit");
      } catch (err) {
        if (!cancelled) {
          const apiErr = err instanceof ApiError ? err : null;
          setStatus(
            apiErr ? `Profile: error ${apiErr.code} — ${apiErr.message}` : "Profile: failed to load",
          );
        }
      }
    }
    void load();
    return () => {
      cancelled = true;
    };
  }, []);

  async function onSubmit(event: FormEvent) {
    event.preventDefault();
    const l1Value = l1.trim();
    const goalValue = goal.trim();
    if (!l1Value || !goalValue) {
      setStatus("Profile: L1 and goal are required");
      return;
    }
    const body: ProfileUpdate = {
      l1: l1Value,
      goals: [goalValue],
    };
    if (accent) {
      body.target_accent = accent;
    }
    if (level) {
      body.self_level = level;
    }
    if (minutes.trim() !== "") {
      const parsed = Number(minutes);
      if (!Number.isInteger(parsed) || parsed < 0 || parsed > 1440) {
        setStatus("Profile: minutes per day must be a whole number from 0 to 1440");
        return;
      }
      body.available_min_per_day = parsed;
    }
    const interestList = interests
      .split(",")
      .map((item) => item.trim())
      .filter((item) => item.length > 0);
    if (interestList.length > 0) {
      body.interests = interestList;
    }
    setSaving(true);
    setStatus("Profile: saving");
    try {
      await putProfile(body);
      setStatus("Profile: saved");
    } catch (err) {
      const apiErr = err instanceof ApiError ? err : null;
      setStatus(apiErr ? `Profile: error ${apiErr.code} — ${apiErr.message}` : "Profile: save failed");
    } finally {
      setSaving(false);
    }
  }

  return (
    <main id="main-content" className="panel">
      <h1>Your profile</h1>
      <p>
        <a href="/">Back to setup</a>
      </p>
      <p>
        <span className="status-label">Status:</span> {status}
      </p>
      <form onSubmit={(event) => void onSubmit(event)}>
        <p>
          <label htmlFor="l1">Native language (required)</label>
          <input
            id="l1"
            name="l1"
            value={l1}
            onChange={(event) => setL1(event.target.value)}
            placeholder="Urdu"
            required
            autoComplete="off"
          />
        </p>
        <p>
          <label htmlFor="goal">Main goal (required)</label>
          <textarea
            id="goal"
            name="goal"
            value={goal}
            onChange={(event) => setGoal(event.target.value)}
            placeholder="Speak clearly and confidently"
            required
            rows={3}
          />
        </p>
        <p>
          <label htmlFor="accent">Target accent (optional)</label>
          <select id="accent" name="accent" value={accent} onChange={(event) => setAccent(event.target.value)}>
            <option value="">Skip</option>
            <option value="General American">General American</option>
            <option value="British">British</option>
            <option value="either">Either</option>
          </select>
        </p>
        <p>
          <label htmlFor="level">Self level (optional)</label>
          <select id="level" name="level" value={level} onChange={(event) => setLevel(event.target.value)}>
            <option value="">Skip</option>
            {LEVELS.map((item) => (
              <option key={item} value={item}>
                {item}
              </option>
            ))}
          </select>
        </p>
        <p>
          <label htmlFor="minutes">Minutes per day (optional)</label>
          <input
            id="minutes"
            name="minutes"
            inputMode="numeric"
            value={minutes}
            onChange={(event) => setMinutes(event.target.value)}
          />
        </p>
        <p>
          <label htmlFor="interests">Interests, comma-separated (optional)</label>
          <input
            id="interests"
            name="interests"
            value={interests}
            onChange={(event) => setInterests(event.target.value)}
          />
        </p>
        <p>
          <button type="submit" disabled={saving}>
            {saving ? "Saving…" : "Save profile"}
          </button>
        </p>
      </form>
    </main>
  );
}
