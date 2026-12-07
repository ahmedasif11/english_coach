import { afterEach, describe, expect, it, vi } from "vitest";

import {
  ApiError,
  createFact,
  createSession,
  deleteAllData,
  deleteFact,
  deleteSession,
  disputeObservation,
  downloadExport,
  fetchReview,
  fetchTurnAudio,
  getHealth,
  getJob,
  getProfile,
  getReview,
  listFacts,
  listSessions,
  patchFact,
  putProfile,
  wsProtocols,
} from "@/api/client";
import { CoachTokenError, readToken, resetTokenCacheForTests } from "@/api/token";

function setCoachTokenMeta(content: string) {
  document.head.innerHTML = `<meta name="coach-token" content="${content}" />`;
}

describe("readToken", () => {
  afterEach(() => {
    document.head.innerHTML = "";
    resetTokenCacheForTests();
  });

  it("returns token when meta is set", () => {
    setCoachTokenMeta("secret-token");
    expect(readToken()).toBe("secret-token");
  });

  it("throws when meta is missing", () => {
    document.head.innerHTML = "";
    expect(() => readToken()).toThrow(CoachTokenError);
  });

  it("throws when placeholder remains", () => {
    setCoachTokenMeta("__COACH_TOKEN__");
    expect(() => readToken()).toThrow(CoachTokenError);
  });

  it("caches a valid token when default document is used", () => {
    setCoachTokenMeta("cached-secret");
    expect(readToken()).toBe("cached-secret");
    setCoachTokenMeta("__COACH_TOKEN__");
    expect(readToken()).toBe("cached-secret");
  });

  it("resetTokenCacheForTests clears the cache", () => {
    setCoachTokenMeta("cached-secret");
    expect(readToken()).toBe("cached-secret");
    resetTokenCacheForTests();
    setCoachTokenMeta("__COACH_TOKEN__");
    expect(() => readToken()).toThrow(CoachTokenError);
  });

  it("does not cache when first read is placeholder", () => {
    setCoachTokenMeta("__COACH_TOKEN__");
    expect(() => readToken()).toThrow(CoachTokenError);
    setCoachTokenMeta("later-token");
    expect(readToken()).toBe("later-token");
  });

  it("does not cache when first read has missing meta", () => {
    document.head.innerHTML = "";
    expect(() => readToken()).toThrow(CoachTokenError);
    setCoachTokenMeta("later-token");
    expect(readToken()).toBe("later-token");
  });

  it("reads fresh from an explicit document argument", () => {
    setCoachTokenMeta("page-token");
    const other = document.implementation.createHTMLDocument("other");
    other.head.innerHTML = '<meta name="coach-token" content="other-token" />';
    expect(readToken(other)).toBe("other-token");
    other.head.innerHTML = '<meta name="coach-token" content="__COACH_TOKEN__" />';
    expect(() => readToken(other)).toThrow(CoachTokenError);
  });
});

