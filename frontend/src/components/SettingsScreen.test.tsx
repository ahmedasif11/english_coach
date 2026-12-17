import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import {
  createFact,
  deleteAccount,
  deleteAllData,
  deleteSession,
  downloadExport,
  getHealth,
  getMe,
  getProfile,
  listFacts,
  listSessions,
  patchMe,
  putProfile,
} from "@/api/client";
import type { HealthResponse, MeResponse, ProfileFact, ProfileResponse, SessionSummary } from "@/api/types";
import { SettingsScreen } from "@/components/SettingsScreen";

vi.mock("@/api/client", async (importOriginal) => {
  const mod = await importOriginal<typeof import("@/api/client")>();
  return {
    ...mod,
    getHealth: vi.fn(),
    listFacts: vi.fn(),
    listSessions: vi.fn(),
    createFact: vi.fn(),
    patchFact: vi.fn(),
    deleteFact: vi.fn(),
    downloadExport: vi.fn(),
    deleteSession: vi.fn(),
    deleteAllData: vi.fn(),
    deleteAccount: vi.fn(),
    getMe: vi.fn(),
    getProfile: vi.fn(),
    putProfile: vi.fn(),
    patchMe: vi.fn(),
    changePassword: vi.fn(),
  };
});

const healthOk: HealthResponse = {
  status: "ok",
  profile: "local-offline",
  providers: { conversation_llm: "ollama" },
  version: "0.1.0",
  models: {
    roles: {
      tts_coach: { loaded: true, refcount: 1, est_rss_mb: 200, last_used: 1 },
      asr_a: { loaded: false, refcount: 0, est_rss_mb: 400, last_used: 0 },
    },
  },
  jobs: { queued: 0, running: null },
};

const sampleFact: ProfileFact = {
  id: 1,
  key: "hobby",
  value: "cricket",
  pinned: true,
  source_turn_id: null,
  confidence: 1,
  updated_at: "2025-01-01",
};

const sampleMe: MeResponse = {
  display_email: "learner@example.com",
  auth_kind: "password",
  created_at: "2026-01-01T00:00:00Z",
};

const sampleProfile: ProfileResponse = {
  display_name: "Alex",
  l1: "Urdu",
  target_accent: "General American",
  goals: ["Speak clearly"],
  interests: ["tech"],
  self_level: "B1",
  level_estimate: null,
  available_min_per_day: 30,
  settings: {},
  updated_at: "2026-01-01T00:00:00Z",
};

const sampleSession: SessionSummary = {
  id: 42,
  mode: "conversation",
  scenario: null,
  concept_id: null,
  started_at: "2025-01-01T10:00:00Z",
  ended_at: null,
  status: "analyzed",
};

