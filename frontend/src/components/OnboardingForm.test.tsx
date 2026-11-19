import { fireEvent, render, screen } from "@testing-library/react";
import { beforeEach, describe, expect, it, vi } from "vitest";

import { getProfile, putProfile } from "@/api/client";
import type { ProfileResponse } from "@/api/types";
import { OnboardingForm } from "@/components/OnboardingForm";

vi.mock("@/api/client", () => ({
  getProfile: vi.fn(),
  putProfile: vi.fn(),
  ApiError: class ApiError extends Error {
    readonly code: string;
    readonly status: number;
    readonly retryable: boolean;
    constructor(status: number, code: string, message: string, retryable: boolean) {
      super(message);
      this.status = status;
      this.code = code;
      this.retryable = retryable;
    }
  },
}));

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

describe("OnboardingForm", () => {
  beforeEach(() => {
    vi.mocked(getProfile).mockReset();
    vi.mocked(putProfile).mockReset();
  });

  it("refuses to save without a goal", async () => {
    vi.mocked(getProfile).mockResolvedValue(emptyProfile);
    render(<OnboardingForm />);
    expect(await screen.findByText(/ready to edit/)).toBeInTheDocument();

    fireEvent.change(screen.getByLabelText(/Native language/), { target: { value: "Urdu" } });
    fireEvent.submit(screen.getByRole("button", { name: "Save profile" }).closest("form")!);

    expect(screen.getByText(/L1 and goal are required/)).toBeInTheDocument();
    expect(putProfile).not.toHaveBeenCalled();
  });

  it("saves L1 and goal and skips blank optional fields", async () => {
    vi.mocked(getProfile).mockResolvedValue(emptyProfile);
    vi.mocked(putProfile).mockResolvedValue({
      ...emptyProfile,
      l1: "Urdu",
      goals: ["Speak clearly"],
    });
    render(<OnboardingForm />);
    await screen.findByText(/ready to edit/);

    fireEvent.change(screen.getByLabelText(/Native language/), { target: { value: "Urdu" } });
    fireEvent.change(screen.getByLabelText(/Main goal/), { target: { value: "Speak clearly" } });
    fireEvent.submit(screen.getByRole("button", { name: "Save profile" }).closest("form")!);

    expect(await screen.findByText(/Profile: saved/)).toBeInTheDocument();
    expect(putProfile).toHaveBeenCalledWith({ l1: "Urdu", goals: ["Speak clearly"] });
  });
});
