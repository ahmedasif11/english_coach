import { afterEach, describe, expect, it } from "vitest";

import {
  FRAME_BYTES,
  float32ToPcm16Frames,
  isUplinkGateOpen,
  resetPcmCarry,
  resetPcmCarryForTests,
  type VoiceState,
} from "@/audio/pcm";

afterEach(() => {
  resetPcmCarryForTests();
});

describe("float32ToPcm16Frames", () => {
  it("resamples 48 kHz to 16 kHz and emits 640-byte frames", () => {
    const inputRate = 48_000;
    const durationSec = 0.04;
    const sampleCount = Math.round(inputRate * durationSec);
    const buffer = new Float32Array(sampleCount);
    for (let i = 0; i < sampleCount; i += 1) {
      buffer[i] = 0.25;
    }

    const frames = float32ToPcm16Frames(buffer, inputRate);
    expect(frames.length).toBeGreaterThanOrEqual(1);
    for (const frame of frames) {
      expect(frame.byteLength).toBe(FRAME_BYTES);
    }
    const first = new Int16Array(frames[0]!);
    expect(first[0]).toBe(Math.round(0.25 * 32_767));
  });

  it("produces one 640-byte frame from 20 ms at 16 kHz", () => {
    const buffer = new Float32Array(320);
    buffer.fill(0.5);
    const frames = float32ToPcm16Frames(buffer, 16_000);
    expect(frames).toHaveLength(1);
    expect(frames[0]!.byteLength).toBe(FRAME_BYTES);
  });
});

describe("isUplinkGateOpen", () => {
  const listening: VoiceState = "listening";
  const thinking: VoiceState = "thinking";
  const speaking: VoiceState = "speaking";

  it("stays closed while audio is queued", () => {
    expect(isUplinkGateOpen(1, listening)).toBe(false);
    expect(isUplinkGateOpen(3, listening)).toBe(false);
  });

  it("stays closed while state is thinking or speaking", () => {
    expect(isUplinkGateOpen(0, thinking)).toBe(false);
    expect(isUplinkGateOpen(0, speaking)).toBe(false);
  });

  it("opens only when the queue is empty and state is listening", () => {
    expect(isUplinkGateOpen(0, listening)).toBe(true);
  });

  it("stays closed for transcribing and idle", () => {
    expect(isUplinkGateOpen(0, "transcribing")).toBe(false);
    expect(isUplinkGateOpen(0, "idle")).toBe(false);
  });
});

describe("resetPcmCarry", () => {
  it("drops leftover samples between session starts", () => {
    float32ToPcm16Frames(new Float32Array(100), 16_000);
    resetPcmCarry();
    const frames = float32ToPcm16Frames(new Float32Array(320), 16_000);
    expect(frames).toHaveLength(1);
  });
});
