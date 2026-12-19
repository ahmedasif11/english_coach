"use client";

import { useCallback, useEffect, useRef, useState } from "react";

import {
  ApiError,
  disputeObservation,
  endSession,
  fetchReview,
  getJob,
  keepLexiconItem,
  skipLexiconItem,
} from "@/api/client";
import type {
  ObservationDisputeReason,
  ReviewV1Content,
  ReviewV1FocusExample,
  ReviewV1PractiseLink,
  ReviewResponse,
} from "@/api/types";
import { StateView } from "@/components/StateView";
import { StatusChip } from "@/components/StatusChip";

function practiseHref(link: ReviewV1PractiseLink): string {
  const q = new URLSearchParams({ concept: link.concept_id, observation: String(link.observation_id) });
  return `/practice/?${q.toString()}`;
}

const POLL_MS = 2000;
const NOTE_MAX = 500;

const NOTICE_TEXT: Record<string, string> = {
  grammar_skipped: "Grammar checking was skipped for this session.",
  grammar_partial: "Grammar checking was only partially completed.",
  reduced_precision: "Some turns were analysed with reduced precision.",
  no_learner_speech: "No learner speech was detected in this session.",
};

const DISPUTE_LABELS: Record<ObservationDisputeReason, string> = {
  not_an_error: "Not an error",
  did_not_say: "I didn't say that",
  asr_wrong: "Speech recognition was wrong",
  other: "Other",
};

const FLUENCY_ROWS: Array<{ key: string; label: string }> = [
  { key: "speech_rate_wpm", label: "Speech rate (wpm)" },
  { key: "pauses_per_min", label: "Pauses per minute" },
  { key: "fillers_per_100w", label: "Fillers per 100 words" },
  { key: "mean_length_of_run", label: "Mean length of run" },
];

type ScreenPhase =
  | { kind: "need_session" }
  | { kind: "loading" }
  | { kind: "analyzing"; status: string | null; percent?: number | null }
  | { kind: "job_failed"; message: string }
  | { kind: "error"; message: string; retryable?: boolean }
  | { kind: "ready"; review: ReviewResponse };

type DisputeUiState = {
  open: boolean;
  reason: ObservationDisputeReason | null;
  note: string;
  recorded: boolean;
  error: string | null;
  busy: boolean;
};

function parseQuery(): { sessionId: number | null; jobId: number | null } {
  if (typeof window === "undefined") {
    return { sessionId: null, jobId: null };
  }
  const params = new URLSearchParams(window.location.search);
  const sessionRaw = params.get("session");
  const jobRaw = params.get("job");
  const sessionId = sessionRaw && /^\d+$/.test(sessionRaw) ? Number(sessionRaw) : null;
  const jobId = jobRaw && /^\d+$/.test(jobRaw) ? Number(jobRaw) : null;
  return { sessionId, jobId };
}

function formatDurationMinutes(durationMs: number | undefined): string {
  if (!durationMs || durationMs <= 0) {
    return "0.0";
  }
  return (durationMs / 60_000).toFixed(1);
}

function formatMetric(value: unknown): string {
  return typeof value === "number" && Number.isFinite(value) ? String(Math.round(value * 10) / 10) : "—";
}

function noticeSentence(code: string): string {
  return NOTICE_TEXT[code] ?? code;
}

function wpmHeader(content: ReviewV1Content): string {
  const wpm = content.fluency?.this?.speech_rate_wpm;
  return typeof wpm === "number" && Number.isFinite(wpm) ? String(Math.round(wpm * 10) / 10) : "—";
}

function FocusExampleBlock({
  example,
  dispute,
  onOpenDispute,
  onReason,
  onNote,
  onSubmit,
  onCancel,
}: {
  example: ReviewV1FocusExample;
  dispute: DisputeUiState | undefined;
  onOpenDispute: () => void;
  onReason: (r: ObservationDisputeReason) => void;
  onNote: (n: string) => void;
  onSubmit: () => void;
  onCancel: () => void;
}) {
  const obsId = example.observation_id;
  return (
    <div className="focus-example">
      {example.sentence && (
        <p>
          <span className="status-label">Sentence:</span> {example.sentence}
        </p>
      )}
      {example.corrected && (
        <p>
          <span className="status-label">What&apos;s different:</span> {example.corrected}
        </p>
      )}
      {obsId != null && (
        <DisputeControls
          dispute={dispute}
          obsId={obsId}
          onOpenDispute={onOpenDispute}
          onReason={onReason}
          onNote={onNote}
          onSubmit={onSubmit}
          onCancel={onCancel}
        />
      )}
    </div>
  );
}

