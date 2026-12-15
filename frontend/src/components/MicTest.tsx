"use client";

import { useEffect, useRef, useState } from "react";

import { levelFromRms, rmsFromTimeDomain, type LevelLabel } from "@/components/mic-level";
import { Reed } from "@/components/Reed";
import { StateView } from "@/components/StateView";

const RECORD_MS = 3000;

type AudioContextCtor = typeof AudioContext;

function audioContextCtor(): AudioContextCtor | null {
  if (typeof AudioContext !== "undefined") {
    return AudioContext;
  }
  const webkit = (window as Window & { webkitAudioContext?: AudioContextCtor }).webkitAudioContext;
  return webkit ?? null;
}

export function MicTest() {
  const [micState, setMicState] = useState("Microphone: idle");
  const [meterNote, setMeterNote] = useState("Level: not started");
  const [levelLabel, setLevelLabel] = useState<LevelLabel>("silent");
  const [levelPercent, setLevelPercent] = useState(0);
  const [playbackUrl, setPlaybackUrl] = useState<string | null>(null);
  const [recording, setRecording] = useState(false);
  const [micDenied, setMicDenied] = useState(false);
  const streamRef = useRef<MediaStream | null>(null);
  const recorderRef = useRef<MediaRecorder | null>(null);
  const audioRef = useRef<AudioContext | null>(null);
  const rafRef = useRef<number | null>(null);
  const playbackRef = useRef<string | null>(null);

  function stopMeter() {
    if (rafRef.current !== null) {
      cancelAnimationFrame(rafRef.current);
      rafRef.current = null;
    }
    const ctx = audioRef.current;
    audioRef.current = null;
    if (ctx && ctx.state !== "closed") {
      void ctx.close();
    }
  }

  function stopStream() {
    streamRef.current?.getTracks().forEach((track) => {
      track.stop();
    });
    streamRef.current = null;
  }

  useEffect(() => {
    return () => {
      const recorder = recorderRef.current;
      if (recorder && recorder.state === "recording") {
        recorder.stop();
      }
      stopMeter();
      stopStream();
      if (playbackRef.current) {
        URL.revokeObjectURL(playbackRef.current);
      }
    };
  }, []);

  async function startTest() {
    setMicDenied(false);
    setMicState("Microphone: requesting");
    if (!navigator.mediaDevices?.getUserMedia) {
      setMicState("Microphone: unavailable");
      return;
    }
    let stream: MediaStream;
    try {
      stream = await navigator.mediaDevices.getUserMedia({
        audio: { echoCancellation: true },
      });
    } catch {
      setMicState("Microphone: blocked");
      setMicDenied(true);
      return;
    }
    streamRef.current = stream;
    setMicState("Microphone: allowed");

    const Ctor = audioContextCtor();
    if (!Ctor) {
      setMeterNote("Level meter unavailable");
    } else {
      const ctx = new Ctor();
      audioRef.current = ctx;
      const source = ctx.createMediaStreamSource(stream);
      const analyser = ctx.createAnalyser();
      analyser.fftSize = 1024;
      source.connect(analyser);
      const buf = new Uint8Array(analyser.fftSize);
      const tick = () => {
        analyser.getByteTimeDomainData(buf);
        const level = levelFromRms(rmsFromTimeDomain(buf));
        setLevelLabel(level.label);
        setLevelPercent(level.percent);
        setMeterNote(`Level: ${level.label} (${level.percent}%)`);
        rafRef.current = requestAnimationFrame(tick);
      };
      tick();
    }

    if (typeof MediaRecorder === "undefined") {
      setMeterNote((note) => `${note}. Playback unavailable`);
      return;
    }

    const chunks: Blob[] = [];
    const recorder = new MediaRecorder(stream);
    recorderRef.current = recorder;
    recorder.ondataavailable = (event) => {
      if (event.data.size > 0) {
        chunks.push(event.data);
      }
    };
    recorder.onstop = () => {
      setRecording(false);
      stopMeter();
      stopStream();
      const blob = new Blob(chunks, { type: recorder.mimeType || "audio/webm" });
      const url = URL.createObjectURL(blob);
      if (playbackRef.current) {
        URL.revokeObjectURL(playbackRef.current);
      }
      playbackRef.current = url;
      setPlaybackUrl(url);
    };
    recorder.start();
    setRecording(true);
    window.setTimeout(() => {
      if (recorder.state === "recording") {
        recorder.stop();
      }
    }, RECORD_MS);
  }

  return (
    <section className="panel" aria-labelledby="mic-heading">
      <h2 id="mic-heading" className="section-label">
        Microphone
      </h2>
      <p>Use headphones so the coach&apos;s voice is not picked up by the microphone.</p>
      <p>
        <span className="status-label">Status:</span> {micState}
      </p>
      <p>
        <span className="status-label">Meter:</span> {meterNote}
      </p>
      <Reed
        voiceState={recording ? "listening" : "idle"}
        level={recording ? levelPercent / 100 : 0}
      />
      <div className="meter" aria-hidden="true">
        <span style={{ width: `${levelPercent}%` }} data-level={levelLabel} />
      </div>
      {micDenied && (
        <StateView
          variant="empty"
          message="Microphone access was denied."
          actionLabel="Grant mic"
          onAction={() => void startTest()}
        />
      )}
      <p>
        <button type="button" className="btn-primary" onClick={() => void startTest()} disabled={recording}>
          {recording ? "Recording…" : "Record 3 seconds"}
        </button>
      </p>
      <p>
        <a href="/talk/">Continue text-only</a>
      </p>
      {playbackUrl && (
        <p>
          <span className="status-label">Playback:</span>{" "}
          <audio controls src={playbackUrl}>
            Recorded clip
          </audio>
        </p>
      )}
    </section>
  );
}