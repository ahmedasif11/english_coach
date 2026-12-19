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
import 'package:english_coach_mobile/widgets/console_scaffold.dart';

void main() {
  testWidgets('selecting You tab reloads mastery', (tester) async {
  var masteryCalls = 0;
  final tokens = TokenStore()..setTokens(access: 'a', refresh: 'r');
  final api = ApiClient(
    tokens: tokens,
    baseUrl: 'https://coach.test',
    httpClient: MockClient((request) async {
      if (request.url.path == pathLearnerMastery) {
        masteryCalls += 1;
        return http.Response(
          jsonEncode([
            {
              'concept_id': 'gram.verb.tense',
              'title': 'Tense',
              'state': 'unassessed',
              'regressed': false,
              'card_reviewed': false,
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
      if (request.url.path == pathSessions) {
        return http.Response(jsonEncode({'sessions': []}), 200);
      }
      if (request.url.path == pathPlanToday) {
        return http.Response(jsonEncode({'items': []}), 200);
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

  await tester.pumpWidget(
    MaterialApp(home: ConsoleScaffold(appState: appState, initialIndex: 0)),
  );
  await tester.pumpAndSettle();
  final afterMount = masteryCalls;
  expect(afterMount, greaterThanOrEqualTo(1));

  await tester.tap(find.text('You'));
  await tester.pump();
  await tester.pumpAndSettle();
  expect(masteryCalls, greaterThan(afterMount));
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