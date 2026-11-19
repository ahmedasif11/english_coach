import { render, screen } from "@testing-library/react";
import { beforeEach, describe, expect, it, vi } from "vitest";

import { listSessions } from "@/api/client";
import { HistoryScreen } from "@/components/HistoryScreen";

vi.mock("@/api/client", () => ({
  listSessions: vi.fn(),
  ApiError: class ApiError extends Error {
    readonly status: number;
    readonly code: string;
    readonly retryable: boolean;
    constructor(status: number, code: string, message: string, retryable = false) {
      super(message);
      this.status = status;
      this.code = code;
      this.retryable = retryable;
    }
  },
}));

describe("HistoryScreen", () => {
  beforeEach(() => {
    vi.mocked(listSessions).mockReset();
  });

  it("renders two session links", async () => {
    vi.mocked(listSessions).mockResolvedValue({
      sessions: [
        {
          id: 1,
          mode: "conversation",
          scenario: null,
          concept_id: null,
          started_at: "2025-01-01T10:00:00Z",
          ended_at: null,
          status: "analyzed",
        },
        {
          id: 2,
          mode: "baseline",
          scenario: null,
          concept_id: null,
          started_at: "2025-01-02T10:00:00Z",
          ended_at: null,
          status: "analyzing",
        },
      ],
      limit: 50,
      offset: 0,
    });

    render(<HistoryScreen />);

    const link1 = await screen.findByRole("link", { name: /Session 1/ });
    expect(link1).toHaveAttribute("href", "/review/?session=1");
    const link2 = screen.getByRole("link", { name: /Session 2/ });
    expect(link2).toHaveAttribute("href", "/review/?session=2");
  });

  it("shows empty state", async () => {
    vi.mocked(listSessions).mockResolvedValue({ sessions: [], limit: 50, offset: 0 });
    render(<HistoryScreen />);
    expect(await screen.findByText("No sessions yet.")).toBeInTheDocument();
  });
});