import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { beforeEach, describe, expect, it, vi } from "vitest";

import { loginWithEmailPassword, loginWithGoogleIdToken } from "@/api/client";
import { SignInScreen } from "@/components/SignInScreen";

vi.mock("@/api/client", async (importOriginal) => {
  const mod = await importOriginal<typeof import("@/api/client")>();
  return {
    ...mod,
    loginWithEmailPassword: vi.fn(),
    loginWithGoogleIdToken: vi.fn(),
  };
});

describe("SignInScreen", () => {
  beforeEach(() => {
    vi.mocked(loginWithEmailPassword).mockReset();
    vi.mocked(loginWithGoogleIdToken).mockReset();
    vi.mocked(loginWithEmailPassword).mockResolvedValue(undefined);
    vi.mocked(loginWithGoogleIdToken).mockResolvedValue(undefined);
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

  it("Sign up with Google button does not call the API client when unset", () => {
    const fetchSpy = vi.spyOn(globalThis, "fetch");
    render(<SignInScreen onSignedIn={() => undefined} onOpenSignUp={() => undefined} />);
    const googleBtn = screen.getByRole("button", { name: "Sign up with Google" });
    expect(googleBtn).toBeDisabled();
    fireEvent.click(googleBtn);
    expect(fetchSpy).not.toHaveBeenCalled();
    expect(loginWithGoogleIdToken).not.toHaveBeenCalled();
    fetchSpy.mockRestore();
  });

  it("Google test seam calls loginWithGoogleIdToken", async () => {
    const onSignedIn = vi.fn();
    const onGoogleSignInTest = vi.fn(async () => {
      await loginWithGoogleIdToken("fake-credential");
      onSignedIn();
    });
    render(
      <SignInScreen
        onSignedIn={onSignedIn}
        onOpenSignUp={() => undefined}
        googleClientId="test-client.apps.googleusercontent.com"
        onGoogleSignInTest={onGoogleSignInTest}
      />,
    );
    fireEvent.click(screen.getByRole("button", { name: "Sign up with Google" }));
    await waitFor(() => expect(loginWithGoogleIdToken).toHaveBeenCalledWith("fake-credential"));
    expect(onSignedIn).toHaveBeenCalled();
  });
});