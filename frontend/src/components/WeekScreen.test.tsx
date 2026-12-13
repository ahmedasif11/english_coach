import { render, screen, waitFor } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";

import { getWeeklySummary } from "@/api/client";
import { WeekScreen } from "@/components/WeekScreen";

vi.mock("@/api/client", () => ({
  ApiError: class ApiError extends Error {},
  getWeeklySummary: vi.fn(),
}));

describe("WeekScreen", () => {
  it("renders facts and prose from the API", async () => {
    vi.mocked(getWeeklySummary).mockResolvedValue({
      week_start: "2026-01-05",
      facts: {
        minutes: 12,
        sessions: 2,
        words: 200,
        grammar_state_changes: [],
        lexicon_kept: { count: 1, lemmas: ["mitigate"] },
        lexicon_established: { count: 0, lemmas: [] },
        top_grammar_category: null,
        next_focus: null,
      },
      prose: "You spoke on two days this week.",
      prose_source: "template",
    });

    render(<WeekScreen />);

    await waitFor(() => {
      expect(screen.getByText(/You spoke on two days/)).toBeInTheDocument();
    });
    expect(screen.getByText(/Sessions: 2/)).toBeInTheDocument();
  });
});