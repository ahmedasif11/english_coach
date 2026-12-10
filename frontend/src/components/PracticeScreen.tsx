"use client";

import { useCallback, useEffect, useMemo, useState } from "react";

import {
  advancePracticeRun,
  ApiError,
  createPracticeRun,
  endPracticeRun,
  getPracticeNext,
  getPracticeRun,
  submitPracticeAttempt,
  submitPracticeAttemptAudio,
} from "@/api/client";
import type {
  PracticeAttemptResponse,
  PracticeItemStep,
  PracticeRunStatus,
  PracticeStep,
} from "@/api/types";

type ScreenPhase =
  | { kind: "need_concept" }
  | { kind: "starting" }
  | { kind: "error"; message: string }
  | { kind: "ready"; runId: number; step: PracticeStep; status: PracticeRunStatus | null };

function parseQuery(): {
  conceptId: string | null;
  observationId: number | null;
  recommendationId: number | null;
  runId: number | null;
} {
  if (typeof window === "undefined") {
    return { conceptId: null, observationId: null, recommendationId: null, runId: null };
  }
  const params = new URLSearchParams(window.location.search);
  const conceptId = params.get("concept");
  const obsRaw = params.get("observation");
  const recRaw = params.get("recommendation");
  const runRaw = params.get("run");
  const observationId = obsRaw && /^\d+$/.test(obsRaw) ? Number(obsRaw) : null;
  const recommendationId = recRaw && /^\d+$/.test(recRaw) ? Number(recRaw) : null;
  const runId = runRaw && /^\d+$/.test(runRaw) ? Number(runRaw) : null;
  return { conceptId, observationId, recommendationId, runId };
}

function renderTeachSections(sections: Record<string, unknown>) {
  const explain = sections.explain;
  if (explain && typeof explain === "object") {
    const e = explain as Record<string, unknown>;
    return (
      <>
        {typeof e.what === "string" && <p>{e.what}</p>}
        {Array.isArray(e.when) && (
          <ul>
            {(e.when as unknown[]).map((line, i) => (
              <li key={i}>{String(line)}</li>
            ))}
          </ul>
        )}
      </>
    );
  }
  return null;
}

function teachSafeStrings(value: unknown, limit = 4): string[] {
  if (!Array.isArray(value)) {
    return [];
  }
  return value.filter((entry): entry is string => typeof entry === "string").slice(0, limit);
}

function teachCorrectExamples(examples: unknown): string[] {
  if (examples === null || typeof examples !== "object" || Array.isArray(examples)) {
    return [];
  }
  const correct = (examples as { correct?: unknown }).correct;
  return teachSafeStrings(correct, 4);
}

function TeachBlock({ sections, cardReviewed }: { sections: Record<string, unknown>; cardReviewed: boolean }) {
  const correctExamples = teachCorrectExamples(sections.examples);
  const commonMistakes = teachSafeStrings(sections.common_mistakes, 4);

  return (
    <>
      {!cardReviewed && (
        <p>
          <span className="status-label">Draft card</span> (owner has not reviewed this card yet.)
        </p>
      )}
      {renderTeachSections(sections)}
      {correctExamples.length > 0 && (
        <div>
          <p className="status-label">Examples</p>
          <ul>
            {correctExamples.map((sentence, i) => (
              <li key={i}>{sentence}</li>
            ))}
          </ul>
        </div>
      )}
      {commonMistakes.length > 0 && (
        <div>
          <p className="status-label">Common mistakes</p>
          <ul>
            {commonMistakes.map((line, i) => (
              <li key={i}>{line}</li>
            ))}
          </ul>
        </div>
      )}
    </>
  );
}

