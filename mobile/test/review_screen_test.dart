import 'dart:convert';

import 'package:flutter/material.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:http/http.dart' as http;
import 'package:http/testing.dart';

import 'package:english_coach_mobile/api/api_client.dart';
import 'package:english_coach_mobile/api/path_util.dart';
import 'package:english_coach_mobile/api/token_store.dart';
import 'package:english_coach_mobile/app_state.dart';
import 'package:english_coach_mobile/audio/capture.dart';
import 'package:english_coach_mobile/audio/playback.dart';
import 'package:english_coach_mobile/screens/review_screen.dart';
import 'package:english_coach_api/api_v1.dart';

Map<String, dynamic> _reviewContent({Map<String, dynamic>? practise}) {
  return {
    'content': {
      'version': 'review.v1',
      'summary': {'text': 'Good effort today.'},
      'focus': [
        {
          'label': 'Articles',
          'examples': [
            {'sentence': 'I went to store.', 'observation_id': 42},
          ],
          if (practise != null) 'practise': practise,
        },
      ],
      'positives': [{'text': 'You kept going.'}],
    },
  };
}

void main() {
  const base = 'https://coach.test';
  const sessionId = 1;

  testWidgets('hides Practise this when practise is null', (tester) async {
    final tokens = TokenStore()..setTokens(access: 'a', refresh: 'r');
    final reviewPath = fillApiPath(pathSessionsSession_idReview, {
      'session_id': sessionId.toString(),
    });
    final api = ApiClient(
      tokens: tokens,
      baseUrl: base,
      httpClient: MockClient((request) async {
        if (request.url.path == Uri.parse(base + reviewPath).path) {
          return http.Response(jsonEncode(_reviewContent()), 200);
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
      MaterialApp(
        home: ReviewScreen(appState: appState, initialSessionId: sessionId),
      ),
    );
    await tester.pumpAndSettle();

    expect(find.text('Good effort today.'), findsOneWidget);
    expect(find.text('Practise this'), findsNothing);
  });

  testWidgets('shows Practise this when practise is set', (tester) async {
    final tokens = TokenStore()..setTokens(access: 'a', refresh: 'r');
    final reviewPath = fillApiPath(pathSessionsSession_idReview, {
      'session_id': sessionId.toString(),
    });
    final api = ApiClient(
      tokens: tokens,
      baseUrl: base,
      httpClient: MockClient((request) async {
        if (request.url.path == Uri.parse(base + reviewPath).path) {
          return http.Response(
            jsonEncode(_reviewContent(
              practise: {
                'concept_id': 'gram.noun.articles',
                'observation_id': 42,
              },
            )),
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

    await tester.pumpWidget(
      MaterialApp(
        home: ReviewScreen(appState: appState, initialSessionId: sessionId),
      ),
    );
    await tester.pumpAndSettle();

    expect(find.text('Practise this'), findsOneWidget);
  });

  testWidgets('shows P4 review sections when present', (tester) async {
    final tokens = TokenStore()..setTokens(access: 'a', refresh: 'r');
    final reviewPath = fillApiPath(pathSessionsSession_idReview, {
      'session_id': sessionId.toString(),
    });
    final api = ApiClient(
      tokens: tokens,
      baseUrl: base,
      httpClient: MockClient((request) async {
        if (request.url.path == Uri.parse(base + reviewPath).path) {
          return http.Response(
            jsonEncode({
              'content': {
                'version': 'review.v1',
                'summary': {'text': 'Summary.'},
                'lexicon_candidates': [
                  {'id': 1, 'lemma': 'mitigate', 'source': 'above_level'},
                ],
                'lexicon_nudges': [{'lemma': 'leverage'}],
                'scenario_goals': [
                  {'id': 'g1', 'met': true, 'quote': 'I explained'},
                ],
                'markers': [
                  {'id': 'point', 'present': true, 'quote': 'First'},
                ],
                'retell_delta': {
                  'word_count': 5,
                  'fillers_per_100': -1,
                  'markers_gained': ['reason'],
                },
                'focus': [],
                'positives': [],
              },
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

    await tester.pumpWidget(
      MaterialApp(
        home: ReviewScreen(appState: appState, initialSessionId: sessionId),
      ),
    );
    await tester.pumpAndSettle();

    expect(find.text('Words to keep'), findsOneWidget);
    expect(find.textContaining('mitigate'), findsOneWidget);
    expect(find.widgetWithText(FilledButton, 'Keep'), findsOneWidget);
    expect(find.widgetWithText(OutlinedButton, 'Skip'), findsOneWidget);
    expect(find.text('Scenario goals'), findsOneWidget);
    expect(find.text('Talk markers'), findsOneWidget);
    await tester.scrollUntilVisible(
      find.textContaining('Word count change: 5'),
      80,
      scrollable: find.byType(Scrollable).first,
    );
    expect(find.text('Retell change'), findsOneWidget);
    expect(find.textContaining('Word count change: 5'), findsOneWidget);
  });

  testWidgets('shows analysing percent while review not ready', (tester) async {
    final tokens = TokenStore()..setTokens(access: 'a', refresh: 'r');
    final reviewPath = fillApiPath(pathSessionsSession_idReview, {
      'session_id': sessionId.toString(),
    });
    final api = ApiClient(
      tokens: tokens,
      baseUrl: base,
      httpClient: MockClient((request) async {
        if (request.url.path == Uri.parse(base + reviewPath).path) {
          return http.Response(
            jsonEncode({
              'error': {
                'code': 'REVIEW_NOT_READY',
                'message': 'review not ready',
                'retryable': true,
              },
              'status': 'analyzing',
              'progress': 0.42,
            }),
            404,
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

    await tester.pumpWidget(
      MaterialApp(
        home: ReviewScreen(appState: appState, initialSessionId: sessionId),
      ),
    );
    await tester.pump();

    expect(find.text('Analysing…'), findsOneWidget);
    expect(find.text('42%'), findsOneWidget);
    expect(find.text('Retry'), findsNothing);

    await tester.pumpWidget(const SizedBox.shrink());
    await tester.pump(const Duration(seconds: 3));
  });

  testWidgets('active session not_ready stops with no review message', (tester) async {
    final tokens = TokenStore()..setTokens(access: 'a', refresh: 'r');
    final reviewPath = fillApiPath(pathSessionsSession_idReview, {
      'session_id': sessionId.toString(),
    });
    var fetchCount = 0;
    final api = ApiClient(
      tokens: tokens,
      baseUrl: base,
      httpClient: MockClient((request) async {
        if (request.url.path == Uri.parse(base + reviewPath).path) {
          fetchCount++;
          return http.Response(
            jsonEncode({
              'error': {
                'code': 'REVIEW_NOT_READY',
                'message': 'review not ready',
                'retryable': true,
              },
              'status': 'active',
            }),
            404,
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

    await tester.pumpWidget(
      MaterialApp(
        home: ReviewScreen(appState: appState, initialSessionId: sessionId),
      ),
    );
    await tester.pumpAndSettle();
    await tester.pump(const Duration(seconds: 3));

    expect(find.text('No review for this session'), findsOneWidget);
    expect(find.text('PREPARING'), findsNothing);
    expect(find.text('Analysing…'), findsNothing);
    expect(fetchCount, 1);
  });

  testWidgets('deleted session shows gone message without Retry', (tester) async {
    final tokens = TokenStore()..setTokens(access: 'a', refresh: 'r');
    final reviewPath = fillApiPath(pathSessionsSession_idReview, {
      'session_id': sessionId.toString(),
    });
    final api = ApiClient(
      tokens: tokens,
      baseUrl: base,
      httpClient: MockClient((request) async {
        if (request.url.path == Uri.parse(base + reviewPath).path) {
          return http.Response(
            jsonEncode({
              'error': {
                'code': 'NOT_FOUND',
                'message': 'session not found: $sessionId',
                'retryable': false,
              },
            }),
            404,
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

    await tester.pumpWidget(
      MaterialApp(
        home: ReviewScreen(appState: appState, initialSessionId: sessionId),
      ),
    );
    await tester.pumpAndSettle();

    expect(
      find.text('This report was deleted or doesn\'t exist'),
      findsOneWidget,
    );
    expect(find.text('Retry'), findsNothing);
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