import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import {
  ApiError,
  disputeObservation,
  endSession,
  fetchReview,
  getJob,
  keepLexiconItem,
  skipLexiconItem,
} from "@/api/client";
import type { ReviewResponse } from "@/api/types";
import { ReviewScreen } from "@/components/ReviewScreen";

vi.mock("@/api/client", async (importOriginal) => {
  const mod = await importOriginal<typeof import("@/api/client")>();
  return {
    ...mod,
    fetchReview: vi.fn(),
    getJob: vi.fn(),
    endSession: vi.fn(),
    disputeObservation: vi.fn(),
    keepLexiconItem: vi.fn(),
    skipLexiconItem: vi.fn(),
  };
});

const reviewFixture: ReviewResponse = {
  session_id: 1,
  status: "analyzed",
  generated_at: "2025-01-01T00:00:00Z",
  content: {
    version: "review.v1",
    session: { duration_ms: 120_000, words: 80 },
    summary: { text: "Good effort today.", source: "template" },
    focus: [
      {
        label: "Articles",
        count: 2,
        why: "Missing small words before nouns.",
        examples: [
          {
            observation_id: 42,
            turn_id: 9,
            sentence: "I went to store.",
            corrected: "I went to the store.",
            audio: false,
          },
        ],
      },
    ],
    positives: [{ text: "You kept the conversation going." }],
    fluency: {
      this: { speech_rate_wpm: 110 },
      baseline: { speech_rate_wpm: null },
      baseline_sessions: 0,
    },
    vocab: { new_words: [{ word: "groceries" }] },
    notices: [],
  },
};

function setSearch(query: string) {
  Object.defineProperty(window, "location", {
    writable: true,
    value: { ...window.location, search: query },
  });
}

