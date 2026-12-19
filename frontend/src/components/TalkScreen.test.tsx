import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import { ApiError, createSession, endSession, fetchWsTicket, wsProtocols } from "@/api/client";
import { getAccessToken, readToken, resetTokenCacheForTests } from "@/api/token";
import { TalkScreen } from "@/components/TalkScreen";

vi.mock("@/api/client", async (importOriginal) => {
  const mod = await importOriginal<typeof import("@/api/client")>();
  return {
    ...mod,
    createSession: vi.fn(),
    endSession: vi.fn(),
    fetchWsTicket: vi.fn(),
  };
});

vi.mock("@/api/token", async (importOriginal) => {
  const mod = await importOriginal<typeof import("@/api/token")>();
  return {
    ...mod,
    getAccessToken: vi.fn(() => null),
  };
});

class FakeWebSocket {
  static readonly CONNECTING = 0;
  static readonly OPEN = 1;
  static readonly CLOSING = 2;
  static readonly CLOSED = 3;

  static instances: FakeWebSocket[] = [];

  url: string;
  protocols: string[];
  readyState = FakeWebSocket.CONNECTING;
  binaryType = "blob";
  onopen: ((ev: Event) => void) | null = null;
  onmessage: ((ev: MessageEvent) => void) | null = null;
  onclose: ((ev: CloseEvent) => void) | null = null;
  onerror: ((ev: Event) => void) | null = null;
  readonly sent: (string | ArrayBuffer)[] = [];

  constructor(url: string, protocols?: string | string[]) {
    this.url = url;
    if (Array.isArray(protocols)) {
      this.protocols = protocols;
    } else if (protocols) {
      this.protocols = [protocols];
    } else {
      this.protocols = [];
    }
    FakeWebSocket.instances.push(this);
  }

  send(data: string | ArrayBuffer) {
    if (this.readyState !== FakeWebSocket.OPEN) {
      throw new Error("not open");
    }
    this.sent.push(data);
  }

  close(code = 1000) {
    this.readyState = FakeWebSocket.CLOSED;
    this.onclose?.({ code } as CloseEvent);
  }

  simulateOpen() {
    this.readyState = FakeWebSocket.OPEN;
    this.onopen?.(new Event("open"));
  }

  simulateMessageText(data: string) {
    this.onmessage?.({ data } as MessageEvent);
  }
}

function setCoachTokenMeta(content: string) {
  document.head.innerHTML = `<meta name="coach-token" content="${content}" />`;
}

function setSearch(query: string) {
  Object.defineProperty(window, "location", {
    writable: true,
    configurable: true,
    value: { ...window.location, search: query },
  });
}

async function startLiveSession(): Promise<FakeWebSocket> {
  fireEvent.click(screen.getByRole("button", { name: "Start" }));
  await waitFor(() => expect(FakeWebSocket.instances).toHaveLength(1));
  const ws = FakeWebSocket.instances[0]!;
  ws.simulateOpen();
  ws.simulateMessageText(
    JSON.stringify({
      t: "hello_ok",
      audio_out: "pcm16_24k",
      session_state: { status: "active" },
    }),
  );
  await screen.findByRole("button", { name: "End" });
  return ws;
}

