import { cleanup, fireEvent, render, screen, waitFor } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import {
  advancePracticeRun,
  endPracticeRun,
  getPracticeNext,
  getPracticeRun,
  submitPracticeAttempt,
  submitPracticeAttemptAudio,
} from "@/api/client";
import type { PracticeAttemptResponse, PracticeRunStatus, PracticeStep } from "@/api/types";
import { PracticeScreen } from "@/components/PracticeScreen";

vi.mock("@/api/client", async (importOriginal) => {
  const mod = await importOriginal<typeof import("@/api/client")>();
  return {
    ...mod,
    getPracticeNext: vi.fn(),
    getPracticeRun: vi.fn(),
    submitPracticeAttempt: vi.fn(),
    submitPracticeAttemptAudio: vi.fn(),
    endPracticeRun: vi.fn(),
    advancePracticeRun: vi.fn(),
  };
});

const spokenStep: PracticeStep = {
  kind: "item",
  item_id: 4,
  type: "speak_guided",
  prompt: "Say what you did yesterday.",
  spoken: true,
};

const textStep: PracticeStep = {
  kind: "item",
  item_id: 5,
  type: "text",
  prompt: "Complete the sentence.",
  spoken: false,
};

const errorSpotStep: PracticeStep = {
  kind: "item",
  item_id: 7,
  type: "error_spot",
  prompt: "Find the agreement mistake.",
  spoken: false,
  incorrect_sentence: "He don't like spicy food.",
  instructions: "Type the full corrected sentence.",
};

const mcqStep: PracticeStep = {
  kind: "item",
  item_id: 6,
  type: "choose",
  prompt: "Choose the correct sentence.",
  spoken: false,
  choices: [{ text: "I went yesterday." }, { text: "I go yesterday." }],
};

const statusFixture: PracticeRunStatus = {
  stage: "guided",
  progress: { done: 0, total: 2 },
  card_reviewed: true,
};

const attemptOk: PracticeAttemptResponse = {
  outcome: "ok",
  next: "retry",
  feedback: { kind: "prompt", text: "Thanks." },
};

let workletOnMessage: ((ev: MessageEvent<Float32Array>) => void) | null = null;

type AudioContextCtor = typeof AudioContext;

function installAudioMocks(
  getUserMedia: () => Promise<MediaStream>,
  options?: { sampleRate?: number },
) {
  workletOnMessage = null;

  class FakeWorkletNode {
    port = {
      set onmessage(handler: ((ev: MessageEvent<Float32Array>) => void) | null) {
        workletOnMessage = handler;
      },
      get onmessage() {
        return workletOnMessage;
      },
    };

    connect = vi.fn();
    disconnect = vi.fn();
  }

  class FakeAudioContext {
    sampleRate = options?.sampleRate ?? 48_000;
    destination = {};
    state = "running";
    audioWorklet = {
      addModule: vi.fn().mockResolvedValue(undefined),
    };
    createMediaStreamSource = vi.fn(() => ({ connect: vi.fn(), disconnect: vi.fn() }));
    createGain = vi.fn(() => ({
      gain: { value: 1 },
      connect: vi.fn(),
      disconnect: vi.fn(),
    }));
    close = vi.fn().mockResolvedValue(undefined);
  }

  vi.stubGlobal(
    "AudioWorkletNode",
    vi.fn((_ctx: AudioContext, name: string) => {
      expect(name).toBe("pcm-capture-processor");
      return new FakeWorkletNode();
    }),
  );
  vi.stubGlobal("AudioContext", FakeAudioContext as unknown as AudioContextCtor);

  const stopTrack = vi.fn();
  vi.stubGlobal("navigator", {
    mediaDevices: {
      getUserMedia: vi.fn().mockImplementation(getUserMedia),
    },
  });

  return { stopTrack, FakeAudioContext };
}

async function bootSpokenItem() {
  window.history.replaceState(null, "", "/practice/?run=7");
  render(<PracticeScreen />);
  await screen.findByText("Say what you did yesterday.");
}

