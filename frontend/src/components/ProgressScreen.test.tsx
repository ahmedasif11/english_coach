import { render, screen } from "@testing-library/react";
import { beforeEach, describe, expect, it, vi } from "vitest";

import { getLearnerMastery, getLearnerMetrics } from "@/api/client";
import { ProgressScreen } from "@/components/ProgressScreen";

vi.mock("@/api/client", async (importOriginal) => {
  const mod = await importOriginal<typeof import("@/api/client")>();
  return {
    ...mod,
    getLearnerMastery: vi.fn(),
    getLearnerMetrics: vi.fn(),
  };
});

describe("ProgressScreen", () => {
  beforeEach(() => {
    vi.mocked(getLearnerMastery).mockResolvedValue([
      {
        concept_id: "gram.noun.articles",
        title: "Articles",
        state: "unassessed",
        regressed: false,
        card_reviewed: false,
      },
    ]);
    vi.mocked(getLearnerMetrics).mockResolvedValue({
      practice_minutes: 0,
      sessions: [],
    });
  });

  it("renders the four mastery state names", async () => {
    render(<ProgressScreen />);
    expect(await screen.findByText("Unassessed")).toBeInTheDocument();
    expect(screen.getByText("Needs practice")).toBeInTheDocument();
    expect(screen.getByText("Improving")).toBeInTheDocument();
    expect(screen.getByText("Mastered")).toBeInTheDocument();
  });
});