describe("api client", () => {
  afterEach(() => {
    vi.restoreAllMocks();
    document.head.innerHTML = "";
    resetTokenCacheForTests();
  });

  it("getHealth does not send X-Coach-Token", async () => {
    setCoachTokenMeta("t");
    const fetchMock = vi.fn().mockResolvedValue({
      ok: true,
      status: 200,
      text: async () =>
        JSON.stringify({
          status: "ok",
          profile: "local-offline",
          providers: {},
          version: "0.0.0",
          models: {},
          jobs: {},
        }),
    });
    vi.stubGlobal("fetch", fetchMock);

    await getHealth();

    const headers = fetchMock.mock.calls[0][1].headers as Headers;
    expect(headers.get("X-Coach-Token")).toBeNull();
  });

  it("getProfile sends X-Coach-Token", async () => {
    setCoachTokenMeta("abc");
    const fetchMock = vi.fn().mockResolvedValue({
      ok: true,
      status: 200,
      text: async () => JSON.stringify({ display_name: null, goals: [] }),
    });
    vi.stubGlobal("fetch", fetchMock);

    await getProfile();

    const headers = fetchMock.mock.calls[0][1].headers as Headers;
    expect(headers.get("X-Coach-Token")).toBe("abc");
  });

  it("maps error envelope to ApiError", async () => {
    setCoachTokenMeta("abc");
    vi.stubGlobal(
      "fetch",
      vi.fn().mockResolvedValue({
        ok: false,
        status: 401,
        text: async () =>
          JSON.stringify({
            error: { code: "UNAUTHORIZED", message: "nope", retryable: false },
          }),
      }),
    );

    await expect(getProfile()).rejects.toMatchObject({
      code: "UNAUTHORIZED",
      message: "nope",
      status: 401,
      retryable: false,
    });
  });

  it("non-envelope 500 becomes HTTP_500", async () => {
    setCoachTokenMeta("abc");
    vi.stubGlobal(
      "fetch",
      vi.fn().mockResolvedValue({
        ok: false,
        status: 500,
        text: async () => "internal",
      }),
    );

    await expect(getProfile()).rejects.toMatchObject({
      code: "HTTP_500",
      status: 500,
    });
  });

  it("fetch rejection becomes NETWORK", async () => {
    setCoachTokenMeta("abc");
    vi.stubGlobal("fetch", vi.fn().mockRejectedValue(new Error("offline")));

    try {
      await getProfile();
      expect.unreachable("should throw");
    } catch (err) {
      expect(err).toBeInstanceOf(ApiError);
      expect((err as ApiError).code).toBe("NETWORK");
    }
  });

  it("putProfile sends the token and JSON body", async () => {
    setCoachTokenMeta("abc");
    const fetchMock = vi.fn().mockResolvedValue({
      ok: true,
      status: 200,
      text: async () => JSON.stringify({ display_name: null, goals: ["speak clearly"], l1: "Urdu" }),
    });
    vi.stubGlobal("fetch", fetchMock);

    await putProfile({ l1: "Urdu", goals: ["speak clearly"] });

    expect(fetchMock.mock.calls[0][0]).toBe("/api/profile");
    const init = fetchMock.mock.calls[0][1] as RequestInit;
    expect(init.method).toBe("PUT");
    const headers = init.headers as Headers;
    expect(headers.get("X-Coach-Token")).toBe("abc");
    expect(init.body).toBe(JSON.stringify({ l1: "Urdu", goals: ["speak clearly"] }));
  });

  it("wsProtocols shape", () => {
    expect(wsProtocols("tok")).toEqual(["coach.v1", "coach.token.tok"]);
  });

  it("createSession posts conversation mode", async () => {
    setCoachTokenMeta("abc");
    const fetchMock = vi.fn().mockResolvedValue({
      ok: true,
      status: 200,
      text: async () => JSON.stringify({ id: "sess-1", ws_url: "/ws/session/sess-1" }),
    });
    vi.stubGlobal("fetch", fetchMock);

    const session = await createSession();

    expect(fetchMock.mock.calls[0][0]).toBe("/api/sessions");
    const init = fetchMock.mock.calls[0][1] as RequestInit;
    expect(init.method).toBe("POST");
    expect(init.body).toBe(JSON.stringify({ mode: "conversation" }));
    expect(session).toEqual({ id: "sess-1", ws_url: "/ws/session/sess-1" });
  });

  it("listSessions requests limit and offset with token", async () => {
    setCoachTokenMeta("abc");
    const fetchMock = vi.fn().mockResolvedValue({
      ok: true,
      status: 200,
      text: async () => JSON.stringify({ sessions: [], limit: 50, offset: 0 }),
    });
    vi.stubGlobal("fetch", fetchMock);

    await listSessions(50, 0);

    expect(fetchMock.mock.calls[0][0]).toBe("/api/sessions?limit=50&offset=0");
    const headers = (fetchMock.mock.calls[0][1] as RequestInit).headers as Headers;
    expect(headers.get("X-Coach-Token")).toBe("abc");
  });

  it("getReview hits session review path", async () => {
    setCoachTokenMeta("abc");
    const fetchMock = vi.fn().mockResolvedValue({
      ok: true,
      status: 200,
      text: async () =>
        JSON.stringify({
          session_id: 3,
          status: "analyzed",
          content: { version: "review.v1" },
          generated_at: "2025-01-01T00:00:00Z",
        }),
    });
    vi.stubGlobal("fetch", fetchMock);

    const review = await getReview(3);
    expect(fetchMock.mock.calls[0][0]).toBe("/api/sessions/3/review");
    expect(review.session_id).toBe(3);
  });

  it("fetchReview returns not_ready on REVIEW_NOT_READY", async () => {
    setCoachTokenMeta("abc");
    vi.stubGlobal(
      "fetch",
      vi.fn().mockResolvedValue({
        ok: false,
        status: 404,
        text: async () =>
          JSON.stringify({
            error: { code: "REVIEW_NOT_READY", message: "review not ready", retryable: true },
            status: "analyzing",
          }),
      }),
    );

    const result = await fetchReview(7);
    expect(result).toEqual({ state: "not_ready", sessionStatus: "analyzing" });
  });

  it("getJob hits jobs path", async () => {
    setCoachTokenMeta("abc");
    const fetchMock = vi.fn().mockResolvedValue({
      ok: true,
      status: 200,
      text: async () =>
        JSON.stringify({
          id: 9,
          type: "analyze_session",
          status: "running",
          attempts: 0,
          error: null,
          payload: {},
        }),
    });
    vi.stubGlobal("fetch", fetchMock);

    const job = await getJob(9);
    expect(fetchMock.mock.calls[0][0]).toBe("/api/jobs/9");
    expect(job.id).toBe(9);
  });

  it("disputeObservation posts reason and note", async () => {
    setCoachTokenMeta("abc");
    const fetchMock = vi.fn().mockResolvedValue({
      ok: true,
      status: 200,
      text: async () => JSON.stringify({ observation_id: 5, dispute_id: 1, status: "disputed" }),
    });
    vi.stubGlobal("fetch", fetchMock);

    await disputeObservation(5, { reason: "not_an_error", note: "fine" });

    expect(fetchMock.mock.calls[0][0]).toBe("/api/observations/5/dispute");
    const init = fetchMock.mock.calls[0][1] as RequestInit;
    expect(init.method).toBe("POST");
    expect(init.body).toBe(JSON.stringify({ reason: "not_an_error", note: "fine" }));
  });

  it("fetchTurnAudio sends token and returns blob", async () => {
    setCoachTokenMeta("abc");
    const blob = new Blob(["wav"], { type: "audio/wav" });
    const fetchMock = vi.fn().mockResolvedValue({
      ok: true,
      status: 200,
      blob: async () => blob,
    });
    vi.stubGlobal("fetch", fetchMock);

    const result = await fetchTurnAudio(12);
    expect(fetchMock.mock.calls[0][0]).toBe("/api/audio/12");
    const headers = (fetchMock.mock.calls[0][1] as RequestInit).headers as Headers;
    expect(headers.get("X-Coach-Token")).toBe("abc");
    expect(result).toBe(blob);
  });

  it("listFacts hits profile facts path with token", async () => {
    setCoachTokenMeta("abc");
    const fetchMock = vi.fn().mockResolvedValue({
      ok: true,
      status: 200,
      text: async () => JSON.stringify({ facts: [] }),
    });
    vi.stubGlobal("fetch", fetchMock);

    await listFacts();
    expect(fetchMock.mock.calls[0][0]).toBe("/api/profile/facts");
    const headers = (fetchMock.mock.calls[0][1] as RequestInit).headers as Headers;
    expect(headers.get("X-Coach-Token")).toBe("abc");
  });

  it("createFact posts key value pinned", async () => {
    setCoachTokenMeta("abc");
    const fetchMock = vi.fn().mockResolvedValue({
      ok: true,
      status: 201,
      text: async () =>
        JSON.stringify({
          id: 1,
          key: "city",
          value: "Lahore",
          pinned: true,
          source_turn_id: null,
          confidence: 1,
          updated_at: "2025-01-01",
        }),
    });
    vi.stubGlobal("fetch", fetchMock);

    await createFact({ key: "city", value: "Lahore", pinned: true });

    expect(fetchMock.mock.calls[0][0]).toBe("/api/profile/facts");
    const init = fetchMock.mock.calls[0][1] as RequestInit;
    expect(init.method).toBe("POST");
    expect(init.body).toBe(JSON.stringify({ key: "city", value: "Lahore", pinned: true }));
  });

  it("patchFact sends value and pinned", async () => {
    setCoachTokenMeta("abc");
    const fetchMock = vi.fn().mockResolvedValue({
      ok: true,
      status: 200,
      text: async () =>
        JSON.stringify({
          id: 2,
          key: "city",
          value: "Karachi",
          pinned: false,
          source_turn_id: null,
          confidence: 1,
          updated_at: "2025-01-02",
        }),
    });
    vi.stubGlobal("fetch", fetchMock);

    await patchFact(2, { value: "Karachi", pinned: false });

    expect(fetchMock.mock.calls[0][0]).toBe("/api/profile/facts/2");
    const init = fetchMock.mock.calls[0][1] as RequestInit;
    expect(init.method).toBe("PATCH");
    expect(init.body).toBe(JSON.stringify({ value: "Karachi", pinned: false }));
  });

  it("deleteFact hits delete path", async () => {
    setCoachTokenMeta("abc");
    const fetchMock = vi.fn().mockResolvedValue({
      ok: true,
      status: 204,
      text: async () => "",
    });
    vi.stubGlobal("fetch", fetchMock);

    const result = await deleteFact(3);
    expect(fetchMock.mock.calls[0][0]).toBe("/api/profile/facts/3");
    expect((fetchMock.mock.calls[0][1] as RequestInit).method).toBe("DELETE");
    expect(result).toBeNull();
  });

  it("deleteSession hits session delete path", async () => {
    setCoachTokenMeta("abc");
    const fetchMock = vi.fn().mockResolvedValue({
      ok: true,
      status: 204,
      text: async () => "",
    });
    vi.stubGlobal("fetch", fetchMock);

    await deleteSession(9);
    expect(fetchMock.mock.calls[0][0]).toBe("/api/sessions/9");
    expect((fetchMock.mock.calls[0][1] as RequestInit).method).toBe("DELETE");
  });

  it("deleteAllData sends confirm DELETE and accepts 204", async () => {
    setCoachTokenMeta("abc");
    const fetchMock = vi.fn().mockResolvedValue({
      ok: true,
      status: 204,
      text: async () => "",
    });
    vi.stubGlobal("fetch", fetchMock);

    const result = await deleteAllData({ confirm: "DELETE" });
    expect(fetchMock.mock.calls[0][0]).toBe("/api/data");
    const init = fetchMock.mock.calls[0][1] as RequestInit;
    expect(init.method).toBe("DELETE");
    expect(init.body).toBe(JSON.stringify({ confirm: "DELETE" }));
    expect(result).toBeNull();
  });

  it("downloadExport sends token header and returns blob without JSON parse", async () => {
    setCoachTokenMeta("abc");
    const blob = new Blob(["zip"], { type: "application/zip" });
    const fetchMock = vi.fn().mockResolvedValue({
      ok: true,
      status: 200,
      headers: new Headers({
        "Content-Disposition": 'attachment; filename="english_coach_export_20250101.zip"',
      }),
      blob: async () => blob,
    });
    vi.stubGlobal("fetch", fetchMock);

    const result = await downloadExport();
    expect(fetchMock.mock.calls[0][0]).toBe("/api/export");
    const headers = (fetchMock.mock.calls[0][1] as RequestInit).headers as Headers;
    expect(headers.get("X-Coach-Token")).toBe("abc");
    expect(result.blob).toBe(blob);
    expect(result.filename).toBe("english_coach_export_20250101.zip");
  });
});