function DisputeControls({
  dispute,
  obsId: _obsId,
  onOpenDispute,
  onReason,
  onNote,
  onSubmit,
  onCancel,
}: {
  dispute: DisputeUiState | undefined;
  obsId: number;
  onOpenDispute: () => void;
  onReason: (r: ObservationDisputeReason) => void;
  onNote: (n: string) => void;
  onSubmit: () => void;
  onCancel: () => void;
}) {
  if (dispute?.recorded) {
    return <p className="dispute-recorded">Recorded</p>;
  }
  if (!dispute?.open) {
    return (
      <p>
        <button type="button" onClick={onOpenDispute} disabled={dispute?.busy}>
          Not an error?
        </button>
      </p>
    );
  }
  return (
    <div className="dispute-panel" role="group" aria-labelledby="dispute-heading">
      <p id="dispute-heading" className="status-label">
        Why?
      </p>
      {(Object.keys(DISPUTE_LABELS) as ObservationDisputeReason[]).map((reason) => (
        <p key={reason}>
          <button
            type="button"
            aria-pressed={dispute.reason === reason}
            onClick={() => onReason(reason)}
          >
            {DISPUTE_LABELS[reason]}
          </button>
        </p>
      ))}
      <p>
        <label htmlFor={`dispute-note-${_obsId}`}>Note (optional)</label>
        <textarea
          id={`dispute-note-${_obsId}`}
          maxLength={NOTE_MAX}
          value={dispute.note}
          onChange={(e) => onNote(e.target.value)}
        />
      </p>
      {dispute.error && (
        <p className="status-error">
          <span className="status-label">Error:</span> {dispute.error}
        </p>
      )}
      <p>
        <button type="button" disabled={!dispute.reason || dispute.busy} onClick={onSubmit}>
          Submit dispute
        </button>{" "}
        <button type="button" onClick={onCancel} disabled={dispute.busy}>
          Cancel
        </button>
      </p>
    </div>
  );
}

