"use client";

import { useCallback, useEffect, useMemo, useRef, useState } from "react";

import { float32ToPcm16Samples } from "@/audio/pcm";
import { pcm16ToWav } from "@/audio/wav";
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
  PracticeRunCreateBody,
  PracticeRunStatus,
  PracticeStep,
} from "@/api/types";
import { levelFromRms, rmsFromTimeDomain } from "@/components/mic-level";
import { Reed } from "@/components/Reed";
import { SessionActivePrompt } from "@/components/SessionActivePrompt";
import { StateView } from "@/components/StateView";

const WORKLET_URL = "/pcm-capture-worklet.js";
const MAX_PRACTICE_SAMPLES = 480_000;

type AudioContextCtor = typeof AudioContext;

function audioContextCtor(): AudioContextCtor | null {
  if (typeof AudioContext !== "undefined") {
    return AudioContext;
  }
  const webkit = (window as Window & { webkitAudioContext?: AudioContextCtor }).webkitAudioContext;
  return webkit ?? null;
}

function mergePcmChunks(chunks: Int16Array[]): Int16Array {
  const total = chunks.reduce((sum, chunk) => sum + chunk.length, 0);
  const out = new Int16Array(total);
  let offset = 0;
  for (const chunk of chunks) {
    out.set(chunk, offset);
    offset += chunk.length;
  }
  return out;
}

type ScreenPhase =
  | { kind: "need_concept" }
  | { kind: "starting"; replaceActive?: "abandon" }
  | { kind: "session_active"; extras: Record<string, unknown> }
  | { kind: "error"; message: string }
  | { kind: "ready"; runId: number; step: PracticeStep; status: PracticeRunStatus | null };

