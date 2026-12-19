"use client";

import {
  continueHrefForActive,
  parseSessionActiveExtras,
  type SessionActiveExtras,
} from "@/lib/sessionActive";

type Props = {
  extras: Record<string, unknown>;
  busy?: boolean;
  onStartInstead: () => void;
};

function describePaused(extras: SessionActiveExtras): string {
  if (extras.mode === "practice") {
    return "You have practice in progress.";
  }
  if (extras.mode === "timed_talk") {
    return "You have a timed talk in progress.";
  }
  if (extras.mode === "guided_talk") {
    return "You have a Coach me (guided talk) session in progress.";
  }
  if (extras.scenarioId) {
    return "You have a scenario in progress.";
  }
  return "You have a conversation in progress.";
}

export function SessionActivePrompt({ extras: raw, busy = false, onStartInstead }: Props) {
  const extras = parseSessionActiveExtras(raw);
  if (!extras) {
    return null;
  }
  return (
    <section className="panel session-active-prompt" aria-labelledby="session-active-heading">
      <h2 id="session-active-heading">Session in progress</h2>
      <p>{describePaused(extras)}</p>
      <p>
        <a className="btn-primary" href={continueHrefForActive(extras)}>
          Continue previous
        </a>{" "}
        <button type="button" disabled={busy} onClick={onStartInstead}>
          Start this instead
        </button>
      </p>
    </section>
  );
}