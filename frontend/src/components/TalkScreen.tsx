"use client";

import { useCallback, useEffect, useRef, useState } from "react";

import {
  ApiError,
  createSession,
  endSession,
  fetchWsTicket,
  resolveWsUrl,
  wsProtocols,
} from "@/api/client";
import { getAccessToken, readToken } from "@/api/token";
import type { MetricsFrame, VoiceState } from "@/api/types";
import { float32ToPcm16Frames, isUplinkGateOpen, resetPcmCarry } from "@/audio/pcm";
import { levelFromRms, rmsFromTimeDomain } from "@/components/mic-level";
import { Reed } from "@/components/Reed";
import { SessionActivePrompt } from "@/components/SessionActivePrompt";
import { StateView } from "@/components/StateView";
import { StatusChip } from "@/components/StatusChip";
import { isSessionActiveError } from "@/lib/sessionActive";

const TEXT_MAX = 4000;
const WORKLET_URL = "/pcm-capture-worklet.js";

const TIMED_TALK_PROMPTS = [
  { id: "tt.opinion", text: "Should people keep cameras off in online meetings?" },
  { id: "tt.process", text: "How do you get ready for work in the morning?" },
  { id: "tt.event", text: "Tell me about a time you were late." },
] as const;

type TimedDuration = 60 | 90 | 120;

function parsePositiveSessionId(raw: string | null): number | null {
  if (raw === null || !/^\d+$/.test(raw)) {
    return null;
  }
  const id = Number(raw);
  if (!Number.isSafeInteger(id) || id < 1) {
    return null;
  }
  return id;
}

function parseTalkQuery(): {
  timedTalk: boolean;
  guidedTalk: boolean;
  resumeSessionId: number | null;
} {
  if (typeof window === "undefined") {
    return { timedTalk: false, guidedTalk: false, resumeSessionId: null };
  }
  const params = new URLSearchParams(window.location.search);
  const mode = params.get("mode");
  const timedTalk = mode === "timed_talk";
  const guidedTalk = mode === "guided_talk";
  const resumeSessionId = timedTalk
    ? null
    : parsePositiveSessionId(params.get("session"));
  return { timedTalk, guidedTalk, resumeSessionId };
}

type AudioContextCtor = typeof AudioContext;

function audioContextCtor(): AudioContextCtor | null {
  if (typeof AudioContext !== "undefined") {
    return AudioContext;
  }
  const webkit = (window as Window & { webkitAudioContext?: AudioContextCtor }).webkitAudioContext;
  return webkit ?? null;
}

const V1_AUDIO_HEADER_BYTES = 9;
const PCM16_24K_SAMPLE_RATE = 24_000;

function parseV1AudioBinary(buf: ArrayBuffer): { turn: number; pcm: ArrayBuffer } | null {
  if (buf.byteLength < V1_AUDIO_HEADER_BYTES) {
    return null;
  }
  const view = new DataView(buf);
  if (view.getUint8(0) !== 1) {
    return null;
  }
  const turn = view.getUint32(1, false);
  return { turn, pcm: buf.slice(V1_AUDIO_HEADER_BYTES) };
}

const END_CLOSE_CODES = new Set([4409, 4404, 1013, 1011]);

function closeMessage(code: number): string {
  switch (code) {
    case 4409:
      return "4409: session busy";
    case 4404:
      return "4404: session missing";
    case 1013:
      return "1013: model unavailable";
    case 1011:
      return "1011: analysis failed";
    default:
      return `closed (${code})`;
  }
}

function closeErrorForCode(code: number, userEnded: boolean): string | null {
  if (code === 1000) {
    return null;
  }
  if (userEnded) {
    return END_CLOSE_CODES.has(code) ? closeMessage(code) : null;
  }
  return closeMessage(code);
}

function formatMs(value: number | null): string {
  return value === null || value === undefined ? "—" : String(value);
}

type CaptionLine = {
  turn: number;
  role: "learner" | "coach" | "correction";
  text: string;
  corrected?: string;
  note?: string;
  explanation?: string;
};

