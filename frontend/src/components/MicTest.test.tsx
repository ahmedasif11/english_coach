import { fireEvent, render, screen } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";

import { MicTest } from "@/components/MicTest";

function setMediaDevices(value: MediaDevices | undefined) {
  Object.defineProperty(navigator, "mediaDevices", {
    configurable: true,
    value,
  });
}

describe("MicTest", () => {
  afterEach(() => {
    vi.unstubAllGlobals();
    setMediaDevices(undefined);
  });

  it("reports when the browser has no microphone API", () => {
    setMediaDevices(undefined);
    render(<MicTest />);
    fireEvent.click(screen.getByRole("button", { name: "Record 3 seconds" }));
    expect(screen.getByText(/Microphone: unavailable/)).toBeInTheDocument();
  });

  it("shows allowed after getUserMedia succeeds", async () => {
    const stop = vi.fn();
    const getUserMedia = vi.fn().mockResolvedValue({
      getTracks: () => [{ stop }],
    });
    setMediaDevices({ getUserMedia } as unknown as MediaDevices);
    vi.stubGlobal("MediaRecorder", undefined);
    vi.stubGlobal("AudioContext", undefined);

    render(<MicTest />);
    fireEvent.click(screen.getByRole("button", { name: "Record 3 seconds" }));

    expect(await screen.findByText(/Microphone: allowed/)).toBeInTheDocument();
    expect(screen.getByText(/Level meter unavailable/)).toBeInTheDocument();
    expect(getUserMedia).toHaveBeenCalledWith({ audio: { echoCancellation: true } });
  });
});
