import { describe, expect, it } from "vitest";

import { pcm16ToWav } from "@/audio/wav";

function readWavHeader(blob: Blob): Promise<DataView> {
  return new Promise((resolve, reject) => {
    const reader = new FileReader();
    reader.onload = () => resolve(new DataView(reader.result as ArrayBuffer));
    reader.onerror = () => reject(reader.error ?? new Error("read failed"));
    reader.readAsArrayBuffer(blob);
  });
}

describe("pcm16ToWav", () => {
  it("writes a 16 kHz mono 16-bit PCM WAV header and data", async () => {
    const samples = new Int16Array([0, 16_384, -16_384, 32_767]);
    const blob = pcm16ToWav(samples);
    expect(blob.type).toBe("audio/wav");

    const view = await readWavHeader(blob);
    expect(view.byteLength).toBe(44 + samples.length * 2);

    const riff = String.fromCharCode(
      view.getUint8(0),
      view.getUint8(1),
      view.getUint8(2),
      view.getUint8(3),
    );
    expect(riff).toBe("RIFF");
    expect(view.getUint32(4, true)).toBe(36 + samples.length * 2);

    const wave = String.fromCharCode(
      view.getUint8(8),
      view.getUint8(9),
      view.getUint8(10),
      view.getUint8(11),
    );
    expect(wave).toBe("WAVE");

    expect(view.getUint16(22, true)).toBe(1);
    expect(view.getUint32(24, true)).toBe(16_000);
    expect(view.getUint16(34, true)).toBe(16);

    const dataTag = String.fromCharCode(
      view.getUint8(36),
      view.getUint8(37),
      view.getUint8(38),
      view.getUint8(39),
    );
    expect(dataTag).toBe("data");
    expect(view.getUint32(40, true)).toBe(samples.length * 2);

    const pcm = new Int16Array(view.buffer, 44);
    expect(pcm[0]).toBe(0);
    expect(pcm[1]).toBe(16_384);
    expect(pcm[2]).toBe(-16_384);
    expect(pcm[3]).toBe(32_767);
  });

  it("handles an empty sample buffer", async () => {
    const blob = pcm16ToWav(new Int16Array(0));
    const view = await readWavHeader(blob);
    expect(view.byteLength).toBe(44);
    expect(view.getUint32(40, true)).toBe(0);
  });
});
