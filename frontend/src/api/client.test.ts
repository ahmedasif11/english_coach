import { afterEach, describe, expect, it, vi } from "vitest";

import {
  ApiError,
  createSession,
  getHealth,
  getProfile,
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
          offline: true,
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
});
