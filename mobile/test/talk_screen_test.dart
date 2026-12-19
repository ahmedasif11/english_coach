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
import 'package:english_coach_mobile/screens/talk_screen.dart';

void main() {
  testWidgets('launch lists Coach me beside Timed talk', (tester) async {
    final appState = _appState();
    await tester.pumpWidget(
      MaterialApp(
        home: TalkScreen(appState: appState),
      ),
    );

    expect(find.text('Start talking'), findsOneWidget);
    expect(find.text('Coach me'), findsOneWidget);
    expect(find.text('Timed talk'), findsOneWidget);
  });
}

AppState _appState() {
  final tokens = TokenStore()..setTokens(access: 'a', refresh: 'r');
  final api = ApiClient(
    tokens: tokens,
    baseUrl: 'https://coach.test',
    httpClient: MockClient((request) async => http.Response('{}', 404)),
  );
  return AppState(
    tokenStore: tokens,
    apiClient: api,
    capture: _FakeCapture(),
    playback: _FakePlayback(),
  );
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
  Future<void> enqueuePcm(List<int> pcm, {required int sampleRate}) async {}

  @override
  Future<void> dispose() async {}
}