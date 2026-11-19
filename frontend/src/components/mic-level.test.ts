import { describe, expect, it } from "vitest";

import { levelFromRms, rmsFromTimeDomain } from "@/components/mic-level";

describe("mic level", () => {
  it("treats a flat midpoint buffer as silent", () => {
    const samples = new Uint8Array(8).fill(128);
    expect(rmsFromTimeDomain(samples)).toBe(0);
    expect(levelFromRms(0).label).toBe("silent");
  });

  it("labels louder RMS as speaking and loud", () => {
    expect(levelFromRms(0.02).label).toBe("quiet");
    expect(levelFromRms(0.08).label).toBe("speaking");
    expect(levelFromRms(0.4)).toEqual({ label: "loud", percent: 40 });
  });
});