export function PracticeScreen() {
  const [query] = useState(() => parseQuery());
  const [phase, setPhase] = useState<ScreenPhase>(() =>
    query.conceptId === null && query.runId === null
      ? { kind: "need_concept" }
      : { kind: "starting" },
  );
  const [answer, setAnswer] = useState("");
  const [lastFeedback, setLastFeedback] = useState<PracticeAttemptResponse | null>(null);
  const [busy, setBusy] = useState(false);

  const loadRun = useCallback(async (runId: number) => {
    const [step, status] = await Promise.all([getPracticeNext(runId), getPracticeRun(runId)]);
    setPhase({ kind: "ready", runId, step, status });
    setLastFeedback(null);
    setAnswer("");
  }, []);

  useEffect(() => {
    if (phase.kind !== "starting") {
      return;
    }
    let cancelled = false;
    async function boot() {
      try {
        if (query.runId !== null) {
          await loadRun(query.runId);
          return;
        }
        if (!query.conceptId) {
          setPhase({ kind: "need_concept" });
          return;
        }
        const created = await createPracticeRun({
          concept_id: query.conceptId,
          source_observation_id: query.observationId,
          recommendation_id: query.recommendationId,
        });
        if (cancelled) {
          return;
        }
        if (typeof window !== "undefined") {
          const params = new URLSearchParams(window.location.search);
          params.set("run", String(created.run_id));
          params.delete("concept");
          params.delete("observation");
          params.delete("recommendation");
          const nextUrl = `${window.location.pathname}?${params.toString()}`;
          window.history.replaceState(null, "", nextUrl);
        }
        await loadRun(created.run_id);
      } catch (err) {
        if (!cancelled) {
          const message = err instanceof ApiError ? err.message : "Could not start practice.";
          setPhase({ kind: "error", message });
        }
      }
    }
    void boot();
    return () => {
      cancelled = true;
    };
  }, [loadRun, phase.kind, query]);

  const progressLabel = useMemo(() => {
    if (phase.kind !== "ready" || !phase.status) {
      return null;
    }
    const { done, total } = phase.status.progress;
    return `${done} / ${total}`;
  }, [phase]);

  async function handleAdvance(action: "start" | "continue") {
    if (phase.kind !== "ready") {
      return;
    }
    setBusy(true);
    try {
      const step = await advancePracticeRun(phase.runId, action);
      const status = await getPracticeRun(phase.runId);
      setPhase({ kind: "ready", runId: phase.runId, step, status });
      setLastFeedback(null);
    } catch (err) {
      const message = err instanceof ApiError ? err.message : "Could not continue.";
      setPhase({ kind: "error", message });
    } finally {
      setBusy(false);
    }
  }

  async function handleSubmitItem(item: PracticeItemStep, spokenFile?: File | null) {
    if (phase.kind !== "ready") {
      return;
    }
    setBusy(true);
    setLastFeedback(null);
    try {
      let result: PracticeAttemptResponse;
      if (item.spoken && spokenFile) {
        result = await submitPracticeAttemptAudio(phase.runId, item.item_id, spokenFile, spokenFile.name);
      } else if (item.spoken && !spokenFile && answer.trim()) {
        result = await submitPracticeAttempt(phase.runId, item.item_id, answer.trim());
      } else if (!item.spoken) {
        result = await submitPracticeAttempt(phase.runId, item.item_id, answer.trim());
      } else {
        setPhase({ kind: "error", message: "Add a short recording or type your answer." });
        setBusy(false);
        return;
      }
      setLastFeedback(result);
      if (result.next === "advance") {
        await loadRun(phase.runId);
      }
    } catch (err) {
      const message = err instanceof ApiError ? err.message : "Could not submit answer.";
      setPhase({ kind: "error", message });
    } finally {
      setBusy(false);
    }
  }

  async function handleLeave() {
    if (phase.kind !== "ready") {
      return;
    }
    setBusy(true);
    try {
      await endPracticeRun(phase.runId);
    } catch {
      // Best-effort end.
    } finally {
      setBusy(false);
    }
  }

  return (
    <main className="practice-screen">
      <h1>Practice</h1>
      <p>
        <a href="/today/">Today</a>
        {" · "}
        <a href="/progress/">Progress</a>
        {" · "}
        <a href="/">Setup</a>
      </p>

      {phase.kind === "need_concept" && (
        <p className="status-error">
          Open practice from Review or Today, or add <code>?concept=</code> with a concept id.
        </p>
      )}

      {phase.kind === "starting" && (
        <p>
          <span className="status-label">Status:</span> starting…
        </p>
      )}

      {phase.kind === "error" && (
        <p className="status-error">
          <span className="status-label">Error:</span> {phase.message}
        </p>
      )}

      {phase.kind === "ready" && (
        <>
          {phase.status && (
            <p>
              <span className="status-label">Stage:</span> {phase.status.stage}
              {progressLabel ? (
                <>
                  {" "}
                  · <span className="status-label">Progress:</span> {progressLabel}
                </>
              ) : null}
              {!phase.status.card_reviewed ? (
                <>
                  {" "}
                  · <span className="status-label">Draft card</span>
                </>
              ) : null}
            </p>
          )}

          {phase.step.kind === "diagnose" && (
            <section aria-labelledby="diagnose-heading">
              <h2 id="diagnose-heading">Your recent examples</h2>
              {phase.step.evidence.length === 0 ? (
                <p>No confirmed examples yet — we will still teach the pattern.</p>
              ) : (
                <ul>
                  {phase.step.evidence.map((row, i) => (
                    <li key={i}>{String(row.quote ?? row.text ?? "")}</li>
                  ))}
                </ul>
              )}
              <p>
                <button type="button" disabled={busy} onClick={() => void handleAdvance("start")}>
                  Start
                </button>
              </p>
            </section>
          )}

          {phase.step.kind === "teach" && (
            <section aria-labelledby="teach-heading">
              <h2 id="teach-heading">Teach</h2>
              <TeachBlock
                sections={phase.step.sections}
                cardReviewed={phase.status?.card_reviewed ?? true}
              />
              <p>
                <button type="button" disabled={busy} onClick={() => void handleAdvance("continue")}>
                  Continue
                </button>
              </p>
            </section>
          )}

          {phase.step.kind === "noticing" && (
            <section aria-labelledby="noticing-heading">
              <h2 id="noticing-heading">Noticing</h2>
              <ul>
                {phase.step.pairs.map((pair, i) => (
                  <li key={i}>
                    <p>
                      <span className="status-label">You said:</span> {pair.original_text}
                    </p>
                    <p>
                      <span className="status-label">Stronger:</span> {pair.corrected_text}
                    </p>
                  </li>
                ))}
              </ul>
              <p>
                <button type="button" disabled={busy} onClick={() => void handleAdvance("continue")}>
                  Continue
                </button>
              </p>
            </section>
          )}

          {phase.step.kind === "item" && (
            <section aria-labelledby="item-heading">
              <h2 id="item-heading">Exercise</h2>
              <p>{phase.step.prompt}</p>
              {phase.step.choices && phase.step.choices.length > 0 ? (
                <fieldset>
                  <legend className="status-label">Choose one</legend>
                  {phase.step.choices.map((choice, i) => (
                    <p key={i}>
                      <label>
                        <input
                          type="radio"
                          name="practice-choice"
                          checked={answer === choice.text}
                          onChange={() => setAnswer(choice.text)}
                        />{" "}
                        {choice.text}
                      </label>
                    </p>
                  ))}
                </fieldset>
              ) : (
                <p>
                  <label htmlFor="practice-answer">Your answer</label>
                  <textarea
                    id="practice-answer"
                    value={answer}
                    onChange={(e) => setAnswer(e.target.value)}
                    rows={3}
                  />
                </p>
              )}
              {phase.step.spoken && (
                <p>
                  <label htmlFor="practice-audio">Or upload a short recording (wav)</label>
                  <input id="practice-audio" type="file" accept="audio/wav,audio/*" />
                </p>
              )}
              {lastFeedback?.feedback?.text && (
                <p aria-live="polite">
                  <span className="status-label">Feedback:</span> {lastFeedback.feedback.text}
                </p>
              )}
              <p>
                <button
                  type="button"
                  disabled={busy || (!phase.step.spoken && !answer.trim() && !phase.step.choices)}
                  onClick={() => {
                    const fileInput = document.getElementById("practice-audio") as HTMLInputElement | null;
                    const file = fileInput?.files?.[0] ?? null;
                    void handleSubmitItem(phase.step as PracticeItemStep, file);
                  }}
                >
                  Submit
                </button>
              </p>
            </section>
          )}

          {phase.step.kind === "verdict" && (
            <section aria-labelledby="verdict-heading">
              <h2 id="verdict-heading">Run complete</h2>
              <p>
                <span className="status-label">Verdict:</span>{" "}
                {phase.step.verdict === "improving" ? "Improving" : "Needs more practice"}
              </p>
              <p>
                <a href="/progress/">View progress</a>
                {" · "}
                <a href="/today/">Back to Today</a>
              </p>
            </section>
          )}

          {phase.step.kind !== "verdict" && phase.step.kind !== "abandoned" && (
            <p>
              <button type="button" disabled={busy} onClick={() => void handleLeave()}>
                Leave practice
              </button>
            </p>
          )}
        </>
      )}
    </main>
  );
}