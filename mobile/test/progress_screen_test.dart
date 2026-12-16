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
import 'package:english_coach_mobile/screens/progress_screen.dart';

void main() {
  testWidgets('Progress renders the four mastery state names', (tester) async {
    final tokens = TokenStore()..setTokens(access: 'a', refresh: 'r');
    final api = ApiClient(
      tokens: tokens,
      baseUrl: 'https://coach.test',
      httpClient: MockClient((request) async {
        if (request.url.path == pathLearnerMastery) {
          return http.Response(
            jsonEncode([
              {
                'concept_id': 'gram.noun.articles',
                'title': 'Articles',
                'state': 'unassessed',
                'regressed': false,
                'card_reviewed': false,
              },
              {
                'concept_id': 'gram.verb.tense',
                'title': 'Tense',
                'state': 'needs_practice',
                'regressed': false,
                'card_reviewed': true,
              },
              {
                'concept_id': 'gram.clause',
                'title': 'Clauses',
                'state': 'improving',
                'regressed': false,
                'card_reviewed': true,
              },
              {
                'concept_id': 'gram.word.order',
                'title': 'Word order',
                'state': 'mastered',
                'regressed': false,
                'card_reviewed': true,
              },
            ]),
            200,
          );
        }
        if (request.url.path == pathLearnerMetrics) {
          return http.Response(
            jsonEncode({'practice_minutes': 0, 'sessions': []}),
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

    await tester.pumpWidget(MaterialApp(home: ProgressScreen(appState: appState)));
    await tester.pumpAndSettle();

    expect(find.text('Unassessed'), findsOneWidget);
    expect(find.text('Needs practice'), findsOneWidget);
    expect(find.text('Improving'), findsOneWidget);
    expect(find.text('Mastered'), findsOneWidget);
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