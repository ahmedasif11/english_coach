import { render, screen, waitFor } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";

import { keepLexiconItem, listLexicon, skipLexiconItem } from "@/api/client";
import { WordsScreen } from "@/components/WordsScreen";

vi.mock("@/api/client", () => ({
  ApiError: class ApiError extends Error {},
  listLexicon: vi.fn(),
  keepLexiconItem: vi.fn(),
  skipLexiconItem: vi.fn(),
}));

describe("WordsScreen", () => {
  it("lists proposed words with keep and skip", async () => {
    vi.mocked(listLexicon).mockResolvedValue([
      {
        id: 1,
        lemma: "mitigate",
        status: "proposed",
        source: "above_level",
        cefr_band: "B2",
        zipf: 3.5,
        fsrs_due: null,
      },
    ]);

    render(<WordsScreen />);

    await waitFor(() => {
      expect(screen.getByText(/mitigate/i)).toBeInTheDocument();
    });
    expect(screen.getByRole("button", { name: "Keep" })).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Skip" })).toBeInTheDocument();
    expect(keepLexiconItem).not.toHaveBeenCalled();
    expect(skipLexiconItem).not.toHaveBeenCalled();
  });
});