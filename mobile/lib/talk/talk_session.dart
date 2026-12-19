import 'dart:async';
import 'dart:convert';

import 'package:flutter/foundation.dart';
import 'package:stream_channel/stream_channel.dart';
import 'package:web_socket_channel/web_socket_channel.dart';

import '../api/api_client.dart';
import '../config/api_config.dart';
import '../audio/capture.dart';
import '../audio/pcm.dart';
import '../audio/playback.dart';

typedef WsConnector = StreamChannel<dynamic> Function(Uri uri, Iterable<String> protocols);

const _noResumeCloseCodes = {1000, 4409, 1003, 1008};

class CaptionLine {
  CaptionLine({
    required this.turn,
    required this.role,
    required this.text,
    this.corrected,
    this.note,
    this.explanation,
  });
  final int turn;
  final String role;
  final String text;
  final String? corrected;
  final String? note;
  final String? explanation;
}

class TalkSession extends ChangeNotifier {
  TalkSession({
    required this.api,
    required this.playback,
    this.capture,
    WsConnector? connect,
  }) : _connect = connect ?? _defaultConnect;

  final ApiClient api;
  final PcmPlayback playback;
  final PcmCapture? capture;
  final WsConnector _connect;

  StreamChannel<dynamic>? _channel;
  StreamSubscription<dynamic>? _subscription;

  final List<String> textFramesSent = [];
  final List<List<int>> binaryFramesSent = [];

  String serverState = 'idle';
  bool helloOk = false;
  bool handsFree = true;
  bool pttPressed = false;
  bool userEnded = false;
  bool replaying = false;
  bool resumeAttempted = false;
  int highestCoachTurn = 0;

  final List<CaptionLine> captions = [];
  final Map<int, String> _coachPartial = {};

  String? socketError;
  int lastCloseCode = 1000;
  int? analysisJobId;
  int? analysisProgressPct;
  bool reviewReady = false;
  int? sessionId;
  String? sessionWsUrl;

  int get playbackHold =>
      playback.queuedChunkCount + (playback.isPlaying ? 1 : 0);

  static StreamChannel<dynamic> _defaultConnect(Uri uri, Iterable<String> protocols) {
    return WebSocketChannel.connect(uri, protocols: protocols);
  }

  Map<String, dynamic> helloPayload({int? resumeAfter}) => {
        't': 'hello',
        'v': 1,
        'audio_in': 'pcm16_16k',
        'audio_out': ['pcm16_24k'],
        'resume_after': resumeAfter,
      };

  void sendJson(Map<String, dynamic> obj) {
    final text = jsonEncode(obj);
    textFramesSent.add(text);
    _channel?.sink.add(text);
  }

  Future<void> startAndConnect({
    int? resumeAfter,
    Map<String, dynamic>? existingSession,
    String mode = 'conversation',
    String? scenarioId,
    String? level,
    String? promptId,
    int? durationS,
    String? replaceActive,
  }) async {
    userEnded = false;
    resumeAttempted = false;
    helloOk = false;
    replaying = resumeAfter != null;
    highestCoachTurn = resumeAfter ?? 0;
    lastCloseCode = 1000;
    socketError = null;
    analysisJobId = null;
    analysisProgressPct = null;
    reviewReady = false;
    captions.clear();
    _coachPartial.clear();
    textFramesSent.clear();
    binaryFramesSent.clear();
    await playback.clear();

    final Map<String, dynamic> session;
    if (existingSession != null) {
      session = existingSession;
    } else {
      session = await api.createSession(
        mode: mode,
        scenarioId: scenarioId,
        level: level,
        promptId: promptId,
        durationS: durationS,
        replaceActive: replaceActive,
      );
    }
    sessionId = session['id'] as int;
    final wsUrl = session['ws_url'] as String;
    sessionWsUrl = wsUrl;
    final assignedId = sessionId!;
    try {
      final ticket = (await api.fetchWsTicket())['ticket'] as String;
      await _openSocket(wsUrl, ticket, resumeAfter: resumeAfter);
    } catch (error, stackTrace) {
      try {
        await api.endSession(assignedId);
      } catch (_) {}
      Error.throwWithStackTrace(error, stackTrace);
    }
  }

  Future<void> _openSocket(String wsUrl, String ticket, {int? resumeAfter}) async {
    final uri = Uri.parse(ApiConfig.resolveWsUrl(wsUrl));
    _channel = _connect(uri, wsProtocols(ticket));
    _subscription = _channel!.stream.listen(
      _onMessage,
      onDone: _onDone,
      onError: (_) => socketError ??= 'WebSocket error.',
    );
    sendJson(helloPayload(resumeAfter: resumeAfter));
  }

  void _onMessage(dynamic event) {
    if (event is String) {
      _handleJson(jsonDecode(event) as Map<String, dynamic>);
    } else if (event is List<int>) {
      _handleBinary(event);
    }
  }

