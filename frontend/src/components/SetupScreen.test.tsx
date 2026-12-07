import { render, screen } from "@testing-library/react";
import { beforeEach, describe, expect, it, vi } from "vitest";

import { getHealth, getProfile } from "@/api/client";
import type { HealthResponse, ProfileResponse } from "@/api/types";
import { SetupScreen } from "@/components/SetupScreen";

vi.mock("@/api/client", () => ({
  getHealth: vi.fn(),
  getProfile: vi.fn(),
  ApiError: class ApiError extends Error {
    code = "X";
    status = 0;
    retryable = false;
  },
}));

const healthOk: HealthResponse = {
  status: "ok",
  profile: "local-offline",
  providers: { conversation_llm: "ollama" },
  version: "0.1.0",
  models: {
    roles: {
      asr_a: { loaded: false, refcount: 0, est_rss_mb: 400, last_used: 0 },
      tts_coach: { loaded: true, refcount: 1, est_rss_mb: 200, last_used: 1 },
    },
  },
  jobs: { queued: 2, running: null },
};

const emptyProfile: ProfileResponse = {
  display_name: null,
  l1: null,
  target_accent: null,
  goals: [],
  interests: [],
  self_level: null,
  level_estimate: null,
  available_min_per_day: null,
  settings: {},
  updated_at: null,
};

describe("SetupScreen", () => {
  beforeEach(() => {
    vi.mocked(getHealth).mockReset();
    vi.mocked(getProfile).mockReset();
  });

  it("shows Start conversation when profile is ready", async () => {
    vi.mocked(getHealth).mockResolvedValue(healthOk);
    vi.mocked(getProfile).mockResolvedValue({
      ...emptyProfile,
      l1: "Urdu",
      goals: ["Speak clearly"],
    });

    render(<SetupScreen />);

    expect(await screen.findByRole("link", { name: "Start conversation" })).toHaveAttribute(
      "href",
      "/talk/",
    );
  });

  it("includes a History link", async () => {
    vi.mocked(getHealth).mockResolvedValue(healthOk);
    vi.mocked(getProfile).mockResolvedValue(emptyProfile);
    render(<SetupScreen />);
    expect(await screen.findByRole("link", { name: "History" })).toHaveAttribute("href", "/history/");
  });

  it("includes a Settings link", async () => {
    vi.mocked(getHealth).mockResolvedValue(healthOk);
    vi.mocked(getProfile).mockResolvedValue(emptyProfile);
    render(<SetupScreen />);
    expect(await screen.findByRole("link", { name: "Settings" })).toHaveAttribute("href", "/settings/");
  });

  it("shows the offline badge, model roles, and a profile link", async () => {
    vi.mocked(getHealth).mockResolvedValue(healthOk);
    vi.mocked(getProfile).mockResolvedValue(emptyProfile);

    render(<SetupScreen />);

    expect(await screen.findByText(/Offline ready/)).toBeInTheDocument();
    expect(screen.getByText(/Speech recognition \(live\): registered, not loaded/)).toBeInTheDocument();
    expect(screen.getByText(/Coach voice: loaded/)).toBeInTheDocument();
    expect(screen.getByText(/Jobs queued: 2/)).toBeInTheDocument();
    expect(screen.getByRole("link", { name: "Continue to profile" })).toHaveAttribute(
      "href",
      "/onboarding/",
    );
    expect(screen.getByRole("button", { name: "Record 3 seconds" })).toBeInTheDocument();
  });
});