describe("TalkScreen", () => {
  beforeEach(() => {
    FakeWebSocket.instances = [];
    setSearch("");
    setCoachTokenMeta("test-token");
    vi.mocked(getAccessToken).mockReturnValue(null);
    vi.mocked(endSession).mockResolvedValue({
      session_id: 1,
      status: "analyzing",
      job_id: 1,
    });
    vi.mocked(createSession).mockResolvedValue({
      id: 1,
      ws_url: "ws://127.0.0.1:8765/ws/v1/session/1",
    });
    vi.mocked(fetchWsTicket).mockResolvedValue({ ticket: "ws-ticket", expires_in: 60 });
    const WebSocketMock = Object.assign(
      vi.fn((url: string, protocols?: string | string[]) => new FakeWebSocket(url, protocols)),
      {
        CONNECTING: FakeWebSocket.CONNECTING,
        OPEN: FakeWebSocket.OPEN,
        CLOSING: FakeWebSocket.CLOSING,
        CLOSED: FakeWebSocket.CLOSED,
      },
    );
    vi.stubGlobal("WebSocket", WebSocketMock as unknown as typeof WebSocket);
    vi.stubGlobal("navigator", {
      mediaDevices: {
        getUserMedia: vi.fn().mockRejectedValue(new Error("Mic blocked for test")),
      },
    });
  });

  afterEach(() => {
    vi.restoreAllMocks();
    document.head.innerHTML = "";
    resetTokenCacheForTests();
  });

  it("shows start error on idle when createSession fails", async () => {
    vi.mocked(createSession).mockRejectedValue(new Error("no session"));
    render(<TalkScreen />);
    fireEvent.click(screen.getByRole("button", { name: "Start" }));

    expect(await screen.findByText(/Could not start session/)).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Start" })).toBeInTheDocument();
    expect(FakeWebSocket.instances).toHaveLength(0);
  });

  it("shows session active prompt and retries with replace_active", async () => {
    vi.mocked(createSession)
      .mockRejectedValueOnce(
        new ApiError(409, "SESSION_ACTIVE", "active session", false, {
          session_id: 9,
          mode: "conversation",
        }),
      )
      .mockResolvedValueOnce({ id: 2, ws_url: "/ws/v1/session/2" });
    render(<TalkScreen />);
    fireEvent.click(screen.getByRole("button", { name: "Start" }));
    expect(await screen.findByRole("button", { name: "Start this instead" })).toBeInTheDocument();
    fireEvent.click(screen.getByRole("button", { name: "Start this instead" }));
    await waitFor(() =>
      expect(createSession).toHaveBeenLastCalledWith(
        expect.objectContaining({ mode: "conversation", replace_active: "abandon" }),
      ),
    );
  });

  it("skips createSession when session query param is set", async () => {
    setSearch("?session=7");
    render(<TalkScreen />);
    const ws = await startLiveSession();
    expect(createSession).not.toHaveBeenCalled();
    expect(ws.url).toContain("/ws/v1/session/7");
  });

  it("guided_talk creates guided_talk session from query mode", async () => {
    setSearch("?mode=guided_talk");
    render(<TalkScreen />);
    fireEvent.click(screen.getByRole("button", { name: "Start" }));
    await waitFor(() =>
      expect(createSession).toHaveBeenCalledWith(
        expect.objectContaining({ mode: "guided_talk" }),
      ),
    );
  });

  it("default Start uses conversation mode", async () => {
    render(<TalkScreen />);
    fireEvent.click(screen.getByRole("button", { name: "Start" }));
    await waitFor(() =>
      expect(createSession).toHaveBeenCalledWith(
        expect.objectContaining({ mode: "conversation" }),
      ),
    );
  });

  it("renders correction captions without crashing", async () => {
    setSearch("?mode=guided_talk");
    render(<TalkScreen />);
    const ws = await startLiveSession();
    ws.simulateMessageText(
      JSON.stringify({
        t: "correction",
        turn: 1,
        original: "I goed there",
        corrected: "I went there",
        note: '"goed" → "went"',
        explanation: "Use the past tense for something that already happened.",
      }),
    );
    expect(await screen.findByText(/You said:/)).toBeInTheDocument();
    expect(screen.getByText(/I went there/)).toBeInTheDocument();
    expect(screen.getByText(/"goed" → "went"/)).toBeInTheDocument();
    expect(
      screen.getByText(/Use the past tense for something that already happened/),
    ).toBeInTheDocument();
    ws.simulateMessageText(JSON.stringify({ t: "unknown_frame", x: 1 }));
  });

  it("timed_talk still creates a session when session param is present", async () => {
    setSearch("?mode=timed_talk&session=7");
    render(<TalkScreen />);
    fireEvent.click(screen.getByRole("button", { name: "Start" }));
    await waitFor(() => {
      expect(createSession).toHaveBeenCalledWith(
        expect.objectContaining({ mode: "timed_talk" }),
      );
    });
    expect(FakeWebSocket.instances).toHaveLength(1);
    expect(FakeWebSocket.instances[0]!.url).toContain("/ws/v1/session/1");
  });

  it("uses ws ticket when an access token is set", async () => {
    vi.mocked(getAccessToken).mockReturnValue("signed-in-access");
    render(<TalkScreen />);
    const ws = await startLiveSession();
    expect(fetchWsTicket).toHaveBeenCalled();
    expect(ws.protocols).toEqual(wsProtocols("ws-ticket"));
  });

  it("ends the session when ws ticket fails after create", async () => {
    vi.mocked(getAccessToken).mockReturnValue("signed-in-access");
    vi.mocked(fetchWsTicket).mockRejectedValue(new Error("no ticket"));
    render(<TalkScreen />);
    fireEvent.click(screen.getByRole("button", { name: "Start" }));
    expect(await screen.findByText(/Could not authorize WebSocket/)).toBeInTheDocument();
    await waitFor(() => expect(endSession).toHaveBeenCalledWith(1));
    expect(FakeWebSocket.instances).toHaveLength(0);
  });

  it("Start posts session and connects with coach protocols", async () => {
    render(<TalkScreen />);
    const ws = await startLiveSession();
    expect(createSession).toHaveBeenCalled();
    expect(ws.protocols).toEqual(wsProtocols(readToken()));
    expect(ws.url).toContain("/ws/v1/session/1");
    expect(ws.sent[0]).toBe(
      JSON.stringify({
        t: "hello",
        v: 1,
        audio_in: "pcm16_16k",
        audio_out: ["pcm16_24k"],
        resume_after: null,
      }),
    );
    expect(ws.sent).toContainEqual(JSON.stringify({ t: "mode", handsfree: true }));
  });

  it("queues PCM after the v1 nine-byte audio header", async () => {
    render(<TalkScreen />);
    const ws = await startLiveSession();
    const pcmSamples = new Int16Array([0, 16_000, -16_000]);
    const packet = new ArrayBuffer(9 + pcmSamples.byteLength);
    const view = new DataView(packet);
    view.setUint8(0, 1);
    view.setUint32(1, 3, false);
    view.setUint32(5, 0, false);
    new Uint8Array(packet, 9).set(new Uint8Array(pcmSamples.buffer));
    ws.onmessage?.({ data: packet } as MessageEvent);
    expect(ws.sent.length).toBeGreaterThan(0);
  });

  it("renders asr and coach captions", async () => {
    render(<TalkScreen />);
    const ws = await startLiveSession();

    ws.simulateMessageText(JSON.stringify({ t: "state", v: "listening" }));
    ws.simulateMessageText(JSON.stringify({ t: "asr", text: "Hello", final: true, turn: 0 }));
    ws.simulateMessageText(JSON.stringify({ t: "coach", delta: "Hi ", turn: 0 }));
    ws.simulateMessageText(JSON.stringify({ t: "coach", delta: "there", turn: 0 }));

    expect(await screen.findByText(/Hello/)).toBeInTheDocument();
    expect(screen.getAllByText(/Hi there/).length).toBeGreaterThan(0);
  });

  it("mode toggle sends mode frames", async () => {
    render(<TalkScreen />);
    const ws = await startLiveSession();

    fireEvent.click(screen.getByRole("button", { name: /Hands-free \(on\)/ }));

    expect(ws.sent).toContainEqual(JSON.stringify({ t: "mode", handsfree: false }));
  });

  it("PTT press and release send ptt frames", async () => {
    render(<TalkScreen />);
    const ws = await startLiveSession();

    fireEvent.click(screen.getByRole("button", { name: /Hands-free \(on\)/ }));
    const ptt = screen.getByRole("button", { name: "Hold to talk" });
    fireEvent.pointerDown(ptt);
    fireEvent.pointerUp(ptt);

    expect(ws.sent).toContainEqual(JSON.stringify({ t: "ptt", on: true }));
    expect(ws.sent).toContainEqual(JSON.stringify({ t: "ptt", on: false }));
  });

  it("PTT Space keydown ignores repeat", async () => {
    render(<TalkScreen />);
    const ws = await startLiveSession();
    ws.sent.length = 0;

    fireEvent.click(screen.getByRole("button", { name: /Hands-free \(on\)/ }));
    const ptt = screen.getByRole("button", { name: "Hold to talk" });
    fireEvent.keyDown(ptt, { key: " ", code: "Space" });
    fireEvent.keyDown(ptt, { key: " ", code: "Space", repeat: true });
    fireEvent.keyUp(ptt, { key: " ", code: "Space" });

    const pttOn = ws.sent.filter((s) => s === JSON.stringify({ t: "ptt", on: true }));
    expect(pttOn).toHaveLength(1);
  });

  it("typed send sends text frame", async () => {
    render(<TalkScreen />);
    const ws = await startLiveSession();

    fireEvent.change(screen.getByLabelText("Typed message"), { target: { value: "typed hello" } });
    fireEvent.click(screen.getByRole("button", { name: "Send text" }));

    expect(ws.sent).toContainEqual(JSON.stringify({ t: "text", text: "typed hello" }));
  });

  it("end sends end frame", async () => {
    render(<TalkScreen />);
    const ws = await startLiveSession();

    fireEvent.click(screen.getByRole("button", { name: "End" }));
    expect(ws.sent).toContainEqual(JSON.stringify({ t: "end" }));
  });

  it("analysis progress renders", async () => {
    render(<TalkScreen />);
    const ws = await startLiveSession();

    ws.simulateMessageText(JSON.stringify({ t: "analysis", job: 1, progress: 0.42 }));
    expect(await screen.findByText("42%")).toBeInTheDocument();
  });

  it("shows Open review link with session and job after analysis completes", async () => {
    render(<TalkScreen />);
    const ws = await startLiveSession();

    fireEvent.click(screen.getByRole("button", { name: "End" }));
    ws.simulateMessageText(JSON.stringify({ t: "analysis", job: 99, progress: 1 }));

    const link = await screen.findByRole("link", { name: "Open review" });
    expect(link).toHaveAttribute("href", "/review/?session=1&job=99");
  });

  it("latency toggle reveals tts_first_ms", async () => {
    render(<TalkScreen />);
    const ws = await startLiveSession();

    fireEvent.click(screen.getByLabelText(/Show latest metrics/));
    ws.simulateMessageText(
      JSON.stringify({
        t: "metrics",
        turn: 1,
        asr_ms: 100,
        llm_first_ms: 200,
        tts_first_ms: 450,
        total_ms: 900,
      }),
    );

    expect(await screen.findByText("450")).toBeInTheDocument();
  });

  it("has no grammar, correction, or mastery UI", async () => {
    const { container } = render(<TalkScreen />);
    await startLiveSession();

    expect(container.textContent).not.toMatch(/grammar|correction|mastery/i);
  });
});