  void _handleJson(Map<String, dynamic> parsed) {
    final t = parsed['t'];
    if (t == 'state' && parsed['v'] is String) {
      serverState = parsed['v'] as String;
      notifyListeners();
      return;
    }
    if (t == 'asr' && parsed['text'] is String && parsed['turn'] is int) {
      final turn = parsed['turn'] as int;
      captions.removeWhere((c) => c.role == 'learner' && c.turn == turn);
      captions.add(CaptionLine(turn: turn, role: 'learner', text: parsed['text'] as String));
      notifyListeners();
      return;
    }
    if (t == 'coach' && parsed['delta'] is String && parsed['turn'] is int) {
      final turn = parsed['turn'] as int;
      if (turn > highestCoachTurn) {
        highestCoachTurn = turn;
      }
      final next = (_coachPartial[turn] ?? '') + (parsed['delta'] as String);
      _coachPartial[turn] = next;
      captions.removeWhere((c) => c.role == 'coach' && c.turn == turn);
      captions.add(CaptionLine(turn: turn, role: 'coach', text: next));
      notifyListeners();
      return;
    }
    if (t == 'coach_done' && parsed['turn'] is int) {
      _coachPartial.remove(parsed['turn'] as int);
      return;
    }
    if (t == 'correction' &&
        parsed['turn'] is int &&
        parsed['original'] is String &&
        parsed['corrected'] is String) {
      final turn = parsed['turn'] as int;
      captions.removeWhere((c) => c.role == 'correction' && c.turn == turn);
      captions.add(
        CaptionLine(
          turn: turn,
          role: 'correction',
          text: parsed['original'] as String,
          corrected: parsed['corrected'] as String,
          note: parsed['note'] as String?,
          explanation: parsed['explanation'] as String?,
        ),
      );
      notifyListeners();
      return;
    }
    if (t == 'hello_ok') {
      helloOk = true;
      replaying = false;
      sendJson({'t': 'mode', 'handsfree': handsFree});
      unawaited(_startCaptureIfNeeded());
      notifyListeners();
      return;
    }
    if (t == 'error') {
      socketError =
          '${parsed['code'] ?? 'ERROR'}: ${parsed['message'] ?? 'Error'}';
      notifyListeners();
      return;
    }
    if (t == 'analysis') {
      if (parsed['job'] is int) {
        analysisJobId = parsed['job'] as int;
      }
      if (parsed['progress'] is num) {
        final p = (parsed['progress'] as num).toDouble();
        analysisProgressPct = (p * 100).round();
        if (p >= 1 && userEnded) {
          reviewReady = true;
        }
      }
      notifyListeners();
    }
  }

  void _handleBinary(List<int> data) {
    final chunk = parseV1AudioBinary(data);
    if (chunk == null) {
      return;
    }
    if (replaying) {
      return;
    }
    unawaited(
      playback.enqueuePcm(chunk.pcm, sampleRate: pcm16_24kSampleRate),
    );
  }

  Future<void> _startCaptureIfNeeded() async {
    final cap = capture;
    if (cap == null || !helloOk) {
      return;
    }
    final ok = await cap.start(onFrame: maybeSendCaptureFrame);
    if (!ok) {
      sendJson({'t': 'text'});
    }
  }

  @visibleForTesting
  void maybeSendCaptureFrame(List<int> frame) {
    if (frame.length != frameBytes) {
      return;
    }
    final gate = isUplinkGateOpen(playbackHold, serverState);
    final maySend = handsFree ? gate : pttPressed && gate;
    if (!maySend || !helloOk) {
      return;
    }
    binaryFramesSent.add(frame);
    _channel?.sink.add(frame);
  }

  void setHandsFree(bool value) {
    handsFree = value;
    if (!value) {
      pttPressed = false;
    }
    sendJson({'t': 'mode', 'handsfree': value});
    notifyListeners();
  }

  void setPtt(bool on) {
    if (handsFree) {
      return;
    }
    pttPressed = on;
    sendJson({'t': 'ptt', 'on': on});
    notifyListeners();
  }

  void sendText(String text) {
    sendJson({'t': 'text', 'text': text});
  }

  void endSession() {
    userEnded = true;
    sendJson({'t': 'end'});
    unawaited(capture?.stop());
    unawaited(playback.clear());
    notifyListeners();
  }

  void endTurn() {
    sendJson({'t': 'end_turn'});
  }

  void noteCloseCode(int code) {
    lastCloseCode = code;
  }

  Future<void> _onDone() async {
    final code = lastCloseCode;
    unawaited(capture?.stop());
    if (userEnded || _noResumeCloseCodes.contains(code)) {
      return;
    }
    if (resumeAttempted) {
      socketError ??= 'closed ($code)';
      return;
    }
    if (highestCoachTurn <= 0) {
      socketError ??= 'closed ($code)';
      return;
    }
    resumeAttempted = true;
    replaying = true;
    helloOk = false;
    await playback.clear();
    try {
      final ticketBody = await api.fetchWsTicket();
      final ticket = ticketBody['ticket'] as String;
      final wsUrl = sessionWsUrl;
      if (wsUrl == null || wsUrl.isEmpty) {
        socketError ??= 'closed ($code)';
        return;
      }
      final uri = Uri.parse(ApiConfig.resolveWsUrl(wsUrl));
      lastCloseCode = 1000;
      _channel = _connect(uri, wsProtocols(ticket));
      _subscription = _channel!.stream.listen(
        _onMessage,
        onDone: () {
          if (!userEnded && lastCloseCode != 1000) {
            socketError ??= 'closed after resume';
          }
        },
        onError: (_) => socketError ??= 'WebSocket error after resume.',
      );
      sendJson(helloPayload(resumeAfter: highestCoachTurn));
    } catch (_) {
      socketError ??= 'Resume failed';
    }
  }

  Future<void> shutdown() async {
    await _subscription?.cancel();
    await _channel?.sink.close();
    await capture?.stop();
    await playback.dispose();
  }

  @override
  void dispose() {
    unawaited(shutdown());
    super.dispose();
  }

  bool get shouldBlockCaptureDuringPlayback =>
      !isUplinkGateOpen(playbackHold, 'listening');
}