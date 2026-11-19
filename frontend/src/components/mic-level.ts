export type LevelLabel = "silent" | "quiet" | "speaking" | "loud";

export function rmsFromTimeDomain(samples: Uint8Array): number {
  if (samples.length === 0) {
    return 0;
  }
  let sum = 0;
  for (const sample of samples) {
    const centered = (sample - 128) / 128;
    sum += centered * centered;
  }
  return Math.sqrt(sum / samples.length);
}

export function levelFromRms(rms: number): { label: LevelLabel; percent: number } {
  const clamped = Math.min(1, Math.max(0, rms));
  const percent = Math.round(clamped * 100);
  let label: LevelLabel = "silent";
  if (clamped >= 0.2) {
    label = "loud";
  } else if (clamped >= 0.05) {
    label = "speaking";
  } else if (clamped >= 0.01) {
    label = "quiet";
  }
  return { label, percent };
}
