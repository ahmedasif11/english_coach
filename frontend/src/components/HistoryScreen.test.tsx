import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { beforeEach, describe, expect, it, vi } from "vitest";

import { endSession, listSessions } from "@/api/client";
import { HistoryScreen } from "@/components/HistoryScreen";

vi.mock("@/api/client", () => ({
  listSessions: vi.fn(),
  endSession: vi.fn(),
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
    vi.mocked(endSession).mockReset();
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

  it("shows End session only for active sessions and ends on click", async () => {
    vi.mocked(listSessions).mockResolvedValue({
      sessions: [
        {
          id: 1,
          mode: "conversation",
          scenario: null,
          concept_id: null,
          started_at: null,
          ended_at: null,
          status: "active",
        },
        {
          id: 2,
          mode: "conversation",
          scenario: null,
          concept_id: null,
          started_at: null,
          ended_at: null,
          status: "analyzed",
        },
      ],
      limit: 50,
      offset: 0,
    });
    vi.mocked(endSession).mockResolvedValue({ session_id: 1, status: "analyzing", job_id: 3 });

    render(<HistoryScreen />);
    await screen.findByRole("link", { name: /Session 1/ });

    expect(screen.getByRole("link", { name: "Continue" })).toHaveAttribute("href", "/talk/?session=1");
    expect(screen.getByRole("button", { name: "End session" })).toBeInTheDocument();
    expect(screen.queryByRole("link", { name: /Session 2/ })).toBeInTheDocument();
    const buttons = screen.getAllByRole("button", { name: "End session" });
    expect(buttons).toHaveLength(1);

    fireEvent.click(screen.getByRole("button", { name: "End session" }));
    await waitFor(() => expect(endSession).toHaveBeenCalledWith(1));
    await waitFor(() => expect(screen.queryByRole("button", { name: "End session" })).toBeNull());
    expect(screen.getByRole("link", { name: /analyzing/ })).toBeInTheDocument();
  });
});