import 'dart:convert';

import 'package:flutter_test/flutter_test.dart';
import 'package:http/http.dart' as http;
import 'package:http/testing.dart';
import 'package:english_coach_api/api_v1.dart';

import 'package:english_coach_mobile/api/api_client.dart';
import 'package:english_coach_mobile/api/api_errors.dart';
import 'package:english_coach_mobile/api/token_store.dart';
import 'package:english_coach_mobile/audio/pcm.dart';
import 'package:english_coach_mobile/talk/talk_session.dart';

import 'fakes.dart';

void main() {
  const base = 'https://coach.test';

  ApiClient makeApi({void Function(Map<String, dynamic> body)? onCreate}) {
    var ticketCalls = 0;
    final tokens = TokenStore()..setTokens(access: 'access', refresh: 'refresh');
    return ApiClient(
      tokens: tokens,
      baseUrl: base,
      httpClient: MockClient((request) async {
        if (request.url.path == pathSessions && request.method == 'POST') {
          if (request.body != null) {
            onCreate?.call(jsonDecode(request.body!) as Map<String, dynamic>);
          }
          return http.Response(
            jsonEncode({
              'id': 1,
              'ws_url': '/ws/v1/session/1',
            }),
            200,
          );
        }
        if (request.url.path == pathAuthWsTicket) {
          ticketCalls++;
          return http.Response(jsonEncode({'ticket': 'ticket-$ticketCalls', 'expires_in': 60}), 200);
        }
        return http.Response('{}', 404);
      }),
    );
  }

  setUp(FakeWsHarness.reset);

  test('endTurn sends end_turn frame', () {
    final talk = TalkSession(
      api: makeApi(),
      playback: FakePlayback(),
      connect: FakeWsHarness.connect,
    );
    talk.endTurn();
    expect(talk.textFramesSent.single, contains('"t":"end_turn"'));
  });

  test('guided_talk create body uses guided_talk mode only', () async {
    Map<String, dynamic>? created;
    final talk = TalkSession(
      api: makeApi(onCreate: (b) => created = b),
      playback: FakePlayback(),
      connect: FakeWsHarness.connect,
    );
    await talk.startAndConnect(mode: 'guided_talk');
    expect(created?['mode'], 'guided_talk');
    expect(created?.containsKey('prompt_id'), isFalse);
    expect(created?.containsKey('scenario_id'), isFalse);
  });

  test('correction frame adds caption with original and corrected', () async {
    final talk = TalkSession(
      api: makeApi(),
      playback: FakePlayback(),
      connect: FakeWsHarness.connect,
    );
    await talk.startAndConnect();
    FakeWsHarness.serverSend(
      jsonEncode({
        't': 'correction',
        'turn': 1,
        'original': 'I goed there',
        'corrected': 'I went there',
        'note': '"goed" → "went"',
        'explanation': 'Use the past tense for something that already happened.',
      }),
    );
    await Future<void>.delayed(Duration.zero);
    expect(talk.captions, hasLength(1));
    expect(talk.captions.first.role, 'correction');
    expect(talk.captions.first.text, 'I goed there');
    expect(talk.captions.first.corrected, 'I went there');
    expect(talk.captions.first.note, '"goed" → "went"');
    expect(
      talk.captions.first.explanation,
      'Use the past tense for something that already happened.',
    );
  });

  test('unknown ws frame is ignored', () async {
    final talk = TalkSession(
      api: makeApi(),
      playback: FakePlayback(),
      connect: FakeWsHarness.connect,
    );
    await talk.startAndConnect();
    FakeWsHarness.serverSend(jsonEncode({'t': 'future_frame', 'n': 1}));
    await Future<void>.delayed(Duration.zero);
    expect(talk.captions, isEmpty);
    expect(talk.socketError, isNull);
  });

  test('timed_talk create body includes prompt and duration', () async {
    Map<String, dynamic>? created;
    final talk = TalkSession(
      api: makeApi(onCreate: (b) => created = b),
      playback: FakePlayback(),
      connect: FakeWsHarness.connect,
    );
    await talk.startAndConnect(
      mode: 'timed_talk',
      promptId: 'tt.opinion',
      durationS: 90,
    );
    expect(created?['mode'], 'timed_talk');
    expect(created?['prompt_id'], 'tt.opinion');
    expect(created?['duration_s'], 90);
  });

  test('hello is the first text frame and mode follows hello_ok', () async {
    final playback = FakePlayback();
    final talk = TalkSession(
      api: makeApi(),
      playback: playback,
      connect: FakeWsHarness.connect,
    );
    await talk.startAndConnect();
    expect(talk.textFramesSent.first, contains('"t":"hello"'));
    FakeWsHarness.serverSend(jsonEncode({
      't': 'hello_ok',
      'audio_out': 'pcm16_24k',
      'session_state': {'status': 'active'},
    }));
    await Future<void>.delayed(Duration.zero);
    expect(talk.textFramesSent.any((s) => s.contains('"t":"mode"')), isTrue);
  });

  test('nine-byte header is stripped and rest plays at 24 kHz', () async {
    final playback = FakePlayback();
    final talk = TalkSession(
      api: makeApi(),
      playback: playback,
      connect: FakeWsHarness.connect,
    );
    await talk.startAndConnect();
    FakeWsHarness.serverSend(jsonEncode({'t': 'hello_ok', 'audio_out': 'pcm16_24k'}));
    final pcm = [9, 8, 7, 6, 5, 4];
    final packet = <int>[
      1,
      0,
      0,
      0,
      2,
      0,
      0,
      0,
      0,
      ...pcm,
    ];
    FakeWsHarness.serverSend(packet);
    await Future<void>.delayed(Duration.zero);
    expect(playback.played, hasLength(1));
    expect(playback.played.first, pcm);
  });

  test('outbound capture frames are 640 bytes and not sent during playback', () {
    final playback = FakePlayback()..setHold(queued: 1, playing: false);
    final talk = TalkSession(
      api: makeApi(),
      playback: playback,
      connect: FakeWsHarness.connect,
    );
    talk.helloOk = true;
    talk.serverState = 'listening';
    final frame = List<int>.filled(frameBytes, 1);
    talk.maybeSendCaptureFrame(frame);
    expect(talk.binaryFramesSent, isEmpty);

    playback.setHold(queued: 0, playing: false);
    talk.maybeSendCaptureFrame(frame);
    expect(talk.binaryFramesSent.single, hasLength(640));
  });

  test('ticket failure after create ends the session', () async {
    var endCalled = false;
    final tokens = TokenStore()..setTokens(access: 'access', refresh: 'refresh');
    final api = ApiClient(
      tokens: tokens,
      baseUrl: base,
      httpClient: MockClient((request) async {
        if (request.url.path == pathSessions && request.method == 'POST') {
          return http.Response(
            jsonEncode({'id': 9, 'ws_url': '/ws/v1/session/9'}),
            201,
          );
        }
        if (request.url.path == pathAuthWsTicket) {
          return http.Response('{"error":{"code":"X","message":"fail"}}', 500);
        }
        if (request.url.path == '/api/v1/sessions/9/end' && request.method == 'POST') {
          endCalled = true;
          return http.Response(
            jsonEncode({'session_id': 9, 'status': 'analyzing', 'job_id': 1}),
            200,
          );
        }
        return http.Response('{}', 404);
      }),
    );
    final talk = TalkSession(
      api: api,
      playback: FakePlayback(),
      connect: FakeWsHarness.connect,
    );
    await expectLater(talk.startAndConnect(), throwsA(isA<ApiException>()));
    expect(endCalled, isTrue);
    expect(FakeWsHarness.connectUris, isEmpty);
  });

  test('after coach turn 3 and unexpected close, next hello has resume_after 3 once', () async {
    final playback = FakePlayback();
    final talk = TalkSession(
      api: makeApi(),
      playback: playback,
      connect: FakeWsHarness.connect,
    );
    await talk.startAndConnect();
    FakeWsHarness.serverSend(jsonEncode({'t': 'coach', 'delta': 'Hi', 'turn': 3}));
    talk.noteCloseCode(1006);
    FakeWsHarness.serverClose();
    await Future<void>.delayed(const Duration(milliseconds: 10));
    final resumeHellos = talk.textFramesSent.where((s) => s.contains('resume_after'));
    expect(resumeHellos.length, greaterThanOrEqualTo(1));
    expect(resumeHellos.last, contains('"resume_after":3'));
    expect(FakeWsHarness.connectUris.length, 2);
    expect(
      FakeWsHarness.connectUris.last.path,
      FakeWsHarness.connectUris.first.path,
    );

    talk.noteCloseCode(1006);
    FakeWsHarness.serverClose();
    await Future<void>.delayed(const Duration(milliseconds: 10));
    final resumeCount = talk.textFramesSent.where((s) => s.contains('"resume_after":3')).length;
    expect(resumeCount, 1);
    expect(talk.socketError, isNotNull);
  });
}