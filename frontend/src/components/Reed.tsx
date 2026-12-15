"use client";

import type { VoiceState } from "@/api/types";

export type ReedDisplayState = "ready" | "listening" | "thinking" | "speaking";

const REED_LABELS: Record<ReedDisplayState, string> = {
  ready: "READY",
  listening: "LISTENING",
  thinking: "THINKING",
  speaking: "SPEAKING",
};

export function voiceStateToReed(voiceState: VoiceState): ReedDisplayState {
  if (voiceState === "listening") {
    return "listening";
  }
  if (voiceState === "speaking") {
    return "speaking";
  }
  if (voiceState === "transcribing" || voiceState === "thinking") {
    return "thinking";
  }
  return "ready";
}

type ReedProps = {
  voiceState: VoiceState;
  /** Mic input level 0–1 for listening visualization */
  level?: number;
  className?: string;
};

const BAR_COUNT = 11;

function ReedShape({ display }: { display: ReedDisplayState }) {
  if (display === "ready") {
    return <span className="reed__shape reed__shape--line" aria-hidden="true" />;
  }
  if (display === "listening") {
    return (
      <span className="reed__shape reed__shape--bars" aria-hidden="true">
        {[0, 1, 2].map((i) => (
          <span
            key={i}
            style={{ width: 3, height: 4 + i * 2, background: "var(--color-muted)", display: "block" }}
          />
        ))}
      </span>
    );
  }
  if (display === "thinking") {
    return <span className="reed__shape reed__shape--sweep" aria-hidden="true" />;
  }
  return (
    <span className="reed__shape reed__shape--segments" aria-hidden="true">
      <span />
      <span />
      <span />
    </span>
  );
}

export function Reed({ voiceState, level = 0, className }: ReedProps) {
  const display = voiceStateToReed(voiceState);
  const label = REED_LABELS[display];
  const clamped = Math.max(0, Math.min(1, level));
  const silent = clamped < 0.04;

  return (
    <div
      className={className ? `reed ${className}` : "reed"}
      role="status"
      aria-live="polite"
      aria-label={`Voice state: ${label}`}
    >
      <div className="reed__header">
        <ReedShape display={display} />
        <span className="reed__label">{label}</span>
      </div>
      <div className="reed__stage">
        <div className="reed__baseline" aria-hidden="true" />
        {display === "listening" && (
          <div className="reed__bars" aria-hidden="true">
            {Array.from({ length: BAR_COUNT }, (_, i) => {
              const dist = Math.abs(i - (BAR_COUNT - 1) / 2) / ((BAR_COUNT - 1) / 2);
              const height =
                silent ? 2 + (1 - dist) * 2 : 4 + clamped * (1 - dist * 0.65) * 20;
              return (
                <span
                  key={i}
                  className={silent ? "reed__bar reed__bar--silent" : "reed__bar"}
                  style={{ height: `${height}px` }}
                />
              );
            })}
          </div>
        )}
        {display === "thinking" && <div className="reed__sweep" aria-hidden="true" />}
        {display === "speaking" && (
          <div className="reed__segments" aria-hidden="true">
            <span />
            <span />
            <span />
            <span />
            <span />
          </div>
        )}
      </div>
    </div>
  );
}