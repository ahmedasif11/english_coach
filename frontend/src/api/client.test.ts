import { afterEach, describe, expect, it, vi } from "vitest";

import {
  ApiError,
  apiGet,
  createFact,
  createSession,
  endSession,
  deleteAllData,
  deleteFact,
  deleteSession,
  disputeObservation,
  downloadExport,
  fetchReview,
  fetchTurnAudio,
  fillApiPath,
  getHealth,
  getJob,
  getProfile,
  getReview,
  listFacts,
  listSessions,
  patchFact,
  loginWithGoogleIdToken,
  putProfile,
  wsProtocols,
} from "@/api/client";
import {
  PATH_API_V1_AUTH_REFRESH,
  PATH_API_V1_DATA,
  PATH_API_V1_EXPORT,
  PATH_API_V1_HEALTH,
  PATH_API_V1_META,
  PATH_API_V1_PROFILE,
  PATH_API_V1_PROFILE_FACTS,
  PATH_API_V1_SESSIONS,
  PATH_API_V1_SESSIONS_SESSION_ID_END,
  PATH_API_V1_SESSIONS_SESSION_ID_REVIEW,
} from "../../../clients/ts/api_v1";
import {
  CoachTokenError,
  getAccessToken,
  readToken,
  resetAuthStateForTests,
  resetTokenCacheForTests,
  setAccessToken,
  storeRefreshToken,
} from "@/api/token";

function setCoachTokenMeta(content: string) {
  document.head.innerHTML = `<meta name="coach-token" content="${content}" />`;
}

