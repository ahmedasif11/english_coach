import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import { createSession, listScenarios } from "@/api/client";
import type { ScenarioCatalogEntry } from "@/api/types";
import { ScenariosScreen } from "@/components/ScenariosScreen";

vi.mock("@/api/client", async (importOriginal) => {
  const mod = await importOriginal<typeof import("@/api/client")>();
  return {
    ...mod,
    createSession: vi.fn(),
    listScenarios: vi.fn(),
  };
});

const scenarioFixture: ScenarioCatalogEntry[] = [
  {
    id: "sc.coffee",
    title: "Coffee shop",
    reviewed_by_owner: true,
    steer: "Order a drink politely.",
    goals: [{ id: "g1", text: "Ask for a size" }],
    level_steers: { easier: "", default: "", harder: "" },
  },
];

describe("ScenariosScreen", () => {
  let href = "";

  beforeEach(() => {
    href = "";
    Object.defineProperty(window, "location", {
      writable: true,
      configurable: true,
      value: {
        ...window.location,
        get href() {
          return href;
        },
        set href(value: string) {
          href = value;
        },
      },
    });
    vi.mocked(listScenarios).mockResolvedValue(scenarioFixture);
    vi.mocked(createSession).mockResolvedValue({
      id: 42,
      ws_url: "ws://127.0.0.1:8765/ws/v1/session/42",
    });
  });

  afterEach(() => {
    vi.restoreAllMocks();
  });

  it("navigates to Talk with the created session id", async () => {
    render(<ScenariosScreen />);
    await screen.findByRole("button", { name: "Start scenario" });
    fireEvent.click(screen.getByRole("button", { name: "Start scenario" }));

    await waitFor(() => {
      expect(createSession).toHaveBeenCalledWith({
        mode: "conversation",
        scenario_id: "sc.coffee",
        level: "default",
      });
    });
    expect(href).toBe("/talk/?session=42");
  });
});