export function TalkScreen() {
  const [talkQuery] = useState(() => parseTalkQuery());
  const isTimedTalk = talkQuery.timedTalk;
  const isGuidedTalk = talkQuery.guidedTalk;
  const resumeSessionId = talkQuery.resumeSessionId;
  const [timedPromptId, setTimedPromptId] = useState<string>(TIMED_TALK_PROMPTS[0].id);
  const [timedDuration, setTimedDuration] = useState<TimedDuration>(90);
  const [phase, setPhase] = useState<"idle" | "live" | "ended">("idle");
  const [serverState, setServerState] = useState<VoiceState>("idle");
  const [captions, setCaptions] = useState<CaptionLine[]>([]);
  const [handsFree, setHandsFree] = useState(true);
  const [pttPressed, setPttPressed] = useState(false);
  const [typedText, setTypedText] = useState("");
  const [micError, setMicError] = useState<string | null>(null);
  const [socketError, setSocketError] = useState<string | null>(null);
  const [sessionActiveExtras, setSessionActiveExtras] = useState<Record<string, unknown> | null>(
    null,
  );
  const [startBusy, setStartBusy] = useState(false);
  const [sessionId, setSessionId] = useState<string | null>(null);
  const [analysisJobId, setAnalysisJobId] = useState<number | null>(null);
  const [analysisProgress, setAnalysisProgress] = useState<number | null>(null);
  const [reviewNext, setReviewNext] = useState(false);
  const [showLatency, setShowLatency] = useState(false);
  const [metrics, setMetrics] = useState<MetricsFrame | null>(null);
  const [micLevel, setMicLevel] = useState(0);

  const wsRef = useRef<WebSocket | null>(null);
  const meterRafRef = useRef<number | null>(null);
  const streamRef = useRef<MediaStream | null>(null);
  const micCtxRef = useRef<AudioContext | null>(null);
  const playbackCtxRef = useRef<AudioContext | null>(null);
  const workletRef = useRef<AudioWorkletNode | null>(null);
  const micGainRef = useRef<GainNode | null>(null);
  const playbackQueueRef = useRef<ArrayBuffer[]>([]);
  const playbackPlayingRef = useRef(false);
  const pendingAudioTagRef = useRef<{ turn: number; sr: number } | null>(null);
  const skipAudioTurnRef = useRef<Set<number>>(new Set());
  const coachPartialRef = useRef<Map<number, string>>(new Map());
  const playbackQueueLenRef = useRef(0);
  const serverStateRef = useRef<VoiceState>("idle");
  const handsFreeRef = useRef(true);
  const pttPressedRef = useRef(false);
  const endingRef = useRef(false);
  const socketErrorShownRef = useRef(false);
  const helloOkRef = useRef(false);
  const isTimedTalkRef = useRef(isTimedTalk);
  isTimedTalkRef.current = isTimedTalk;
  const isGuidedTalkRef = useRef(isGuidedTalk);
  isGuidedTalkRef.current = isGuidedTalk;

  const stopMicTracks = useCallback(() => {
    streamRef.current?.getTracks().forEach((t) => {
      t.stop();
    });
    streamRef.current = null;
  }, []);

  const syncPlaybackHold = useCallback(() => {
    const hold = playbackQueueRef.current.length + (playbackPlayingRef.current ? 1 : 0);
    playbackQueueLenRef.current = hold;
  }, []);

  const latestCaption =
    [...captions].reverse().find((line) => line.role !== "correction")?.text ?? "";

  const stopMicCapture = useCallback(() => {
    if (meterRafRef.current !== null) {
      cancelAnimationFrame(meterRafRef.current);
      meterRafRef.current = null;
    }
    setMicLevel(0);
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

  const stopPlayback = useCallback(() => {
    playbackQueueRef.current = [];
    playbackPlayingRef.current = false;
    pendingAudioTagRef.current = null;
    syncPlaybackHold();
    const ctx = playbackCtxRef.current;
    playbackCtxRef.current = null;
    if (ctx && ctx.state !== "closed") {
      void ctx.close();
    }
  }, [syncPlaybackHold]);

  const stopAllAudio = useCallback(() => {
    stopMicCapture();
    stopPlayback();
  }, [stopMicCapture, stopPlayback]);

  const playNextChunk = useCallback(async () => {
    if (playbackPlayingRef.current) {
      return;
    }
  const tag = pendingAudioTagRef.current;
    if (!tag || playbackQueueRef.current.length === 0) {
      return;
    }
    const chunk = playbackQueueRef.current.shift();
    syncPlaybackHold();
    if (!chunk) {
      return;
    }
    if (skipAudioTurnRef.current.has(tag.turn)) {
      if (playbackQueueRef.current.length > 0) {
        void playNextChunk();
      }
      return;
    }
    const Ctor = audioContextCtor();
    if (!Ctor) {
      return;
    }
    let ctx = playbackCtxRef.current;
    if (!ctx || ctx.state === "closed") {
      ctx = new Ctor();
      playbackCtxRef.current = ctx;
    }
    playbackPlayingRef.current = true;
    syncPlaybackHold();
    const pcm = new Int16Array(chunk);
    const floatBuf = new Float32Array(pcm.length);
    for (let i = 0; i < pcm.length; i += 1) {
      floatBuf[i] = pcm[i]! / 32_768;
    }
    const audioBuffer = ctx.createBuffer(1, floatBuf.length, tag.sr);
    audioBuffer.copyToChannel(floatBuf, 0);
    const source = ctx.createBufferSource();
    source.buffer = audioBuffer;
    source.connect(ctx.destination);
    source.onended = () => {
      playbackPlayingRef.current = false;
      syncPlaybackHold();
      if (playbackQueueRef.current.length > 0) {
        void playNextChunk();
      }
    };
    source.start();
  }, [syncPlaybackHold]);

  const sendJson = useCallback((obj: unknown) => {
    const ws = wsRef.current;
    if (ws && ws.readyState === WebSocket.OPEN) {
      ws.send(JSON.stringify(obj));
    }
  }, []);

  const handleWsJson = useCallback(
    (data: string) => {
      let parsed: Record<string, unknown>;
      try {
        parsed = JSON.parse(data) as Record<string, unknown>;
      } catch {
        return;
      }
      const t = parsed.t;
      if (t === "state" && typeof parsed.v === "string") {
        const v = parsed.v as VoiceState;
        serverStateRef.current = v;
        setServerState(v);
        return;
      }
      if (t === "asr" && typeof parsed.text === "string" && typeof parsed.turn === "number") {
        const turn = parsed.turn;
        setCaptions((prev) => {
          const without = prev.filter((line) => !(line.role === "learner" && line.turn === turn));
          return [...without, { turn, role: "learner", text: parsed.text as string }];
        });
        return;
      }
      if (t === "coach" && typeof parsed.delta === "string" && typeof parsed.turn === "number") {
        const turn = parsed.turn;
        const next = (coachPartialRef.current.get(turn) ?? "") + (parsed.delta as string);
        coachPartialRef.current.set(turn, next);
        setCaptions((prev) => {
          const without = prev.filter((line) => !(line.role === "coach" && line.turn === turn));
          return [...without, { turn, role: "coach", text: next }];
        });
        return;
      }
      if (t === "coach_done" && typeof parsed.turn === "number") {
        coachPartialRef.current.delete(parsed.turn);
        return;
      }
      if (
        t === "correction" &&
        typeof parsed.turn === "number" &&
        typeof parsed.original === "string" &&
        typeof parsed.corrected === "string"
      ) {
        const turn = parsed.turn;
        setCaptions((prev) => {
          const without = prev.filter(
            (line) => !(line.role === "correction" && line.turn === turn),
          );
          return [
            ...without,
            {
              turn,
              role: "correction",
              text: parsed.original as string,
              corrected: parsed.corrected as string,
              note: typeof parsed.note === "string" ? parsed.note : undefined,
              explanation:
                typeof parsed.explanation === "string" ? parsed.explanation : undefined,
            },
          ];
        });
        return;
      }
      if (t === "hello_ok") {
        helloOkRef.current = true;
        sendJson({ t: "mode", handsfree: handsFreeRef.current });
        setPhase("live");
        const ws = wsRef.current;
        if (ws) {
          void startMic(ws);
        }
        return;
      }
      if (t === "audio" && typeof parsed.turn === "number" && typeof parsed.sr === "number") {
        pendingAudioTagRef.current = { turn: parsed.turn, sr: parsed.sr };
        return;
      }
      if (t === "error") {
        const code = String(parsed.code ?? "ERROR");
        const message = String(parsed.message ?? "Error");
        const text = `${code}: ${message}`;
        socketErrorShownRef.current = true;
        setSocketError(text);
        if (code === "TTS_FAILED") {
          const turn = pendingAudioTagRef.current?.turn;
          if (turn !== undefined) {
            skipAudioTurnRef.current.add(turn);
          }
          playbackQueueRef.current = [];
          playbackPlayingRef.current = false;
          pendingAudioTagRef.current = null;
          syncPlaybackHold();
        }
        return;
      }
      if (t === "metrics") {
        setMetrics(parsed as unknown as MetricsFrame);
        return;
      }
      if (t === "analysis") {
        if (typeof parsed.job === "number") {
          setAnalysisJobId(parsed.job);
        }
        if (typeof parsed.progress === "number") {
          setAnalysisProgress(Math.round(parsed.progress * 100));
          if (parsed.progress >= 1 && endingRef.current) {
            setReviewNext(true);
          }
        }
      }
    },
    [syncPlaybackHold],
  );

  const handleWsBinary = useCallback(
    (buf: ArrayBuffer) => {
      const v1 = parseV1AudioBinary(buf);
      if (v1) {
        pendingAudioTagRef.current = { turn: v1.turn, sr: PCM16_24K_SAMPLE_RATE };
        playbackQueueRef.current.push(v1.pcm);
        syncPlaybackHold();
        void playNextChunk();
        return;
      }
      if (!pendingAudioTagRef.current) {
        return;
      }
      playbackQueueRef.current.push(buf);
      syncPlaybackHold();
      void playNextChunk();
    },
    [playNextChunk, syncPlaybackHold],
  );

  const maybeSendFrames = useCallback(
    (ws: WebSocket, chunk: Float32Array, sampleRate: number) => {
      const gateOpen = isUplinkGateOpen(playbackQueueLenRef.current, serverStateRef.current);
      const maySend = handsFreeRef.current ? gateOpen : pttPressedRef.current && gateOpen;
      if (!maySend || ws.readyState !== WebSocket.OPEN) {
        return;
      }
      const frames = float32ToPcm16Frames(chunk, sampleRate);
      for (const frame of frames) {
        ws.send(frame);
      }
    },
    [],
  );

  const startMic = useCallback(
    async (ws: WebSocket) => {
      if (!navigator.mediaDevices?.getUserMedia) {
        setMicError("Microphone API unavailable.");
        return;
      }
      let stream: MediaStream;
      try {
        stream = await navigator.mediaDevices.getUserMedia({
          audio: { echoCancellation: true, channelCount: 1 },
        });
      } catch (err) {
        setMicError(err instanceof Error ? err.message : "Microphone blocked or unavailable.");
        return;
      }
      streamRef.current = stream;
      const Ctor = audioContextCtor();
      if (!Ctor) {
        stopMicTracks();
        setMicError("AudioContext unavailable.");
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
        setMicError("Could not load audio worklet.");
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
          setMicLevel(percent / 100);
          meterRafRef.current = requestAnimationFrame(tickMeter);
        };
        meterRafRef.current = requestAnimationFrame(tickMeter);
      }
      const worklet = new AudioWorkletNode(ctx, "pcm-capture-processor");
      const silent = ctx.createGain();
      silent.gain.value = 0;
      worklet.port.onmessage = (event: MessageEvent<Float32Array>) => {
        maybeSendFrames(ws, event.data, ctx.sampleRate);
      };
      source.connect(worklet);
      worklet.connect(silent);
      silent.connect(ctx.destination);
      workletRef.current = worklet;
      micGainRef.current = silent;
    },
    [maybeSendFrames, stopMicTracks],
  );

  const closeSocket = useCallback(() => {
    const ws = wsRef.current;
    wsRef.current = null;
    if (ws && ws.readyState === WebSocket.OPEN) {
      ws.close();
    }
  }, []);

  useEffect(() => {
    return () => {
      closeSocket();
      stopAllAudio();
    };
  }, [closeSocket, stopAllAudio]);

  async function handleStart(replaceActive?: "abandon") {
    resetPcmCarry();
    setSocketError(null);
    setSessionActiveExtras(null);
    socketErrorShownRef.current = false;
    setMicError(null);
    setSessionId(null);
    setAnalysisJobId(null);
    setReviewNext(false);
    setAnalysisProgress(null);
    endingRef.current = false;
    helloOkRef.current = false;
    setStartBusy(true);
    let session;
    let createdSession = false;
    try {
      if (isTimedTalkRef.current) {
        session = await createSession({
          mode: "timed_talk",
          prompt_id: timedPromptId,
          duration_s: timedDuration,
          ...(replaceActive ? { replace_active: replaceActive } : {}),
        });
        createdSession = true;
      } else if (isGuidedTalkRef.current) {
        if (resumeSessionId !== null) {
          session = { id: resumeSessionId, ws_url: `/ws/v1/session/${resumeSessionId}` };
        } else {
          session = await createSession({
            mode: "guided_talk",
            ...(replaceActive ? { replace_active: replaceActive } : {}),
          });
          createdSession = true;
        }
      } else if (resumeSessionId !== null) {
        session = { id: resumeSessionId, ws_url: `/ws/v1/session/${resumeSessionId}` };
      } else {
        session = await createSession({
          mode: "conversation",
          ...(replaceActive ? { replace_active: replaceActive } : {}),
        });
        createdSession = true;
      }
    } catch (err) {
      if (isSessionActiveError(err) && resumeSessionId === null) {
        setSessionActiveExtras(err.extras ?? {});
        setStartBusy(false);
        return;
      }
      const message = err instanceof ApiError ? err.message : "Could not start session.";
      setSocketError(message);
      setStartBusy(false);
      return;
    }
    let socketToken: string;
    try {
      if (getAccessToken()) {
        const ticket = await fetchWsTicket();
        socketToken = ticket.ticket;
      } else {
        socketToken = readToken();
      }
    } catch {
      if (createdSession) {
        try {
          await endSession(session.id);
        } catch {
          /* best-effort cleanup */
        }
      }
      setSocketError("Could not authorize WebSocket.");
      setStartBusy(false);
      return;
    }
    const protocols = wsProtocols(socketToken);
    const ws = new WebSocket(resolveWsUrl(session.ws_url), protocols);
    setSessionId(String(session.id));
    wsRef.current = ws;
    ws.binaryType = "arraybuffer";
    ws.onopen = () => {
      handsFreeRef.current = true;
      setHandsFree(true);
      sendJson({
        t: "hello",
        v: 1,
        audio_in: "pcm16_16k",
        audio_out: ["pcm16_24k"],
        resume_after: null,
      });
    };
    ws.onmessage = (event) => {
      if (typeof event.data === "string") {
        handleWsJson(event.data);
      } else if (event.data instanceof ArrayBuffer) {
        handleWsBinary(event.data);
      }
    };
    ws.onclose = (event) => {
      const msg = closeErrorForCode(event.code, endingRef.current);
      if (msg && !socketErrorShownRef.current) {
        setSocketError(msg);
      }
      stopAllAudio();
      setPhase((p) => (p === "idle" ? "idle" : "ended"));
    };
    ws.onerror = () => {
      setSocketError("WebSocket error.");
    };
    setStartBusy(false);
  }

  function toggleHandsFree() {
    const next = !handsFree;
    setHandsFree(next);
    handsFreeRef.current = next;
    if (!next) {
      setPttPressed(false);
      pttPressedRef.current = false;
    }
    sendJson({ t: "mode", handsfree: next });
  }

  function setPtt(on: boolean) {
    if (handsFree) {
      return;
    }
    setPttPressed(on);
    pttPressedRef.current = on;
    sendJson({ t: "ptt", on });
  }

  function sendTyped() {
    const text = typedText.trim();
    if (!text || text.length > TEXT_MAX) {
      return;
    }
    sendJson({ t: "text", text });
    setTypedText("");
  }

  function handleEnd() {
    endingRef.current = true;
    sendJson({ t: "end" });
    stopAllAudio();
    setPhase("ended");
  }

  function handleEndTurn() {
    sendJson({ t: "end_turn" });
  }

  const micActive =
    phase === "live" &&
    (handsFree || pttPressed) &&
    !micError &&
    (serverState === "listening" || serverState === "idle");

  return (
    <main id="main-content" className="talk-screen">
      <h1>
        {isTimedTalk ? "Timed talk" : isGuidedTalk ? "Guided talk" : "Conversation"}
      </h1>
      <ul className="secondary-nav" aria-label="Secondary">
        <li>
        <a href="/today/">Today</a>
        </li>
        <li>
        <a href="/words/">Words</a>
        </li>
        <li>
        <a href="/scenarios/">Scenarios</a>
        </li>
        <li>
        <a href="/week/">Week</a>
        </li>
        {isTimedTalk && (
          <li>
            <StatusChip label={`${timedDuration}s`} />
          </li>
        )}
      </ul>
      <p className="headphones-notice">
        Use headphones so the coach&apos;s voice is not picked up by the microphone.
      </p>

      {phase !== "idle" && (
        <Reed
          voiceState={serverState}
          level={serverState === "listening" ? micLevel : 0}
        />
      )}

      <p className="talk-state" aria-live="polite">
        <span className="status-label">Coach state:</span> {serverState}
      </p>
      {latestCaption && phase !== "idle" && (
        <p className="talk-live-caption" aria-live="polite">
          {latestCaption}
        </p>
      )}

      {phase === "idle" && (
        <>
          {isGuidedTalk && !isTimedTalk && (
            <p>
              Coach me adds a short grammar hint after each of your turns, then the coach replies as
              usual.
            </p>
          )}
          {isTimedTalk && (
            <>
              <p>Choose a prompt. The server ends your turn at 60, 90, or 120 seconds (default 90).</p>
              <p>
                <label htmlFor="timed-prompt">
                  <span className="status-label">Prompt:</span>
                </label>{" "}
                <select
                  id="timed-prompt"
                  value={timedPromptId}
                  onChange={(e) => setTimedPromptId(e.target.value)}
                >
                  {TIMED_TALK_PROMPTS.map((p) => (
                    <option key={p.id} value={p.id}>
                      {p.text}
                    </option>
                  ))}
                </select>
              </p>
              <p>
                <label htmlFor="timed-duration">
                  <span className="status-label">Length (seconds):</span>
                </label>{" "}
                <select
                  id="timed-duration"
                  value={timedDuration}
                  onChange={(e) => setTimedDuration(Number(e.target.value) as TimedDuration)}
                >
                  <option value={60}>60</option>
                  <option value={90}>90</option>
                  <option value={120}>120</option>
                </select>
              </p>
            </>
          )}
          {socketError && (
            <p className="status-error">
              <span className="status-label">Error:</span> {socketError}
            </p>
          )}
          {sessionActiveExtras && (
            <SessionActivePrompt
              extras={sessionActiveExtras}
              busy={startBusy}
              onStartInstead={() => void handleStart("abandon")}
            />
          )}
          <p>
            <button type="button" disabled={startBusy} onClick={() => void handleStart()}>
              Start
            </button>
          </p>
        </>
      )}

      {phase !== "idle" && (
        <>
          <section className="panel" aria-labelledby="voice-heading">
            <h2 id="voice-heading" className="section-label">
              Voice
            </h2>
            <div className="mic-control">
              <button
                type="button"
                className={`mic-button${micActive ? " mic-button--active" : ""}`}
                aria-pressed={micActive}
                aria-label={micActive ? "Microphone active" : "Microphone idle"}
                disabled
              >
                Mic
              </button>
              <span className="mic-button__label">
                <span className="status-label">Microphone</span>
              </span>
            </div>
          </section>

          <section className="panel" aria-labelledby="captions-heading">
            <h2 id="captions-heading" className="section-label">
              Captions
            </h2>
            <ul className="caption-list">
              {captions.map((line) =>
                line.role === "correction" ? (
                  <li key={`correction-${line.turn}`} className="caption-correction">
                    <span className="status-label">You said:</span> {line.text}
                    <br />
                    <span className="status-label">Try this:</span> {line.corrected}
                    {line.note ? (
                      <>
                        <br />
                        <span className="caption-note">{line.note}</span>
                      </>
                    ) : null}
                    {line.explanation ? (
                      <>
                        <br />
                        <span className="caption-note">{line.explanation}</span>
                      </>
                    ) : null}
                  </li>
                ) : (
                  <li
                    key={`${line.role}-${line.turn}`}
                    className={line.role === "learner" ? "caption-learner" : "caption-coach"}
                  >
                    <span className="status-label">{line.role === "learner" ? "You" : "Coach"}:</span>{" "}
                    {line.text}
                  </li>
                ),
              )}
            </ul>
          </section>

          <section className="panel" aria-labelledby="mode-heading">
            <h2 id="mode-heading" className="section-label">
              Input
            </h2>
            {micError && (
              <p className="status-error">
                <span className="status-label">Microphone:</span> {micError}
              </p>
            )}
            <p>
              <button type="button" aria-pressed={handsFree} onClick={toggleHandsFree}>
                {handsFree ? "Hands-free (on)" : "Push-to-talk (on)"}
              </button>
            </p>
            {!handsFree && (
              <p>
                <button
                  type="button"
                  aria-pressed={pttPressed}
                  onPointerDown={() => setPtt(true)}
                  onPointerUp={() => setPtt(false)}
                  onPointerLeave={() => setPtt(false)}
                  onKeyDown={(e) => {
                    if (e.repeat) {
                      return;
                    }
                    if (e.key === " " || e.key === "Spacebar") {
                      e.preventDefault();
                      setPtt(true);
                    }
                  }}
                  onKeyUp={(e) => {
                    if (e.key === " " || e.key === "Spacebar") {
                      e.preventDefault();
                      setPtt(false);
                    }
                  }}
                >
                  Hold to talk
                </button>
              </p>
            )}
            <p>
              <label htmlFor="typed-fallback">Typed message</label>
            </p>
            <p>
              <input
                id="typed-fallback"
                type="text"
                value={typedText}
                maxLength={TEXT_MAX}
                onChange={(e) => setTypedText(e.target.value)}
                onKeyDown={(e) => {
                  if (e.key === "Enter") {
                    e.preventDefault();
                    sendTyped();
                  }
                }}
              />
            </p>
            <p>
              <button type="button" onClick={sendTyped}>
                Send text
              </button>
            </p>
          </section>

          <section aria-labelledby="latency-heading">
            <h2 id="latency-heading">Latency</h2>
            <p>
              <label>
                <input
                  type="checkbox"
                  checked={showLatency}
                  onChange={(e) => setShowLatency(e.target.checked)}
                />{" "}
                Show latest metrics
              </label>
            </p>
            {showLatency && (
              <dl className="metrics-dl">
                <div>
                  <dt>asr_ms</dt>
                  <dd>{formatMs(metrics?.asr_ms ?? null)}</dd>
                </div>
                <div>
                  <dt>llm_first_ms</dt>
                  <dd>{formatMs(metrics?.llm_first_ms ?? null)}</dd>
                </div>
                <div>
                  <dt>time to first audio (tts_first_ms)</dt>
                  <dd>{formatMs(metrics?.tts_first_ms ?? null)}</dd>
                </div>
                <div>
                  <dt>total_ms</dt>
                  <dd>{formatMs(metrics?.total_ms ?? null)}</dd>
                </div>
              </dl>
            )}
          </section>

          {socketError && (
            <p className="status-error">
              <span className="status-label">Error:</span> {socketError}
            </p>
          )}

          {analysisProgress !== null && (
            <StateView variant="jobRunning" label="Analysis" percent={analysisProgress} />
          )}
          {reviewNext && sessionId && (
            <p>
              Session ended.{" "}
              <a
                href={
                  analysisJobId != null
                    ? `/review/?session=${encodeURIComponent(sessionId)}&job=${analysisJobId}`
                    : `/review/?session=${encodeURIComponent(sessionId)}`
                }
              >
                Open review
              </a>
            </p>
          )}

          <p>
            {isTimedTalk ? (
              <button type="button" onClick={handleEndTurn}>
                End turn
              </button>
            ) : (
              <button type="button" onClick={handleEnd}>
                End
              </button>
            )}
          </p>
        </>
      )}
    </main>
  );
}