describe("readToken", () => {
  afterEach(() => {
    document.head.innerHTML = "";
    resetTokenCacheForTests();
    resetAuthStateForTests();
    vi.unstubAllEnvs();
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
    resetAuthStateForTests();
    sessionStorage.clear();
    vi.unstubAllEnvs();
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

    expect(fetchMock.mock.calls[0][0]).toBe(PATH_API_V1_PROFILE);
    const init = fetchMock.mock.calls[0][1] as RequestInit;
    expect(init.method).toBe("PUT");
    const headers = init.headers as Headers;
    expect(headers.get("X-Coach-Token")).toBe("abc");
    expect(init.body).toBe(JSON.stringify({ l1: "Urdu", goals: ["speak clearly"] }));
  });

  it("wsProtocols shape", () => {
    expect(wsProtocols("tok")).toEqual(["coach.v1", "coach.token.tok"]);
  });

  it("endSession posts empty body with idempotency key", async () => {
    setCoachTokenMeta("abc");
    const fetchMock = vi.fn().mockResolvedValue({
      ok: true,
      status: 202,
      text: async () =>
        JSON.stringify({ session_id: 2, status: "analyzing", job_id: 7 }),
    });
    vi.stubGlobal("fetch", fetchMock);

    const path = PATH_API_V1_SESSIONS_SESSION_ID_END.replace("{session_id}", "2");
    const result = await endSession(2);

    expect(fetchMock.mock.calls[0][0]).toBe(path);
    const init = fetchMock.mock.calls[0][1] as RequestInit;
    expect(init.method).toBe("POST");
    expect(init.body).toBe(JSON.stringify({}));
    const headers = init.headers as Headers;
    const idem = headers.get("Idempotency-Key");
    expect(idem).not.toBeNull();
    expect(idem!.length).toBeGreaterThanOrEqual(16);
    expect(result).toEqual({ session_id: 2, status: "analyzing", job_id: 7 });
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

    expect(fetchMock.mock.calls[0][0]).toBe(PATH_API_V1_SESSIONS);
    const init = fetchMock.mock.calls[0][1] as RequestInit;
    expect(init.method).toBe("POST");
    expect(init.body).toBe(JSON.stringify({ mode: "conversation" }));
    const headers = init.headers as Headers;
    const idem = headers.get("Idempotency-Key");
    expect(idem).not.toBeNull();
    expect(idem!.length).toBeGreaterThanOrEqual(16);
    expect(idem!.length).toBeLessThanOrEqual(64);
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

    expect(fetchMock.mock.calls[0][0]).toBe(`${PATH_API_V1_SESSIONS}?limit=50&offset=0`);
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
    expect(fetchMock.mock.calls[0][0]).toBe("/api/v1/sessions/3/review");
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

  it("fetchReview refreshes on 401 then returns not_ready with progress", async () => {
    setAccessToken("old");
    storeRefreshToken("refresh-1");
    let reviewCalls = 0;
    const reviewPath = fillApiPath(PATH_API_V1_SESSIONS_SESSION_ID_REVIEW, { session_id: 7 });
    vi.stubGlobal(
      "fetch",
      vi.fn(async (url: string) => {
        if (url.endsWith(PATH_API_V1_AUTH_REFRESH)) {
          return {
            ok: true,
            status: 200,
            text: async () =>
              JSON.stringify({
                access_token: "new",
                refresh_token: "refresh-2",
                token_type: "bearer",
                expires_in: 900,
              }),
          };
        }
        if (url === reviewPath || url.endsWith("/sessions/7/review")) {
          reviewCalls += 1;
          if (reviewCalls === 1) {
            return {
              ok: false,
              status: 401,
              text: async () =>
                JSON.stringify({
                  error: { code: "UNAUTHORIZED", message: "expired", retryable: false },
                }),
            };
          }
          return {
            ok: false,
            status: 404,
            text: async () =>
              JSON.stringify({
                error: { code: "REVIEW_NOT_READY", message: "review not ready", retryable: true },
                status: "analyzing",
                progress: 0.55,
                job_id: 12,
              }),
          };
        }
        return { ok: false, status: 404, text: async () => "{}" };
      }),
    );

    const result = await fetchReview(7);
    expect(reviewCalls).toBe(2);
    expect(result).toEqual({
      state: "not_ready",
      sessionStatus: "analyzing",
      progress: 0.55,
      jobId: 12,
    });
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
    expect(fetchMock.mock.calls[0][0]).toBe("/api/v1/jobs/9");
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

    expect(fetchMock.mock.calls[0][0]).toBe("/api/v1/observations/5/dispute");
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
      headers: new Headers({ "content-type": "audio/wav" }),
      blob: async () => blob,
    });
    vi.stubGlobal("fetch", fetchMock);

    const result = await fetchTurnAudio(12);
    expect(fetchMock.mock.calls[0][0]).toBe("/api/v1/audio/12");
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
    expect(fetchMock.mock.calls[0][0]).toBe(PATH_API_V1_PROFILE_FACTS);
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

    expect(fetchMock.mock.calls[0][0]).toBe(PATH_API_V1_PROFILE_FACTS);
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

    expect(fetchMock.mock.calls[0][0]).toBe("/api/v1/profile/facts/2");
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
    expect(fetchMock.mock.calls[0][0]).toBe("/api/v1/profile/facts/3");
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
    expect(fetchMock.mock.calls[0][0]).toBe("/api/v1/sessions/9");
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
    expect(fetchMock.mock.calls[0][0]).toBe(PATH_API_V1_DATA);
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
    expect(fetchMock.mock.calls[0][0]).toBe(PATH_API_V1_EXPORT);
    const headers = (fetchMock.mock.calls[0][1] as RequestInit).headers as Headers;
    expect(headers.get("X-Coach-Token")).toBe("abc");
    expect(result.blob).toBe(blob);
    expect(result.filename).toBe("english_coach_export_20250101.zip");
  });

  it("getMeta does not send X-Coach-Token", async () => {
    setCoachTokenMeta("t");
    const fetchMock = vi.fn().mockResolvedValue({
      ok: true,
      status: 200,
      text: async () =>
        JSON.stringify({
          protocol: 1,
          min_client_version: "1.0.0",
          voices: ["af_sarah"],
        }),
    });
    vi.stubGlobal("fetch", fetchMock);

    await apiGet(PATH_API_V1_META);

    expect(fetchMock.mock.calls[0][0]).toBe(PATH_API_V1_META);
    const headers = fetchMock.mock.calls[0][1].headers as Headers;
    expect(headers.get("X-Coach-Token")).toBeNull();
  });

  it("login stores refresh token only in sessionStorage", async () => {
    vi.stubEnv("NEXT_PUBLIC_API_BASE", "https://api.example.com");
    const fetchMock = vi.fn().mockResolvedValue({
      ok: true,
      status: 200,
      text: async () =>
        JSON.stringify({
          access_token: "access-1",
          refresh_token: "refresh-1",
          expires_in: 900,
          token_type: "bearer",
        }),
    });
    vi.stubGlobal("fetch", fetchMock);

    await loginWithGoogleIdToken("id-token-value");

    expect(sessionStorage.getItem("coach.refresh")).toBe("refresh-1");
    expect(getAccessToken()).toBe("access-1");
    expect(fetchMock.mock.calls[0][0]).toBe("https://api.example.com/api/v1/auth/google");
  });

  it("fetchTurnAudio follows JSON signed url without auth headers", async () => {
    setCoachTokenMeta("abc");
    const wav = new Blob(["wav-bytes"], { type: "audio/wav" });
  const fetchMock = vi
      .fn()
      .mockResolvedValueOnce({
        ok: true,
        status: 200,
        headers: new Headers({ "content-type": "application/json" }),
        json: async () => ({ url: "https://cdn.example/audio.wav", expires_in: 60 }),
      })
      .mockResolvedValueOnce({
        ok: true,
        status: 200,
        blob: async () => wav,
      });
    vi.stubGlobal("fetch", fetchMock);

    const result = await fetchTurnAudio(4);
    expect(result).toBe(wav);
    const secondHeaders = (fetchMock.mock.calls[1][1] as RequestInit | undefined)?.headers;
    if (secondHeaders instanceof Headers) {
      expect(secondHeaders.get("Authorization")).toBeNull();
      expect(secondHeaders.get("X-Coach-Token")).toBeNull();
    }
  });
});

describe("readToken hosted build", () => {
  afterEach(() => {
    vi.unstubAllEnvs();
    resetTokenCacheForTests();
  });

  it("throws when hosted build is active", () => {
    vi.stubEnv("NEXT_PUBLIC_API_BASE", "https://api.example.com");
    setCoachTokenMeta("secret");
    expect(() => readToken()).toThrow(CoachTokenError);
  });
});