describe("ReviewScreen", () => {
  beforeEach(() => {
    vi.useFakeTimers({ shouldAdvanceTime: true });
    setSearch("?session=1");
    vi.mocked(fetchReview).mockResolvedValue({ state: "ready", review: reviewFixture });
    vi.mocked(getJob).mockResolvedValue({
      id: 5,
      type: "analyze_session",
      status: "done",
      attempts: 1,
      error: null,
      payload: {},
      created_at: null,
      started_at: null,
      finished_at: null,
    });
  });

  afterEach(() => {
    vi.useRealTimers();
    vi.resetAllMocks();
  });

  it("renders summary, focus why, positive, vocab, and fluency dash", async () => {
    render(<ReviewScreen />);
    expect(await screen.findByText(/Good effort today/)).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "Play" })).toBeNull();
    expect(screen.getByText(/\(template\)/)).toBeInTheDocument();
    expect(screen.getByText(/Missing small words before nouns/)).toBeInTheDocument();
    expect(screen.getByText(/You kept the conversation going/)).toBeInTheDocument();
    expect(screen.getByText("groceries")).toBeInTheDocument();
    expect(screen.getAllByText("—").length).toBeGreaterThan(0);
  });

  it("hides Practise this when practise is null", async () => {
    render(<ReviewScreen />);
    await screen.findByText(/Good effort today/);
    expect(screen.queryByRole("link", { name: "Practise this" })).toBeNull();
  });

  it("calls keepLexiconItem from word candidates", async () => {
    const withLexicon: ReviewResponse = {
      ...reviewFixture,
      content: {
        ...reviewFixture.content,
        lexicon_candidates: [
          { id: 7, lemma: "mitigate", source: "above_level", cefr_band: "B2", zipf: 3.5 },
        ],
      },
    };
    vi.mocked(fetchReview).mockResolvedValue({ state: "ready", review: withLexicon });
    vi.mocked(keepLexiconItem).mockResolvedValue({
      id: 7,
      lemma: "mitigate",
      status: "learning",
      source: "above_level",
      cefr_band: "B2",
      zipf: 3.5,
      fsrs_due: null,
    });
    render(<ReviewScreen />);
    await screen.findByRole("heading", { name: "Word candidates" });
    fireEvent.click(screen.getByRole("button", { name: "Keep" }));
    await waitFor(() => expect(keepLexiconItem).toHaveBeenCalledWith(7));
    expect(skipLexiconItem).not.toHaveBeenCalled();
  });

  it("shows Practise this when practise is set", async () => {
    const withPractise: ReviewResponse = {
      ...reviewFixture,
      content: {
        ...reviewFixture.content,
        focus: [
          {
            ...reviewFixture.content.focus![0]!,
            practise: { concept_id: "gram.noun.articles", observation_id: 42 },
          },
        ],
      },
    };
    vi.mocked(fetchReview).mockResolvedValue({ state: "ready", review: withPractise });
    render(<ReviewScreen />);
    const link = await screen.findByRole("link", { name: "Practise this" });
    expect(link).toHaveAttribute("href", "/practice/?concept=gram.noun.articles&observation=42");
  });

  it("posts dispute with chosen reason", async () => {
    vi.mocked(disputeObservation).mockResolvedValue({
      observation_id: 42,
      dispute_id: 1,
      status: "disputed",
    });
    render(<ReviewScreen />);
    await screen.findByText(/Good effort today/);

    fireEvent.click(screen.getByRole("button", { name: "Not an error?" }));
    fireEvent.click(screen.getByRole("button", { name: "Not an error" }));
    fireEvent.click(screen.getByRole("button", { name: "Submit dispute" }));

    await waitFor(() => expect(disputeObservation).toHaveBeenCalledWith(42, { reason: "not_an_error", note: null }));
    expect(await screen.findByText("Recorded")).toBeInTheDocument();
  });

  it("shows analyzing on REVIEW_NOT_READY", async () => {
    vi.mocked(fetchReview).mockResolvedValue({ state: "not_ready", sessionStatus: "analyzing" });
    render(<ReviewScreen />);
    expect(await screen.findByText(/analyzing/)).toBeInTheDocument();
  });

  it("shows End session when review not ready and session active", async () => {
    vi.mocked(fetchReview).mockResolvedValue({ state: "not_ready", sessionStatus: "active" });
    vi.mocked(endSession).mockResolvedValue({ session_id: 1, status: "analyzing", job_id: 9 });
    vi.mocked(getJob).mockResolvedValue({
      id: 9,
      type: "analyze_session",
      status: "running",
      attempts: 1,
      error: null,
      payload: {},
      created_at: null,
      started_at: null,
      finished_at: null,
    });
    render(<ReviewScreen />);
    expect(await screen.findByRole("button", { name: "End session" })).toBeInTheDocument();

    fireEvent.click(screen.getByRole("button", { name: "End session" }));
    await waitFor(() => expect(endSession).toHaveBeenCalledWith(1));
    await waitFor(() => expect(screen.queryByRole("button", { name: "End session" })).toBeNull());
  });

  it("hides End session when session is analyzing", async () => {
    vi.mocked(fetchReview).mockResolvedValue({ state: "not_ready", sessionStatus: "analyzing" });
    render(<ReviewScreen />);
    expect(await screen.findByText(/analyzing/)).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "End session" })).toBeNull();
  });

  it("shows analysis percent from REVIEW_NOT_READY progress", async () => {
    vi.mocked(fetchReview).mockResolvedValue({
      state: "not_ready",
      sessionStatus: "analyzing",
      progress: 0.42,
    });
    render(<ReviewScreen />);
    expect(await screen.findByText("42", { exact: false })).toBeInTheDocument();
    expect(screen.getByText("Progress:", { exact: false })).toBeInTheDocument();
  });

  it("shows gone message without retry on NOT_FOUND", async () => {
    vi.mocked(fetchReview).mockRejectedValue(
      new ApiError(404, "NOT_FOUND", "session not found: 1", false),
    );
    render(<ReviewScreen />);
    expect(
      await screen.findByText("This report was deleted or doesn't exist"),
    ).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "Retry" })).toBeNull();
  });

  it("stops on failed job when job query is set", async () => {
    setSearch("?session=1&job=5");
    vi.mocked(fetchReview).mockResolvedValue({ state: "not_ready", sessionStatus: "analyzing" });
    vi.mocked(getJob).mockResolvedValue({
      id: 5,
      type: "analyze_session",
      status: "failed",
      attempts: 1,
      error: "model OOM",
      payload: {},
      created_at: null,
      started_at: null,
      finished_at: null,
    });
    render(<ReviewScreen />);
    expect(await screen.findByText(/model OOM/)).toBeInTheDocument();
  });
});