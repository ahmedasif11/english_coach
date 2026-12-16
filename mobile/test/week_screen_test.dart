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
import 'package:english_coach_mobile/screens/week_screen.dart';

void main() {
  testWidgets('Week renders facts and prose', (tester) async {
    final tokens = TokenStore()..setTokens(access: 'a', refresh: 'r');
    final api = ApiClient(
      tokens: tokens,
      baseUrl: 'https://coach.test',
      httpClient: MockClient((request) async {
        if (request.url.path == pathSummaryWeek) {
          return http.Response(
            jsonEncode({
              'week_start': '2026-01-05',
              'facts': {
                'minutes': 12,
                'sessions': 2,
                'words': 200,
                'grammar_state_changes': [],
                'lexicon_kept': {'count': 1, 'lemmas': ['mitigate']},
                'lexicon_established': {'count': 0, 'lemmas': []},
                'top_grammar_category': null,
                'next_focus': null,
              },
              'prose': 'You spoke on two days this week.',
              'prose_source': 'template',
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

    await tester.pumpWidget(MaterialApp(home: WeekScreen(appState: appState)));
    await tester.pumpAndSettle();

    expect(find.textContaining('You spoke on two days'), findsOneWidget);
    expect(find.text('Sessions'), findsOneWidget);
    expect(find.text('2'), findsWidgets);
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