describe("SettingsScreen", () => {
  afterEach(() => {
    vi.unstubAllEnvs();
  });

  beforeEach(() => {
    vi.mocked(getHealth).mockResolvedValue(healthOk);
    vi.mocked(getMe).mockResolvedValue(sampleMe);
    vi.mocked(getProfile).mockResolvedValue(sampleProfile);
    vi.mocked(putProfile).mockResolvedValue(sampleProfile);
    vi.mocked(patchMe).mockResolvedValue({
      ...sampleMe,
      display_email: "new@example.com",
    });
    vi.mocked(listFacts).mockResolvedValue({ facts: [sampleFact] });
    vi.mocked(listSessions).mockResolvedValue({ sessions: [sampleSession], limit: 50, offset: 0 });
    vi.mocked(createFact).mockResolvedValue({
      id: 2,
      key: "city",
      value: "Lahore",
      pinned: false,
      source_turn_id: null,
      confidence: 1,
      updated_at: "2025-01-02",
    });
    vi.mocked(downloadExport).mockResolvedValue({
      blob: new Blob(["z"], { type: "application/zip" }),
      filename: "english_coach_export.zip",
    });
    vi.mocked(deleteSession).mockResolvedValue(null);
    vi.mocked(deleteAllData).mockResolvedValue(null);
    vi.mocked(deleteAccount).mockResolvedValue(null);
    URL.createObjectURL = vi.fn(() => "blob:fake");
    URL.revokeObjectURL = vi.fn();
  });

  it("load shows display name and email from me and profile", async () => {
    render(<SettingsScreen />);
    expect(await screen.findByText("Alex — learner@example.com")).toBeInTheDocument();
    expect(screen.getByLabelText("Display name")).toHaveValue("Alex");
    expect(screen.getByLabelText("Email")).toHaveValue("learner@example.com");
    expect(screen.getByLabelText("Native language")).toHaveValue("Urdu");
    expect(getMe).toHaveBeenCalled();
    expect(getProfile).toHaveBeenCalled();
  });

  it("save profile sends PUT with coaching fields and display_name", async () => {
    render(<SettingsScreen />);
    await screen.findByText("Alex — learner@example.com");

    fireEvent.change(screen.getByLabelText("Main goal"), { target: { value: "New goal" } });
    fireEvent.click(screen.getByRole("button", { name: "Save profile" }));

    await waitFor(() =>
      expect(putProfile).toHaveBeenCalledWith({
        display_name: "Alex",
        l1: "Urdu",
        goals: ["New goal"],
        target_accent: "General American",
        self_level: "B1",
        available_min_per_day: 30,
        interests: ["tech"],
      }),
    );
    expect(await screen.findByText("Profile saved")).toBeInTheDocument();
  });

  it("password user PATCH me to update email", async () => {
    render(<SettingsScreen />);
    await screen.findByText("Alex — learner@example.com");

    fireEvent.change(screen.getByLabelText("Email"), { target: { value: "new@example.com" } });
    fireEvent.change(screen.getByLabelText("Current password (to change email)"), {
      target: { value: "password123" },
    });
    fireEvent.click(screen.getByRole("button", { name: "Update email" }));

    await waitFor(() =>
      expect(patchMe).toHaveBeenCalledWith({
        display_email: "new@example.com",
        current_password: "password123",
      }),
    );
    expect(await screen.findByText("Email updated")).toBeInTheDocument();
  });

  it("google user has read-only email and no password controls", async () => {
    vi.mocked(getMe).mockResolvedValue({
      ...sampleMe,
      auth_kind: "google",
    });
    render(<SettingsScreen />);
    await screen.findByText("Managed by Google");
    expect(screen.queryByLabelText("Email")).not.toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "Update email" })).not.toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "Change password" })).not.toBeInTheDocument();
    expect(screen.getByText("learner@example.com")).toBeInTheDocument();
  });

  it("renders facts and read-only voice, retention, and correction copy", async () => {
    render(<SettingsScreen />);
    expect(await screen.findByText(/hobby:/)).toBeInTheDocument();
    await screen.findByText("Alex — learner@example.com");
    expect(screen.getByText(/cricket/)).toBeInTheDocument();
    expect(screen.getByText(/\(Pinned\)/)).toBeInTheDocument();
    expect(screen.getByText(/Kokoro default/)).toBeInTheDocument();
    expect(screen.getByText(/not stored after analysis finishes/i)).toBeInTheDocument();
    expect(screen.getByText(/Corrections stay off during conversation/)).toBeInTheDocument();
  });

  it("shows model roles as loaded or not loaded", async () => {
    render(<SettingsScreen />);
    expect(await screen.findByText(/tts_coach: loaded/)).toBeInTheDocument();
    expect(screen.getByText(/asr_a: not loaded/)).toBeInTheDocument();
  });

  it("add posts key value and pinned", async () => {
    render(<SettingsScreen />);
    await screen.findByText(/hobby:/);

    fireEvent.change(screen.getByLabelText("Key"), { target: { value: "city" } });
    fireEvent.change(screen.getByLabelText("Value"), { target: { value: "Lahore" } });
    fireEvent.click(screen.getByLabelText(/Pinned/));
    fireEvent.click(screen.getByRole("button", { name: "Add fact" }));

    await waitFor(() =>
      expect(createFact).toHaveBeenCalledWith({ key: "city", value: "Lahore", pinned: true }),
    );
    expect(await screen.findByText(/city:/)).toBeInTheDocument();
  });

  it("delete-all stays disabled until DELETE then posts success", async () => {
    render(<SettingsScreen />);
    await screen.findByText(/hobby:/);

    const deleteBtn = screen.getByRole("button", { name: "Delete all data" });
    expect(deleteBtn).toBeDisabled();

    fireEvent.change(screen.getByLabelText("Confirmation"), { target: { value: "DELETE" } });
    expect(deleteBtn).not.toBeDisabled();

    fireEvent.click(deleteBtn);
    await waitFor(() =>
      expect(deleteAllData).toHaveBeenCalledWith({ confirm: "DELETE" }),
    );
    expect(await screen.findByText("All personal data deleted")).toBeInTheDocument();
    expect(screen.getByText("No facts yet.")).toBeInTheDocument();
    expect(screen.getByText("No sessions yet.")).toBeInTheDocument();
  });

  it("session confirm delete calls deleteSession", async () => {
    render(<SettingsScreen />);
    await screen.findByText(/42:/);

    fireEvent.click(screen.getByRole("button", { name: "Delete session" }));
    fireEvent.click(screen.getByRole("button", { name: "Confirm delete" }));

    await waitFor(() => expect(deleteSession).toHaveBeenCalledWith(42));
    expect(screen.queryByText(/42:/)).not.toBeInTheDocument();
  });

  it("hosted build shows delete account and hides delete all", async () => {
    vi.stubEnv("NEXT_PUBLIC_API_BASE", "https://api.example.com");
    render(<SettingsScreen />);
    await screen.findByText(/hobby:/);
    expect(screen.getByRole("heading", { name: "Delete account" })).toBeInTheDocument();
    expect(screen.queryByRole("heading", { name: "Delete all data" })).not.toBeInTheDocument();
  });

  it("hosted delete account requires DELETE confirmation", async () => {
    vi.stubEnv("NEXT_PUBLIC_API_BASE", "https://api.example.com");
    render(<SettingsScreen />);
    await screen.findByText(/hobby:/);

    const button = screen.getByRole("button", { name: "Delete account" });
    expect(button).toBeDisabled();
    fireEvent.change(screen.getByLabelText("Confirmation"), { target: { value: "DELETE" } });
    fireEvent.click(button);
    await waitFor(() => expect(deleteAccount).toHaveBeenCalled());
  });

  it("export button triggers downloadExport", async () => {
    const click = vi.fn();
    vi.spyOn(document, "createElement").mockImplementation((tag: string) => {
      const el = document.createElementNS("http://www.w3.org/1999/xhtml", tag);
      if (tag === "a") {
        el.click = click;
      }
      return el;
    });

    render(<SettingsScreen />);
    await screen.findByText(/hobby:/);
    fireEvent.click(screen.getByRole("button", { name: "Download my data" }));

    await waitFor(() => expect(downloadExport).toHaveBeenCalled());
    expect(click).toHaveBeenCalled();
    expect(URL.revokeObjectURL).toHaveBeenCalledWith("blob:fake");
  });
});