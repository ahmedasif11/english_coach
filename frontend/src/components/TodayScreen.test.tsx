import { render, screen } from "@testing-library/react";
import { beforeEach, describe, expect, it, vi } from "vitest";

import { getPlanToday } from "@/api/client";
import type { TodayPlanResponse } from "@/api/types";
import { TodayScreen } from "@/components/TodayScreen";

vi.mock("@/api/client", async (importOriginal) => {
  const mod = await importOriginal<typeof import("@/api/client")>();
  return {
    ...mod,
    getPlanToday: vi.fn(),
    acceptPlanItem: vi.fn(),
    skipPlanItem: vi.fn(),
  };
});

const planFixture: TodayPlanResponse = {
  plan_date: "2026-12-10",
  items: [
    {
      id: 3,
      activity: "practice",
      concept_id: "gram.noun.articles",
      title: "Articles",
      est_min: 10,
      status: "open",
      reason: {
        text: "You missed small words before nouns on 2026-12-09.",
        observation_id: 7,
        quote: "I went to store.",
        date: "2026-12-09",
      },
    },
  ],
};

describe("TodayScreen", () => {
  beforeEach(() => {
    vi.mocked(getPlanToday).mockResolvedValue(planFixture);
  });

  it("renders one cited reason per item", async () => {
    render(<TodayScreen />);
    expect(await screen.findByText(/You missed small words before nouns/)).toBeInTheDocument();
    expect(screen.getByText(/Reason:/)).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Accept" })).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Skip" })).toBeInTheDocument();
  });
});