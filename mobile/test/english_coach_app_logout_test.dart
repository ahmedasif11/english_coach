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
import 'package:english_coach_mobile/main.dart';
import 'package:english_coach_mobile/screens/account_screen.dart';

Map<String, dynamic> _meJson() => {
      'display_email': 'learner@example.com',
      'auth_kind': 'google',
      'created_at': '2026-01-01T00:00:00Z',
    };

Map<String, dynamic> _profileJson() => {
      'display_name': 'Alex',
      'l1': 'Urdu',
      'goals': ['Speak clearly'],
      'interests': ['tech'],
      'self_level': 'B1',
      'available_min_per_day': 30,
      'settings': <String, dynamic>{},
      'updated_at': '2026-01-01T00:00:00Z',
    };

MockClient _signedInClient({required void Function() onLogout}) {
  return MockClient((request) async {
    if (request.method == 'GET' && request.url.path == pathPlanToday) {
      return http.Response(
        jsonEncode({'plan_date': '2026-01-01', 'items': <dynamic>[]}),
        200,
      );
    }
    if (request.method == 'GET' && request.url.path == pathMe) {
      return http.Response(jsonEncode(_meJson()), 200);
    }
    if (request.method == 'GET' && request.url.path == pathProfile) {
      return http.Response(jsonEncode(_profileJson()), 200);
    }
    if (request.method == 'POST' && request.url.path == pathAuthLogout) {
      onLogout();
      return http.Response('', 204);
    }
    return http.Response('{}', 404);
  });
}

AppState _signedInAppState(MockClient client, {Future<void> Function()? googleSignOut}) {
  final tokens = TokenStore()..setTokens(access: 'a', refresh: 'r');
  return AppState(
    tokenStore: tokens,
    apiClient: ApiClient(
      tokens: tokens,
      baseUrl: 'https://coach.test',
      httpClient: client,
    ),
    capture: _FakeCapture(),
    playback: _FakePlayback(),
    googleSignOut: googleSignOut,
  );
}

void main() {
  testWidgets('Today carries no settings or log out controls', (tester) async {
    final appState = _signedInAppState(_signedInClient(onLogout: () {}));

    await tester.pumpWidget(EnglishCoachApp(appState: appState));
    await tester.pumpAndSettle();

    expect(find.text('Log out'), findsNothing);
    expect(find.text('Sign out'), findsNothing);
    expect(find.byTooltip('Settings'), findsNothing);
    expect(find.byIcon(Icons.settings_outlined), findsNothing);
  });

  testWidgets('Bottom navigation is Today, Talk and You', (tester) async {
    final appState = _signedInAppState(_signedInClient(onLogout: () {}));

    await tester.pumpWidget(EnglishCoachApp(appState: appState));
    await tester.pumpAndSettle();

    final bar = find.byType(NavigationBar);
    expect(bar, findsOneWidget);
    for (final label in ['Today', 'Talk', 'You']) {
      expect(
        find.descendant(of: bar, matching: find.text(label)),
        findsOneWidget,
      );
    }
  });

  testWidgets('EnglishCoachApp stays on sign-in after You > Settings > Sign out',
      (tester) async {
    var googleSignOutCalls = 0;
    var logoutApiCalls = 0;
    final client = _signedInClient(onLogout: () => logoutApiCalls++);
    final appState = _signedInAppState(
      client,
      googleSignOut: () async {
        googleSignOutCalls++;
      },
    );

    await tester.pumpWidget(EnglishCoachApp(appState: appState));
    await tester.pumpAndSettle();

    await tester.tap(
      find.descendant(
        of: find.byType(NavigationBar),
        matching: find.text('You'),
      ),
    );
    await tester.pumpAndSettle();

    await tester.ensureVisible(find.text('Settings'));
    await tester.tap(find.text('Settings'));
    await tester.pumpAndSettle();

    expect(find.byType(AccountScreen), findsOneWidget);
    await tester.ensureVisible(find.text('Sign out'));
    await tester.tap(find.text('Sign out'));
    await tester.pumpAndSettle();

    expect(googleSignOutCalls, 1);
    expect(logoutApiCalls, 1);
    expect(appState.tokens.isSignedIn, isFalse);
    expect(appState.authRequired, isTrue);
    expect(find.text('Log in to continue'), findsOneWidget);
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