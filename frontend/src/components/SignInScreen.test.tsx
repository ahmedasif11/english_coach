import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { beforeEach, describe, expect, it, vi } from "vitest";

import { loginWithGoogleIdToken } from "@/api/client";
import { SignInScreen } from "@/components/SignInScreen";

vi.mock("@/api/client", async (importOriginal) => {
  const mod = await importOriginal<typeof import("@/api/client")>();
  return {
    ...mod,
    loginWithGoogleIdToken: vi.fn(),
  };
});

describe("SignInScreen", () => {
  beforeEach(() => {
    vi.mocked(loginWithGoogleIdToken).mockResolvedValue(undefined);
  });

  it("submits trimmed id token and notifies parent", async () => {
    const onSignedIn = vi.fn();
    render(<SignInScreen onSignedIn={onSignedIn} />);

    fireEvent.change(screen.getByLabelText("ID token"), {
      target: { value: "  test-id-token  " },
    });
    fireEvent.click(screen.getByRole("button", { name: "Sign in" }));

    await waitFor(() =>
      expect(loginWithGoogleIdToken).toHaveBeenCalledWith("test-id-token"),
    );
    expect(onSignedIn).toHaveBeenCalled();
  });
});