export const TARGET_SAMPLE_RATE = 16_000;
export const FRAME_SAMPLES = 320;
export const FRAME_BYTES = FRAME_SAMPLES * 2;

export type VoiceState = "listening" | "transcribing" | "thinking" | "speaking" | "idle";

export function isUplinkGateOpen(playbackQueueLength: number, serverState: VoiceState): boolean {
  if (playbackQueueLength > 0) {
    return false;
  }
  if (serverState === "thinking" || serverState === "speaking") {
    return false;
  }
  return serverState === "listening";
}

export function float32ToPcm16Samples(chunk: Float32Array, inputSampleRate: number): Int16Array {
  return resampleFloat32To16k(chunk, inputSampleRate);
}

function resampleFloat32To16k(input: Float32Array, inputSampleRate: number): Int16Array {
  if (inputSampleRate === TARGET_SAMPLE_RATE) {
    const out = new Int16Array(input.length);
    for (let i = 0; i < input.length; i += 1) {
      const clamped = Math.max(-1, Math.min(1, input[i]!));
      out[i] = Math.round(clamped * 32_767);
    }
    return out;
  }
  const ratio = inputSampleRate / TARGET_SAMPLE_RATE;
  const outLength = Math.floor(input.length / ratio);
  const out = new Int16Array(outLength);
  for (let i = 0; i < outLength; i += 1) {
    const src = i * ratio;
    const idx = Math.floor(src);
    const frac = src - idx;
    const s0 = input[idx] ?? 0;
    const s1 = input[Math.min(idx + 1, input.length - 1)] ?? s0;
    const sample = s0 + (s1 - s0) * frac;
    const clamped = Math.max(-1, Math.min(1, sample));
    out[i] = Math.round(clamped * 32_767);
  }
  return out;
}

let pcmCarry = new Int16Array(0);

export function resetPcmCarry(): void {
  pcmCarry = new Int16Array(0);
}

export function resetPcmCarryForTests(): void {
  resetPcmCarry();
}

export function float32ToPcm16Frames(
  chunk: Float32Array,
  inputSampleRate: number,
): ArrayBuffer[] {
  const fresh = resampleFloat32To16k(chunk, inputSampleRate);
  const combined = new Int16Array(pcmCarry.length + fresh.length);
  combined.set(pcmCarry, 0);
  combined.set(fresh, pcmCarry.length);

  const frames: ArrayBuffer[] = [];
  let offset = 0;
  while (offset + FRAME_SAMPLES <= combined.length) {
    const slice = combined.subarray(offset, offset + FRAME_SAMPLES);
    const buf = new ArrayBuffer(FRAME_BYTES);
    new Int16Array(buf).set(slice);
    frames.push(buf);
    offset += FRAME_SAMPLES;
  }
  pcmCarry = combined.subarray(offset);
  return frames;
}
