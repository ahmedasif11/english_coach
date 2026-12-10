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
import 'package:english_coach_mobile/screens/today_screen.dart';

void main() {
  testWidgets('Today renders one cited reason', (tester) async {
    final plan = {
      'plan_date': '2026-12-10',
      'items': [
        {
          'id': 3,
          'activity': 'practice',
          'concept_id': 'gram.noun.articles',
          'title': 'Articles',
          'est_min': 10,
          'status': 'open',
          'reason': {
            'text': 'You missed small words before nouns on 2026-12-09.',
            'observation_id': 7,
          },
        },
      ],
    };
    final tokens = TokenStore()..setTokens(access: 'a', refresh: 'r');
    final api = ApiClient(
      tokens: tokens,
      baseUrl: 'https://coach.test',
      httpClient: MockClient((request) async {
        if (request.url.path == pathPlanToday) {
          return http.Response(jsonEncode(plan), 200);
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

    await tester.pumpWidget(MaterialApp(home: TodayScreen(appState: appState)));
    await tester.pumpAndSettle();

    expect(find.textContaining('You missed small words before nouns'), findsOneWidget);
    expect(find.textContaining('Reason:'), findsOneWidget);
    expect(find.widgetWithText(ElevatedButton, 'Accept'), findsOneWidget);
    expect(find.widgetWithText(OutlinedButton, 'Skip'), findsOneWidget);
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