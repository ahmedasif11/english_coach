import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { beforeEach, describe, expect, it, vi } from "vitest";

import { loginWithEmailPassword } from "@/api/client";
import { SignInScreen } from "@/components/SignInScreen";

vi.mock("@/api/client", async (importOriginal) => {
  const mod = await importOriginal<typeof import("@/api/client")>();
  return {
    ...mod,
    loginWithEmailPassword: vi.fn(),
  };
});

describe("SignInScreen", () => {
  beforeEach(() => {
    vi.mocked(loginWithEmailPassword).mockReset();
    vi.mocked(loginWithEmailPassword).mockResolvedValue(undefined);
  });

  it("submits email and password and notifies parent", async () => {
    const onSignedIn = vi.fn();
    render(<SignInScreen onSignedIn={onSignedIn} onOpenSignUp={() => undefined} />);

    fireEvent.change(screen.getByLabelText("Email"), {
      target: { value: "  user@example.com  " },
    });
    fireEvent.change(screen.getByLabelText("Password"), {
      target: { value: "password12" },
    });
    fireEvent.click(screen.getByRole("button", { name: "Log in" }));

    await waitFor(() =>
      expect(loginWithEmailPassword).toHaveBeenCalledWith("user@example.com", "password12"),
    );
    expect(onSignedIn).toHaveBeenCalled();
  });

  it("Sign up with Google button does not call the API client", () => {
    const fetchSpy = vi.spyOn(globalThis, "fetch");
    render(<SignInScreen onSignedIn={() => undefined} onOpenSignUp={() => undefined} />);
    fireEvent.click(screen.getByRole("button", { name: "Sign up with Google" }));
    expect(fetchSpy).not.toHaveBeenCalled();
    expect(loginWithEmailPassword).not.toHaveBeenCalled();
    fetchSpy.mockRestore();
  });
});