describe("PracticeScreen", () => {
  beforeEach(() => {
    vi.mocked(getPracticeNext).mockResolvedValue(spokenStep);
    vi.mocked(getPracticeRun).mockResolvedValue(statusFixture);
    vi.mocked(submitPracticeAttempt).mockResolvedValue(attemptOk);
    vi.mocked(submitPracticeAttemptAudio).mockResolvedValue(attemptOk);
    vi.mocked(endPracticeRun).mockResolvedValue({ stage: "abandoned" });
    vi.mocked(advancePracticeRun).mockResolvedValue({ kind: "teach", sections: {} });
  });

  afterEach(() => {
    cleanup();
    vi.restoreAllMocks();
    window.history.replaceState(null, "", "/");
  });

  it("shows Record and headphones on a spoken item", async () => {
    await bootSpokenItem();
    expect(screen.getByRole("button", { name: "Record" })).toBeInTheDocument();
    expect(
      screen.getByText("Use headphones so the coach's voice is not picked up by the microphone."),
    ).toBeInTheDocument();
  });

  it("does not show Record on a plain text item", async () => {
    vi.mocked(getPracticeNext).mockResolvedValue(textStep);
    window.history.replaceState(null, "", "/practice/?run=8");
    render(<PracticeScreen />);
    await screen.findByText("Complete the sentence.");
    expect(screen.queryByRole("button", { name: "Record" })).not.toBeInTheDocument();
    expect(
      screen.queryByText("Use headphones so the coach's voice is not picked up by the microphone."),
    ).not.toBeInTheDocument();
  });

  it("calls getUserMedia with echo cancellation when Record is clicked", async () => {
    const stopTrack = vi.fn();
    const stream = { getTracks: () => [{ stop: stopTrack }] } as unknown as MediaStream;
    installAudioMocks(async () => stream);

    await bootSpokenItem();
    fireEvent.click(screen.getByRole("button", { name: "Record" }));

    await waitFor(() => {
      expect(navigator.mediaDevices.getUserMedia).toHaveBeenCalledWith({
        audio: { echoCancellation: true, channelCount: 1 },
      });
    });
    expect(workletOnMessage).toBeTypeOf("function");

    const chunk = new Float32Array(960);
    chunk.fill(0.25);
    workletOnMessage!({ data: chunk } as MessageEvent<Float32Array>);
  });

  it("submits audio WAV after Stop and does not call submitPracticeAttempt", async () => {
    const stopTrack = vi.fn();
    const stream = { getTracks: () => [{ stop: stopTrack }] } as unknown as MediaStream;
    installAudioMocks(async () => stream);

    await bootSpokenItem();
    fireEvent.click(screen.getByRole("button", { name: "Record" }));
    await waitFor(() => expect(workletOnMessage).toBeTypeOf("function"));

    const chunk = new Float32Array(960);
    chunk.fill(0.25);
    workletOnMessage!({ data: chunk } as MessageEvent<Float32Array>);

    fireEvent.click(screen.getByRole("button", { name: "Stop" }));
    fireEvent.click(screen.getByRole("button", { name: "Submit" }));

    await waitFor(() => expect(submitPracticeAttemptAudio).toHaveBeenCalled());
    const [, , blob, filename] = vi.mocked(submitPracticeAttemptAudio).mock.calls[0]!;
    expect(blob).toBeInstanceOf(Blob);
    expect(blob.type).toBe("audio/wav");
    expect(filename).toBe("practice.wav");
    expect(submitPracticeAttempt).not.toHaveBeenCalled();
  });

  it("shows mic errors and does not POST when getUserMedia is rejected", async () => {
    installAudioMocks(async () => {
      throw new Error("Permission denied");
    });

    await bootSpokenItem();
    fireEvent.click(screen.getByRole("button", { name: "Record" }));
    expect(await screen.findByText("Permission denied")).toBeInTheDocument();

    fireEvent.click(screen.getByRole("button", { name: "Submit" }));
    expect(submitPracticeAttempt).not.toHaveBeenCalled();
    expect(submitPracticeAttemptAudio).not.toHaveBeenCalled();
  });

  it("does not POST after an empty capture", async () => {
    const stopTrack = vi.fn();
    const stream = { getTracks: () => [{ stop: stopTrack }] } as unknown as MediaStream;
    installAudioMocks(async () => stream);

    await bootSpokenItem();
    fireEvent.click(screen.getByRole("button", { name: "Record" }));
    await waitFor(() => expect(workletOnMessage).toBeTypeOf("function"));
    fireEvent.click(screen.getByRole("button", { name: "Stop" }));
    fireEvent.click(screen.getByRole("button", { name: "Submit" }));

    expect(submitPracticeAttempt).not.toHaveBeenCalled();
    expect(submitPracticeAttemptAudio).not.toHaveBeenCalled();
  });

  it("auto-stops at the 30 s sample cap and releases the mic", async () => {
    const stopTrack = vi.fn();
    const stream = { getTracks: () => [{ stop: stopTrack }] } as unknown as MediaStream;
    installAudioMocks(async () => stream, { sampleRate: 16_000 });

    await bootSpokenItem();
    fireEvent.click(screen.getByRole("button", { name: "Record" }));
    await waitFor(() => expect(workletOnMessage).toBeTypeOf("function"));

    const chunk = new Float32Array(480_000);
    chunk.fill(0.2);
    const handler = workletOnMessage!;
    handler({ data: chunk } as MessageEvent<Float32Array>);

    await waitFor(() => expect(stopTrack).toHaveBeenCalled());
    expect(stopTrack).toHaveBeenCalledTimes(1);
    expect(await screen.findByText("Recording ready")).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Record" })).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "Stop" })).not.toBeInTheDocument();

    handler({ data: new Float32Array(320) } as MessageEvent<Float32Array>);
    expect(stopTrack).toHaveBeenCalledTimes(1);
    fireEvent.click(screen.getByRole("button", { name: "Submit" }));
    await waitFor(() => expect(submitPracticeAttemptAudio).toHaveBeenCalled());
    expect(submitPracticeAttemptAudio).toHaveBeenCalledTimes(1);
  });

  it("Leave practice ends the run", async () => {
    await bootSpokenItem();
    fireEvent.click(screen.getByRole("button", { name: "Leave practice" }));
    await waitFor(() => expect(endPracticeRun).toHaveBeenCalledWith(7));
  });

  it("hides Previous on teach when can_go_back is absent", async () => {
    vi.mocked(getPracticeNext).mockResolvedValue({ kind: "teach", sections: {} });
    vi.mocked(getPracticeRun).mockResolvedValue({ ...statusFixture, stage: "teach" });
    window.history.replaceState(null, "", "/practice/?run=12");
    render(<PracticeScreen />);
    await screen.findByText("Teach");
    expect(screen.queryByRole("button", { name: "Previous" })).not.toBeInTheDocument();
  });

  it("shows Previous on teach when can_go_back", async () => {
    vi.mocked(getPracticeNext).mockResolvedValue({ kind: "teach", sections: {} });
    vi.mocked(getPracticeRun).mockResolvedValue({ ...statusFixture, stage: "teach", can_go_back: true });
    window.history.replaceState(null, "", "/practice/?run=11");
    render(<PracticeScreen />);
    await screen.findByRole("button", { name: "Previous" });
    fireEvent.click(screen.getByRole("button", { name: "Previous" }));
    await waitFor(() => expect(advancePracticeRun).toHaveBeenCalledWith(11, "back"));
  });

  it("submits a typed answer on a non-spoken text item", async () => {
    vi.mocked(getPracticeNext).mockResolvedValue(textStep);
    window.history.replaceState(null, "", "/practice/?run=10");
    render(<PracticeScreen />);
    await screen.findByText("Complete the sentence.");

    fireEvent.change(screen.getByLabelText("Your answer"), { target: { value: "  hello  " } });
    fireEvent.click(screen.getByRole("button", { name: "Submit" }));

    await waitFor(() => expect(submitPracticeAttempt).toHaveBeenCalledWith(10, 5, "hello"));
    expect(submitPracticeAttemptAudio).not.toHaveBeenCalled();
  });

  it("error-spot item shows incorrect sentence and instructions", async () => {
    vi.mocked(getPracticeNext).mockResolvedValue(errorSpotStep);
    window.history.replaceState(null, "", "/practice/?run=15");
    render(<PracticeScreen />);
    await screen.findByText("Find the agreement mistake.");
    expect(screen.getByText("Fix this sentence")).toBeInTheDocument();
    expect(screen.getByText("He don't like spicy food.")).toBeInTheDocument();
    expect(screen.getByText("Type the full corrected sentence.")).toBeInTheDocument();
    expect(screen.queryByText(/Yesterday needs past went/i)).not.toBeInTheDocument();
  });

  it("MCQ Continue posts the selected choice", async () => {
    vi.mocked(getPracticeNext).mockResolvedValue(mcqStep);
    window.history.replaceState(null, "", "/practice/?run=13");
    render(<PracticeScreen />);
    await screen.findByText("Choose the correct sentence.");

    fireEvent.click(screen.getByLabelText("I went yesterday."));
    fireEvent.click(screen.getByRole("button", { name: "Continue" }));

    await waitFor(() =>
      expect(submitPracticeAttempt).toHaveBeenCalledWith(13, 6, "I went yesterday."),
    );
    expect(submitPracticeAttemptAudio).not.toHaveBeenCalled();
    expect(screen.queryByText(/Choose an answer/i)).not.toBeInTheDocument();
  });

  it("does not render feedback chrome when feedback text is empty", async () => {
    vi.mocked(getPracticeNext).mockResolvedValue(textStep);
    vi.mocked(submitPracticeAttempt).mockResolvedValue({
      outcome: "retry",
      next: "retry",
      feedback: { kind: "hint", text: "" },
    });
    window.history.replaceState(null, "", "/practice/?run=11");
    render(<PracticeScreen />);
    await screen.findByText("Complete the sentence.");

    fireEvent.change(screen.getByLabelText("Your answer"), { target: { value: "wrong" } });
    fireEvent.click(screen.getByRole("button", { name: "Submit" }));

    await waitFor(() => expect(submitPracticeAttempt).toHaveBeenCalled());
    expect(screen.queryByText(/Feedback:/i)).not.toBeInTheDocument();
  });

  it("MCQ Continue with no selection shows error and does not POST", async () => {
    vi.mocked(getPracticeNext).mockResolvedValue(mcqStep);
    window.history.replaceState(null, "", "/practice/?run=14");
    render(<PracticeScreen />);
    await screen.findByText("Choose the correct sentence.");

    fireEvent.click(screen.getByRole("button", { name: "Continue" }));

    expect(await screen.findByText(/Choose an answer before continuing/i)).toBeInTheDocument();
    expect(submitPracticeAttempt).not.toHaveBeenCalled();
    expect(submitPracticeAttemptAudio).not.toHaveBeenCalled();
  });
});