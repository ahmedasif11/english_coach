import 'dart:convert';

import 'package:flutter/material.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:http/http.dart' as http;
import 'package:http/testing.dart';
import 'package:english_coach_api/api_v1.dart';

import 'package:english_coach_mobile/api/api_client.dart';
import 'package:english_coach_mobile/api/token_store.dart';
import 'package:english_coach_mobile/app_state.dart';
import 'package:english_coach_mobile/audio/capture.dart';
import 'package:english_coach_mobile/audio/playback.dart';
import 'package:english_coach_mobile/screens/history_screen.dart';
import 'package:english_coach_mobile/screens/session_status_ui.dart';

void main() {
  group('sessionStatusUi', () {
    test('analyzed shows Complete not Analysing', () {
      final ui = sessionStatusUi('analyzed');
      expect(ui.label, 'Complete');
      expect(ui.label, isNot('Analysing'));
      expect(ui.icon, Icons.check_circle_outline);
    });

    test('analyzing shows Analysing', () {
      expect(sessionStatusUi('analyzing').label, 'Analysing');
    });

    test('ended shows Ended not Analysing', () {
      expect(sessionStatusUi('ended').label, 'Ended');
      expect(sessionStatusUi('ended').label, isNot('Analysing'));
    });
  });

  testWidgets('History row shows Complete for analyzed session', (tester) async {
    final tokens = TokenStore()..setTokens(access: 'a', refresh: 'r');
    final api = ApiClient(
      tokens: tokens,
      baseUrl: 'https://coach.test',
      httpClient: MockClient((request) async {
        if (request.url.path == pathSessions) {
          return http.Response(
            jsonEncode({
              'sessions': [
                {
                  'id': 14,
                  'started_at': '2026-12-18T10:00:00Z',
                  'mode': 'talk',
                  'status': 'analyzed',
                },
              ],
            }),
            200,
          );
        }
        return http.Response('{}', 404);
      }),
    );
    final appState = AppState(
      tokenStore: tokens,
      apiClient: api,
      capture: _FakeCapture(),
      playback: _FakePlayback(),
    );

    await tester.pumpWidget(MaterialApp(home: HistoryScreen(appState: appState)));
    await tester.pumpAndSettle();

    expect(find.text('Complete'), findsOneWidget);
    expect(find.text('Analysing'), findsNothing);
  });
}

class _FakeCapture implements PcmCapture {
  @override
  Future<bool> start({void Function(List<int> frame)? onFrame}) async => false;

  @override
  Future<void> stop() async {}
}

class _FakePlayback implements PcmPlayback {
  @override
  int get queuedChunkCount => 0;

  @override
  bool get isPlaying => false;

  @override
  Future<void> clear() async {}

  @override
  Future<void> dispose() async {}

  @override
  Future<void> enqueuePcm(List<int> pcm, {required int sampleRate}) async {}
}