import { fireEvent, render, screen } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";

import { SessionActivePrompt } from "@/components/SessionActivePrompt";

describe("SessionActivePrompt", () => {
  it("offers Continue previous and Start this instead without abandoned copy", () => {
    const onStartInstead = vi.fn();
    render(
      <SessionActivePrompt
        extras={{ session_id: 7, mode: "conversation" }}
        onStartInstead={onStartInstead}
      />,
    );
    const continueLink = screen.getByRole("link", { name: "Continue previous" });
    expect(continueLink).toHaveAttribute("href", "/talk/?session=7");
    fireEvent.click(screen.getByRole("button", { name: "Start this instead" }));
    expect(onStartInstead).toHaveBeenCalled();
    expect(screen.queryByText(/abandoned/i)).toBeNull();
  });

  it("describes guided_talk as Coach me", () => {
    render(
      <SessionActivePrompt
        extras={{ session_id: 8, mode: "guided_talk" }}
        onStartInstead={() => {}}
      />,
    );
    expect(screen.getByText(/Coach me/)).toBeInTheDocument();
    expect(screen.getByRole("link", { name: "Continue previous" })).toHaveAttribute(
      "href",
      "/talk/?mode=guided_talk&session=8",
    );
  });
});