function ReviewBody({ review }: { review: ReviewResponse }) {
  const content = review.content;

  const [disputes, setDisputes] = useState<Record<number, DisputeUiState>>({});
  const [dismissedLexiconIds, setDismissedLexiconIds] = useState<Set<number>>(() => new Set());
  const [lexiconBusyId, setLexiconBusyId] = useState<number | null>(null);
  const [lexiconActionError, setLexiconActionError] = useState<string | null>(null);

  if (content.version !== "review.v1") {
    return (
      <p className="status-error">
        Unknown review version: {content.version}
      </p>
    );
  }

  const emptyDispute = useCallback(
    (): DisputeUiState => ({
      open: false,
      reason: null,
      note: "",
      recorded: false,
      error: null,
      busy: false,
    }),
    [],
  );

  const updateDispute = useCallback(
    (obsId: number, patch: Partial<DisputeUiState>) => {
      setDisputes((prev) => ({
        ...prev,
        [obsId]: { ...emptyDispute(), ...prev[obsId], ...patch },
      }));
    },
    [emptyDispute],
  );

  const submitDispute = useCallback(
    async (obsId: number) => {
      const d = disputes[obsId];
      if (!d?.reason) {
        return;
      }
      updateDispute(obsId, { busy: true, error: null });
      try {
        await disputeObservation(obsId, {
          reason: d.reason,
          note: d.note.trim() ? d.note.trim() : null,
        });
        updateDispute(obsId, { recorded: true, open: false, busy: false });
      } catch (err) {
        const message = err instanceof ApiError ? err.message : "Dispute failed.";
        updateDispute(obsId, { busy: false, error: message });
      }
    },
    [disputes, updateDispute],
  );

  const summary = content.summary;
  const focus = (content.focus ?? []).slice(0, 3);
  const positives = content.positives ?? [];
  const newWords = content.vocab?.new_words ?? [];
  const also = content.also_noticed ?? [];
  const notices = content.notices ?? [];
  const lexiconCandidates = (content.lexicon_candidates ?? []).filter(
    (c) => !dismissedLexiconIds.has(c.id),
  );
  const lexiconNudges = content.lexicon_nudges ?? [];
  const scenarioGoals = content.scenario_goals ?? [];
  const markers = content.markers ?? [];
  const retellDelta = content.retell_delta;
  const baselineSessions = content.fluency?.baseline_sessions ?? 0;

  return (
    <>
      <section aria-labelledby="review-stats-heading">
        <h2 id="review-stats-heading">Session</h2>
        <p>
          <span className="status-label">Duration:</span> {formatDurationMinutes(content.session?.duration_ms)} min
          {" · "}
          <span className="status-label">Words:</span> {content.session?.words ?? "—"}
          {" · "}
          <span className="status-label">Words per minute:</span> {wpmHeader(content)}
        </p>
      </section>

      {summary?.text && (
        <section aria-labelledby="summary-heading">
          <h2 id="summary-heading">Summary</h2>
          <p>
            {summary.text}
            {summary.source === "template" && (
              <>
                {" "}
                <span className="status-label">(template)</span>
              </>
            )}
          </p>
        </section>
      )}

      {lexiconActionError && (
        <p className="status-error">
          <span className="status-label">Error:</span> {lexiconActionError}
        </p>
      )}

      {lexiconCandidates.length > 0 && (
        <section aria-labelledby="lexicon-candidates-heading">
          <h2 id="lexicon-candidates-heading">Word candidates</h2>
          <ul>
            {lexiconCandidates.map((c) => (
              <li key={c.id}>
                {c.lemma}
                {c.source ? ` (${c.source})` : ""}
                {" · "}
                <button
                  type="button"
                  disabled={lexiconBusyId === c.id}
                  onClick={() => {
                    void (async () => {
                      setLexiconBusyId(c.id);
                      setLexiconActionError(null);
                      try {
                        await keepLexiconItem(c.id);
                        setDismissedLexiconIds((prev) => new Set(prev).add(c.id));
                      } catch (err) {
                        const message =
                          err instanceof ApiError ? err.message : "Could not keep word.";
                        setLexiconActionError(message);
                      } finally {
                        setLexiconBusyId(null);
                      }
                    })();
                  }}
                >
                  Keep
                </button>
                <button
                  type="button"
                  disabled={lexiconBusyId === c.id}
                  onClick={() => {
                    void (async () => {
                      setLexiconBusyId(c.id);
                      setLexiconActionError(null);
                      try {
                        await skipLexiconItem(c.id);
                        setDismissedLexiconIds((prev) => new Set(prev).add(c.id));
                      } catch (err) {
                        const message =
                          err instanceof ApiError ? err.message : "Could not skip word.";
                        setLexiconActionError(message);
                      } finally {
                        setLexiconBusyId(null);
                      }
                    })();
                  }}
                >
                  Skip
                </button>
              </li>
            ))}
          </ul>
          <p>
            <a href="/words/">Review on Words</a>
          </p>
        </section>
      )}

      {lexiconNudges.length > 0 && (
        <section aria-labelledby="lexicon-nudges-heading">
          <h2 id="lexicon-nudges-heading">Stretch words</h2>
          <ul>
            {lexiconNudges.map((n) => (
              <li key={n.lemma}>{n.lemma}</li>
            ))}
          </ul>
        </section>
      )}

      {scenarioGoals.length > 0 && (
        <section aria-labelledby="scenario-goals-heading">
          <h2 id="scenario-goals-heading">Scenario goals</h2>
          <ul>
            {scenarioGoals.map((g) => (
              <li key={g.id}>
                {g.met ? "Met" : "Not met"}: {g.id}
                {g.quote ? ` — “${g.quote}”` : ""}
              </li>
            ))}
          </ul>
        </section>
      )}

      {markers.length > 0 && (
        <section aria-labelledby="markers-heading">
          <h2 id="markers-heading">Talk markers</h2>
          <ul>
            {markers.map((m) => (
              <li key={m.id}>
                {m.id}: {m.present ? "present" : "absent"}
                {m.quote ? ` — “${m.quote}”` : ""}
              </li>
            ))}
          </ul>
        </section>
      )}

      {retellDelta && (
        <section aria-labelledby="retell-delta-heading">
          <h2 id="retell-delta-heading">Retell change</h2>
          <ul>
            <li>Word count change: {retellDelta.word_count}</li>
            <li>Fillers per 100 change: {retellDelta.fillers_per_100}</li>
            <li>Markers gained: {retellDelta.markers_gained.join(", ") || "none"}</li>
          </ul>
        </section>
      )}

      {focus.length > 0 && (
        <section aria-labelledby="focus-heading">
          <h2 id="focus-heading">Focus</h2>
          {focus.slice(0, 3).map((item, idx) => (
            <article key={idx} className="focus-card panel">
              <h3>{item.label ?? "Pattern"}</h3>
              {item.count != null && (
                <p>
                  <StatusChip label={`Count ${item.count}`} mark="ring" />
                </p>
              )}
              {item.why && (
                <p>
                  <span className="status-label">Why:</span> {item.why}
                </p>
              )}
              {(item.examples ?? []).map((ex, exIdx) => {
                const obsId = ex.observation_id;
                return (
                  <FocusExampleBlock
                    key={exIdx}
                    example={ex}
                    dispute={obsId != null ? disputes[obsId] : undefined}
                    onOpenDispute={() => obsId != null && updateDispute(obsId, { open: true })}
                    onReason={(r) => obsId != null && updateDispute(obsId, { reason: r })}
                    onNote={(n) => obsId != null && updateDispute(obsId, { note: n })}
                    onSubmit={() => obsId != null && void submitDispute(obsId)}
                    onCancel={() =>
                      obsId != null && updateDispute(obsId, { open: false, reason: null, note: "", error: null })
                    }
                  />
                );
              })}
              {item.practise && (
                <p>
                  <a href={practiseHref(item.practise)}>Practise this</a>
                </p>
              )}
            </article>
          ))}
        </section>
      )}

      {positives.length > 0 && (
        <section aria-labelledby="positives-heading">
          <h2 id="positives-heading">Did well</h2>
          <ul>
            {positives.map((p, i) => (
              <li key={i}>{p.text}</li>
            ))}
          </ul>
        </section>
      )}

      <section aria-labelledby="fluency-heading">
        <h2 id="fluency-heading">Fluency</h2>
        <p>
          Compared using {baselineSessions} baseline session{baselineSessions === 1 ? "" : "s"}.
        </p>
        <table className="fluency-table">
          <thead>
            <tr>
              <th scope="col">Metric</th>
              <th scope="col">This session</th>
              <th scope="col">Baseline</th>
            </tr>
          </thead>
          <tbody>
            {FLUENCY_ROWS.map((row) => (
              <tr key={row.key}>
                <th scope="row">{row.label}</th>
                <td>{formatMetric(content.fluency?.this?.[row.key])}</td>
                <td>{formatMetric(content.fluency?.baseline?.[row.key])}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </section>

      <section aria-labelledby="vocab-heading">
        <h2 id="vocab-heading">New words</h2>
        {newWords.length === 0 ? (
          <p>None</p>
        ) : (
          <ul>
            {newWords.map((w, i) => (
              <li key={i}>{w.word}</li>
            ))}
          </ul>
        )}
      </section>

      {also.length > 0 && (
        <details className="also-noticed">
          <summary>Also noticed</summary>
          <ul>
            {also.map((a, i) => (
              <li key={i}>
                {a.label}: {a.count}
              </li>
            ))}
          </ul>
        </details>
      )}

      {notices.length > 0 && (
        <section aria-labelledby="notices-heading">
          <h2 id="notices-heading">Notices</h2>
          <ul>
            {notices.map((n) => (
              <li key={n}>{noticeSentence(n)}</li>
            ))}
          </ul>
        </section>
      )}
    </>
  );
}

export function ReviewScreen() {
  const [{ sessionId, jobId: queryJobId }] = useState(() => parseQuery());
  const [pollJobId, setPollJobId] = useState<number | null>(null);
  const effectiveJobId = queryJobId ?? pollJobId;
  const [phase, setPhase] = useState<ScreenPhase>(() =>
    sessionId === null ? { kind: "need_session" } : { kind: "loading" },
  );
  const [endBusy, setEndBusy] = useState(false);
  const [endError, setEndError] = useState<string | null>(null);
  const stoppedRef = useRef(false);

  const handleEndSession = useCallback(async () => {
    if (sessionId === null) {
      return;
    }
    setEndBusy(true);
    setEndError(null);
    try {
      const res = await endSession(sessionId);
      setPollJobId(res.job_id);
      setPhase({ kind: "analyzing", status: res.status });
    } catch (err) {
      const message = err instanceof ApiError ? err.message : "Could not end session.";
      setEndError(message);
    } finally {
      setEndBusy(false);
    }
  }, [sessionId]);

  const pollOnce = useCallback(async () => {
    if (sessionId === null || stoppedRef.current) {
      return;
    }
    if (effectiveJobId !== null) {
      try {
        const job = await getJob(effectiveJobId);
        if (job.status === "failed" || job.status === "cancelled") {
          stoppedRef.current = true;
          setPhase({
            kind: "job_failed",
            message: job.error ?? job.status,
          });
          return;
        }
      } catch {
        // Keep polling fetchReview (e.g. job 404).
      }
    }

    try {
      const result = await fetchReview(sessionId);
      if (stoppedRef.current) {
        return;
      }
      if (result.state === "ready") {
        stoppedRef.current = true;
        setPhase({ kind: "ready", review: result.review });
        return;
      }
      if (result.jobId != null && pollJobId === null) {
        setPollJobId(result.jobId);
      }
      let status = result.sessionStatus;
      if (pollJobId !== null && status === "active") {
        status = "analyzing";
      }
      const percent =
        result.progress != null ? Math.round(result.progress * 100) : null;
      setPhase({ kind: "analyzing", status, percent });
    } catch (err) {
      if (stoppedRef.current) {
        return;
      }
      if (err instanceof ApiError && err.code === "NOT_FOUND") {
        stoppedRef.current = true;
        setPhase({
          kind: "error",
          message: "This report was deleted or doesn't exist",
          retryable: false,
        });
        return;
      }
      const message = err instanceof ApiError ? err.message : "Could not load review.";
      stoppedRef.current = true;
      setPhase({ kind: "error", message });
    }
  }, [effectiveJobId, pollJobId, sessionId]);

  useEffect(() => {
    if (sessionId === null) {
      return;
    }
    stoppedRef.current = false;
    void pollOnce();
    const id = window.setInterval(() => {
      if (!stoppedRef.current) {
        void pollOnce();
      }
    }, POLL_MS);
    return () => {
      stoppedRef.current = true;
      window.clearInterval(id);
    };
  }, [pollOnce, sessionId]);

  return (
    <main id="main-content" className="review-screen">
      <h1>Review</h1>
      <p>
        <a href="/history/">Session history</a>
        {" · "}
        <a href="/today/">Today</a>
        {" · "}
        <a href="/progress/">Progress</a>
        {" · "}
        <a href="/">Setup</a>
      </p>

      {phase.kind === "need_session" && (
        <p className="status-error">
          Add <span className="status-label">?session=</span> with a session id to the URL (for example{" "}
          <code>/review/?session=1</code>).
        </p>
      )}

      {phase.kind === "loading" && <StateView variant="loading" />}

      {phase.kind === "analyzing" && (
        <>
          <StateView variant="jobRunning" label="Analysis" percent={phase.percent ?? null} />
          <p aria-live="polite">
            <span className="status-label">Status:</span> {phase.status ?? "analyzing"} — review not ready yet.
          </p>
          {phase.status === "active" && (
            <p>
              <button type="button" disabled={endBusy} onClick={() => void handleEndSession()}>
                End session
              </button>
            </p>
          )}
          {endError && (
            <p className="status-error">
              <span className="status-label">Error:</span> {endError}
            </p>
          )}
        </>
      )}

      {phase.kind === "job_failed" && (
        <StateView variant="error" message={phase.message} />
      )}

      {phase.kind === "error" && (
        <StateView
          variant="error"
          message={phase.message}
          onRetry={
            phase.retryable === false
              ? undefined
              : () => {
                  stoppedRef.current = false;
                  setPhase({ kind: "loading" });
                  void pollOnce();
                }
          }
        />
      )}

      {phase.kind === "ready" && <ReviewBody review={phase.review} />}
    </main>
  );
}