function parseQuery(): {
  conceptId: string | null;
  lexiconItemId: number | null;
  observationId: number | null;
  recommendationId: number | null;
  runId: number | null;
} {
  if (typeof window === "undefined") {
    return {
      conceptId: null,
      lexiconItemId: null,
      observationId: null,
      recommendationId: null,
      runId: null,
    };
  }
  const params = new URLSearchParams(window.location.search);
  const conceptId = params.get("concept");
  const lexRaw = params.get("lexicon");
  const obsRaw = params.get("observation");
  const recRaw = params.get("recommendation");
  const runRaw = params.get("run");
  const lexiconItemId = lexRaw && /^\d+$/.test(lexRaw) ? Number(lexRaw) : null;
  const observationId = obsRaw && /^\d+$/.test(obsRaw) ? Number(obsRaw) : null;
  const recommendationId = recRaw && /^\d+$/.test(recRaw) ? Number(recRaw) : null;
  const runId = runRaw && /^\d+$/.test(runRaw) ? Number(runRaw) : null;
  return { conceptId, lexiconItemId, observationId, recommendationId, runId };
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
    query.conceptId === null && query.lexiconItemId === null && query.runId === null
      ? { kind: "need_concept" }
      : { kind: "starting", replaceActive: undefined },
  );
  const [answer, setAnswer] = useState("");
  const [lastFeedback, setLastFeedback] = useState<PracticeAttemptResponse | null>(null);
  const [busy, setBusy] = useState(false);
  const [isRecording, setIsRecording] = useState(false);
  const [audioBlob, setAudioBlob] = useState<Blob | null>(null);
  const [captureError, setCaptureError] = useState<string | null>(null);
  const [itemError, setItemError] = useState<string | null>(null);
  const [recordLevel, setRecordLevel] = useState(0);

  const streamRef = useRef<MediaStream | null>(null);
  const meterRafRef = useRef<number | null>(null);
  const micCtxRef = useRef<AudioContext | null>(null);
  const workletRef = useRef<AudioWorkletNode | null>(null);
  const micGainRef = useRef<GainNode | null>(null);
  const pcmChunksRef = useRef<Int16Array[]>([]);
  const pcmTotalRef = useRef(0);
  const captureActiveRef = useRef(false);
  const finishRecordingRef = useRef<() => void>(() => {});

  const stopMicTracks = useCallback(() => {
    streamRef.current?.getTracks().forEach((track) => {
      track.stop();
    });
    streamRef.current = null;
  }, []);

  const resetPcmBuffer = useCallback(() => {
    pcmChunksRef.current = [];
    pcmTotalRef.current = 0;
  }, []);

  const stopMicCapture = useCallback(() => {
    if (meterRafRef.current !== null) {
      cancelAnimationFrame(meterRafRef.current);
      meterRafRef.current = null;
    }
    setRecordLevel(0);
    workletRef.current?.disconnect();
    workletRef.current = null;
    micGainRef.current?.disconnect();
    micGainRef.current = null;
    stopMicTracks();
    const ctx = micCtxRef.current;
    micCtxRef.current = null;
    if (ctx && ctx.state !== "closed") {
      void ctx.close();
    }
  }, [stopMicTracks]);

  const resetCaptureState = useCallback(() => {
    captureActiveRef.current = false;
    if (workletRef.current) {
      workletRef.current.port.onmessage = null;
    }
    stopMicCapture();
    resetPcmBuffer();
    setIsRecording(false);
    setAudioBlob(null);
    setCaptureError(null);
  }, [resetPcmBuffer, stopMicCapture]);

  const finishRecording = useCallback(() => {
    if (!captureActiveRef.current) {
      return;
    }
    captureActiveRef.current = false;
    if (workletRef.current) {
      workletRef.current.port.onmessage = null;
    }
    stopMicCapture();
    setIsRecording(false);
    if (pcmTotalRef.current > 0) {
      setAudioBlob(pcm16ToWav(mergePcmChunks(pcmChunksRef.current)));
    } else {
      setAudioBlob(null);
    }
  }, [stopMicCapture]);

  useEffect(() => {
    finishRecordingRef.current = finishRecording;
  }, [finishRecording]);

  const releaseMicInProgress = useCallback(() => {
    captureActiveRef.current = false;
    if (workletRef.current) {
      workletRef.current.port.onmessage = null;
    }
    stopMicCapture();
    setIsRecording(false);
  }, [stopMicCapture]);

  const appendPcmSamples = useCallback((fresh: Int16Array) => {
    if (!captureActiveRef.current || pcmTotalRef.current >= MAX_PRACTICE_SAMPLES) {
      return;
    }
    const room = MAX_PRACTICE_SAMPLES - pcmTotalRef.current;
    const slice = fresh.length > room ? fresh.subarray(0, room) : fresh;
    pcmChunksRef.current.push(slice);
    pcmTotalRef.current += slice.length;
    if (pcmTotalRef.current >= MAX_PRACTICE_SAMPLES) {
      finishRecordingRef.current();
    }
  }, []);

  const loadRun = useCallback(async (runId: number) => {
    resetCaptureState();
    const [step, status] = await Promise.all([getPracticeNext(runId), getPracticeRun(runId)]);
    setPhase({ kind: "ready", runId, step, status });
    setLastFeedback(null);
    setAnswer("");
    setItemError(null);
  }, [resetCaptureState]);

  const canGoBack = useMemo(() => {
    if (phase.kind !== "ready") {
      return false;
    }
    return phase.status?.can_go_back === true;
  }, [phase]);

  useEffect(() => {
    return () => {
      stopMicCapture();
    };
  }, [stopMicCapture]);

  useEffect(() => {
    if (phase.kind !== "starting") {
      return;
    }
    let cancelled = false;
    const replaceActive = phase.kind === "starting" ? phase.replaceActive : undefined;
    async function boot() {
      try {
        if (query.runId !== null) {
          await loadRun(query.runId);
          return;
        }
        if (!query.conceptId && query.lexiconItemId === null) {
          setPhase({ kind: "need_concept" });
          return;
        }
        let runId: number;
        const createBody: PracticeRunCreateBody =
          query.lexiconItemId !== null
            ? { lexicon_item_id: query.lexiconItemId }
            : {
                concept_id: query.conceptId!,
                source_observation_id: query.observationId,
                recommendation_id: query.recommendationId,
              };
        if (replaceActive) {
          createBody.replace_active = replaceActive;
        }
        try {
          const created = await createPracticeRun(createBody);
          runId = created.run_id;
        } catch (err) {
          if (
            err instanceof ApiError &&
            err.status === 409 &&
            err.code === "SESSION_ACTIVE" &&
            query.conceptId &&
            !replaceActive
          ) {
            const extras = err.extras ?? {};
            const mode = typeof extras.mode === "string" ? extras.mode : "";
            const activeConcept =
              typeof extras.concept_id === "string" ? extras.concept_id : null;
            const rawRunId = extras.run_id;
            const resumed =
              typeof rawRunId === "number"
                ? rawRunId
                : typeof rawRunId === "string"
                  ? Number(rawRunId)
                  : NaN;
            if (mode === "practice" && activeConcept === query.conceptId && Number.isFinite(resumed)) {
              runId = resumed;
            } else if (!cancelled) {
              setPhase({ kind: "session_active", extras });
              return;
            } else {
              return;
            }
          } else if (
            err instanceof ApiError &&
            err.status === 409 &&
            err.code === "SESSION_ACTIVE" &&
            !replaceActive &&
            !cancelled
          ) {
            setPhase({ kind: "session_active", extras: err.extras ?? {} });
            return;
          } else {
            throw err;
          }
        }
        if (cancelled) {
          return;
        }
        if (typeof window !== "undefined") {
          const params = new URLSearchParams(window.location.search);
          params.set("run", String(runId));
          params.delete("concept");
          params.delete("lexicon");
          params.delete("observation");
          params.delete("recommendation");
          const nextUrl = `${window.location.pathname}?${params.toString()}`;
          window.history.replaceState(null, "", nextUrl);
        }
        await loadRun(runId);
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
  }, [loadRun, phase, query]);

  const progressLabel = useMemo(() => {
    if (phase.kind !== "ready" || !phase.status) {
      return null;
    }
    const { done, total } = phase.status.progress;
    return `${done} / ${total}`;
  }, [phase]);

  async function handleAdvance(action: "start" | "continue" | "back") {
    if (phase.kind !== "ready") {
      return;
    }
    setBusy(true);
    try {
      const step = await advancePracticeRun(phase.runId, action);
      const status = await getPracticeRun(phase.runId);
      setPhase({ kind: "ready", runId: phase.runId, step, status });
      setLastFeedback(null);
      setAnswer("");
      setItemError(null);
    } catch (err) {
      const message = err instanceof ApiError ? err.message : "Could not continue.";
      setPhase({ kind: "error", message });
    } finally {
      setBusy(false);
    }
  }

  const handleStartRecord = useCallback(async () => {
    if (phase.kind !== "ready") {
      return;
    }
    setCaptureError(null);
    setAudioBlob(null);
    resetPcmBuffer();
    stopMicCapture();

    if (!navigator.mediaDevices?.getUserMedia) {
      setCaptureError("Microphone API unavailable.");
      return;
    }
    let stream: MediaStream;
    try {
      stream = await navigator.mediaDevices.getUserMedia({
        audio: { echoCancellation: true, channelCount: 1 },
      });
    } catch (err) {
      setCaptureError(err instanceof Error ? err.message : "Microphone blocked or unavailable.");
      return;
    }
    streamRef.current = stream;

    const Ctor = audioContextCtor();
    if (!Ctor) {
      stopMicTracks();
      setCaptureError("AudioContext unavailable.");
      return;
    }
    const ctx = new Ctor();
    micCtxRef.current = ctx;
    try {
      await ctx.audioWorklet.addModule(WORKLET_URL);
    } catch {
      stopMicTracks();
      micCtxRef.current = null;
      void ctx.close();
      setCaptureError("Could not load audio worklet.");
      return;
    }

    const source = ctx.createMediaStreamSource(stream);
    if (typeof ctx.createAnalyser === "function") {
      const analyser = ctx.createAnalyser();
      analyser.fftSize = 1024;
      source.connect(analyser);
      const meterBuf = new Uint8Array(analyser.fftSize);
      const tickMeter = () => {
        if (micCtxRef.current !== ctx) {
          return;
        }
        analyser.getByteTimeDomainData(meterBuf);
        const { percent } = levelFromRms(rmsFromTimeDomain(meterBuf));
        setRecordLevel(percent / 100);
        meterRafRef.current = requestAnimationFrame(tickMeter);
      };
      meterRafRef.current = requestAnimationFrame(tickMeter);
    }

    const worklet = new AudioWorkletNode(ctx, "pcm-capture-processor");
    const silent = ctx.createGain();
    silent.gain.value = 0;
    worklet.port.onmessage = (event: MessageEvent<Float32Array>) => {
      if (!captureActiveRef.current) {
        return;
      }
      const pcm = float32ToPcm16Samples(event.data, ctx.sampleRate);
      appendPcmSamples(pcm);
    };
    source.connect(worklet);
    worklet.connect(silent);
    silent.connect(ctx.destination);
    workletRef.current = worklet;
    micGainRef.current = silent;
    captureActiveRef.current = true;
    setIsRecording(true);
  }, [appendPcmSamples, phase, resetPcmBuffer, stopMicCapture, stopMicTracks]);

  const handleStopRecord = useCallback(() => {
    finishRecording();
  }, [finishRecording]);

  async function handleSubmitItem(item: PracticeItemStep) {
    if (phase.kind !== "ready") {
      return;
    }
    if (item.spoken && !audioBlob && !answer.trim()) {
      setCaptureError("Add a short recording or type your answer.");
      setItemError(null);
      return;
    }
    if (!item.spoken && !answer.trim()) {
      setItemError(
        item.choices?.length
          ? "Choose an answer before continuing."
          : "Enter an answer before submitting.",
      );
      setCaptureError(null);
      return;
    }
    setBusy(true);
    setLastFeedback(null);
    setCaptureError(null);
    setItemError(null);
    try {
      let result: PracticeAttemptResponse;
      if (item.spoken && audioBlob) {
        result = await submitPracticeAttemptAudio(phase.runId, item.item_id, audioBlob, "practice.wav");
      } else if (item.spoken && answer.trim()) {
        result = await submitPracticeAttempt(phase.runId, item.item_id, answer.trim());
      } else if (!item.spoken) {
        result = await submitPracticeAttempt(phase.runId, item.item_id, answer.trim());
      } else {
        setCaptureError("Add a short recording or type your answer.");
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
    releaseMicInProgress();
    setBusy(true);
    try {
      await endPracticeRun(phase.runId);
      window.location.href = "/today/";
    } catch {
      setPhase({ kind: "error", message: "Could not end practice. Try again." });
    } finally {
      setBusy(false);
    }
  }

  function previousControl() {
    if (!canGoBack) {
      return null;
    }
    return (
      <p>
        <button type="button" disabled={busy} onClick={() => void handleAdvance("back")}>
          Previous
        </button>
      </p>
    );
  }

  return (
    <main id="main-content" className="practice-screen">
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

      {phase.kind === "starting" && <StateView variant="loading" label="Starting" />}

      {phase.kind === "session_active" && (
        <SessionActivePrompt
          extras={phase.extras}
          onStartInstead={() => setPhase({ kind: "starting", replaceActive: "abandon" })}
        />
      )}

      {phase.kind === "error" && (
        <StateView variant="error" message={phase.message} />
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
            <section
              className="panel panel--readonly practice-mode-teach"
              aria-labelledby="teach-heading"
            >
              <h2 id="teach-heading" className="section-label">
                Teach
              </h2>
              <TeachBlock
                sections={phase.step.sections}
                cardReviewed={phase.status?.card_reviewed ?? true}
              />
              {previousControl()}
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
              {previousControl()}
              <p>
                <button type="button" disabled={busy} onClick={() => void handleAdvance("continue")}>
                  Continue
                </button>
              </p>
            </section>
          )}

          {phase.step.kind === "item" && (
            <section
              className={`panel${phase.step.spoken ? " practice-mode-spoken" : " practice-mode-check"}`}
              aria-labelledby="item-heading"
            >
              <h2 id="item-heading" className="section-label">
                {phase.step.spoken ? "Spoken" : phase.step.choices?.length ? "Check" : "Typed"}
              </h2>
              <p>{phase.step.prompt}</p>
              {phase.step.incorrect_sentence ? (
                <blockquote>
                  <p className="status-label">Fix this sentence</p>
                  <p>
                    <q>{phase.step.incorrect_sentence}</q>
                  </p>
                </blockquote>
              ) : null}
              {phase.step.instructions ? <p>{phase.step.instructions}</p> : null}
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
                          onChange={() => {
                            setAnswer(choice.text);
                            setItemError(null);
                          }}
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
                    onChange={(e) => {
                      setAnswer(e.target.value);
                      setItemError(null);
                    }}
                    rows={3}
                  />
                </p>
              )}
              {phase.step.spoken && (
                <>
                  <p>
                    <span className="status-label">Record cap:</span> 30 s
                  </p>
                  <p className="headphones-notice">
                    Use headphones so the coach&apos;s voice is not picked up by the microphone.
                  </p>
                  <Reed
                    voiceState={isRecording ? "listening" : "idle"}
                    level={isRecording ? recordLevel : 0}
                  />
                  <p>
                    {!isRecording ? (
                      <button
                        type="button"
                        className="mic-button"
                        disabled={busy}
                        onClick={() => void handleStartRecord()}
                      >
                        Record
                      </button>
                    ) : (
                      <button type="button" disabled={busy} onClick={() => handleStopRecord()}>
                        Stop
                      </button>
                    )}
                    {audioBlob ? (
                      <>
                        {" "}
                        <span className="status-label">Recording ready</span>
                      </>
                    ) : null}
                  </p>
                  {captureError && (
                    <p className="status-error">
                      <span className="status-label">Error:</span> {captureError}
                    </p>
                  )}
                </>
              )}
              {lastFeedback?.feedback?.text && (
                <p aria-live="polite">
                  <span className="status-label">Feedback:</span> {lastFeedback.feedback.text}
                </p>
              )}
              {itemError && (
                <p className="status-error">
                  <span className="status-label">Error:</span> {itemError}
                </p>
              )}
              {previousControl()}
              <p>
                <button
                  type="button"
                  disabled={
                    busy ||
                    isRecording ||
                    (phase.step.spoken ? !audioBlob && !answer.trim() : false)
                  }
                  onClick={() => void handleSubmitItem(phase.step as PracticeItemStep)}
                >
                  {phase.step.choices?.length ? "Continue" : "Submit"}
                </button>
              </p>
            </section>
          )}

          {phase.step.kind === "abandoned" && (
            <section aria-labelledby="abandoned-heading">
              <h2 id="abandoned-heading">Practice ended</h2>
              <p>You left this run. You can start again from Today when you are ready.</p>
              <p>
                <a href="/today/">Back to Today</a>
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

          {phase.step.kind !== "verdict" &&
            phase.step.kind !== "abandoned" && (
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