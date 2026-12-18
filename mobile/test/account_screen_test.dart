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
import 'package:english_coach_mobile/screens/account_screen.dart';

Map<String, dynamic> _meJson({
  String email = 'learner@example.com',
  String authKind = 'password',
}) =>
    {
      'display_email': email,
      'auth_kind': authKind,
      'created_at': '2026-01-01T00:00:00Z',
    };

Map<String, dynamic> _profileJson({
  String displayName = 'Alex',
  String l1 = 'Urdu',
  String goal = 'Speak clearly',
  String? targetAccent = 'General American',
}) =>
    {
      'display_name': displayName,
      'l1': l1,
      'goals': [goal],
      'interests': ['tech'],
      if (targetAccent != null && targetAccent.isNotEmpty)
        'target_accent': targetAccent,
      'self_level': 'B1',
      'available_min_per_day': 30,
      'settings': <String, dynamic>{},
      'updated_at': '2026-01-01T00:00:00Z',
    };

ApiClient _accountApi(MockClient client) {
  final tokens = TokenStore()..setTokens(access: 'a', refresh: 'r');
  return ApiClient(
    tokens: tokens,
    baseUrl: 'https://coach.test',
    httpClient: client,
  );
}

void main() {
  testWidgets('load paints display name and email', (tester) async {
    final client = MockClient((request) async {
      if (request.method == 'GET' && request.url.path == pathMe) {
        return http.Response(jsonEncode(_meJson()), 200);
      }
      if (request.method == 'GET' && request.url.path == pathProfile) {
        return http.Response(jsonEncode(_profileJson()), 200);
      }
      return http.Response('{}', 404);
    });
    final appState = AppState(
      tokenStore: TokenStore()..setTokens(access: 'a', refresh: 'r'),
      apiClient: _accountApi(client),
      capture: _FakeCapture(),
      playback: _FakePlayback(),
    );

    await tester.pumpWidget(MaterialApp(home: AccountScreen(appState: appState)));
    await tester.pumpAndSettle();

    expect(find.text('Alex'), findsWidgets);
    expect(find.text('learner@example.com'), findsWidgets);
    expect(find.byKey(const Key('settings-l1')), findsOneWidget);
    expect(
      tester.widget<TextField>(find.byKey(const Key('settings-l1'))).controller?.text,
      'Urdu',
    );
  });

  testWidgets('save profile sends PUT with coaching fields', (tester) async {
    Map<String, dynamic>? putBody;
    final client = MockClient((request) async {
      if (request.method == 'GET' && request.url.path == pathMe) {
        return http.Response(jsonEncode(_meJson()), 200);
      }
      if (request.method == 'GET' && request.url.path == pathProfile) {
        return http.Response(jsonEncode(_profileJson()), 200);
      }
      if (request.method == 'PUT' && request.url.path == pathProfile) {
        putBody = jsonDecode(request.body) as Map<String, dynamic>;
        return http.Response(jsonEncode(_profileJson()), 200);
      }
      return http.Response('{}', 404);
    });
    final appState = AppState(
      tokenStore: TokenStore()..setTokens(access: 'a', refresh: 'r'),
      apiClient: _accountApi(client),
      capture: _FakeCapture(),
      playback: _FakePlayback(),
    );

    await tester.pumpWidget(MaterialApp(home: AccountScreen(appState: appState)));
    await tester.pumpAndSettle();

    await tester.enterText(find.byKey(const Key('settings-goal')), 'New goal');
    await tester.ensureVisible(find.text('Save profile'));
    await tester.tap(find.text('Save profile'));
    await tester.pumpAndSettle();

    expect(putBody, isNotNull);
    expect(putBody!['display_name'], 'Alex');
    expect(putBody!['l1'], 'Urdu');
    expect(putBody!['goals'], ['New goal']);
    expect(putBody!['target_accent'], 'General American');
    expect(find.text('Profile saved'), findsOneWidget);
  });

  testWidgets('password user can PATCH me to update email', (tester) async {
    Map<String, dynamic>? patchBody;
    final client = MockClient((request) async {
      if (request.method == 'GET' && request.url.path == pathMe) {
        return http.Response(jsonEncode(_meJson()), 200);
      }
      if (request.method == 'GET' && request.url.path == pathProfile) {
        return http.Response(jsonEncode(_profileJson()), 200);
      }
      if (request.method == 'PATCH' && request.url.path == pathMe) {
        patchBody = jsonDecode(request.body) as Map<String, dynamic>;
        return http.Response(
          jsonEncode(_meJson(email: 'new@example.com')),
          200,
        );
      }
      return http.Response('{}', 404);
    });
    final appState = AppState(
      tokenStore: TokenStore()..setTokens(access: 'a', refresh: 'r'),
      apiClient: _accountApi(client),
      capture: _FakeCapture(),
      playback: _FakePlayback(),
    );

    await tester.pumpWidget(MaterialApp(home: AccountScreen(appState: appState)));
    await tester.pumpAndSettle();

    await tester.enterText(find.byKey(const Key('settings-email')), 'new@example.com');
    await tester.enterText(
      find.byKey(const Key('settings-email-password')),
      'password123',
    );
    await tester.tap(find.text('Update email'));
    await tester.pumpAndSettle();

    expect(patchBody, isNotNull);
    expect(patchBody!['display_email'], 'new@example.com');
    expect(patchBody!['current_password'], 'password123');
    expect(find.text('Email updated'), findsOneWidget);
  });

  testWidgets('google user has no password or email edit controls', (tester) async {
    final client = MockClient((request) async {
      if (request.method == 'GET' && request.url.path == pathMe) {
        return http.Response(
          jsonEncode(_meJson(authKind: 'google')),
          200,
        );
      }
      if (request.method == 'GET' && request.url.path == pathProfile) {
        return http.Response(jsonEncode(_profileJson()), 200);
      }
      return http.Response('{}', 404);
    });
    final appState = AppState(
      tokenStore: TokenStore()..setTokens(access: 'a', refresh: 'r'),
      apiClient: _accountApi(client),
      capture: _FakeCapture(),
      playback: _FakePlayback(),
    );

    await tester.pumpWidget(MaterialApp(home: AccountScreen(appState: appState)));
    await tester.pumpAndSettle();

    expect(find.text('Managed by Google'), findsOneWidget);
    expect(find.text('Change password'), findsNothing);
    expect(find.text('Update email'), findsNothing);
    expect(find.widgetWithText(TextField, 'Email'), findsNothing);
  });

  testWidgets('sign out clears session when logout API returns 422', (tester) async {
    var googleSignOutCalls = 0;
    final tokens = TokenStore()..setTokens(access: 'a', refresh: 'r');
    final client = MockClient((request) async {
      if (request.method == 'GET' && request.url.path == pathMe) {
        return http.Response(jsonEncode(_meJson()), 200);
      }
      if (request.method == 'GET' && request.url.path == pathProfile) {
        return http.Response(jsonEncode(_profileJson()), 200);
      }
      if (request.method == 'POST' && request.url.path == pathAuthLogout) {
        return http.Response(
          jsonEncode({
            'error': {'code': 'VALIDATION_ERROR', 'message': 'bad body'},
          }),
          422,
        );
      }
      return http.Response('{}', 404);
    });
    final appState = AppState(
      tokenStore: tokens,
      apiClient: ApiClient(
        tokens: tokens,
        baseUrl: 'https://coach.test',
        httpClient: client,
      ),
      capture: _FakeCapture(),
      playback: _FakePlayback(),
      googleSignOut: () async {
        googleSignOutCalls++;
      },
    );

    await tester.pumpWidget(MaterialApp(home: AccountScreen(appState: appState)));
    await tester.pumpAndSettle();

    await tester.ensureVisible(find.text('Sign out'));
    await tester.tap(find.text('Sign out'));
    await tester.pumpAndSettle();

    expect(googleSignOutCalls, 1);
    expect(tokens.isSignedIn, isFalse);
    expect(appState.authRequired, isTrue);
  });

  testWidgets('target accent British saves without assertion', (tester) async {
    Map<String, dynamic>? putBody;
    final client = MockClient((request) async {
      if (request.method == 'GET' && request.url.path == pathMe) {
        return http.Response(jsonEncode(_meJson()), 200);
      }
      if (request.method == 'GET' && request.url.path == pathProfile) {
        return http.Response(
          jsonEncode(_profileJson(targetAccent: '')),
          200,
        );
      }
      if (request.method == 'PUT' && request.url.path == pathProfile) {
        putBody = jsonDecode(request.body) as Map<String, dynamic>;
        return http.Response(jsonEncode(_profileJson(targetAccent: 'British')), 200);
      }
      return http.Response('{}', 404);
    });
    final appState = AppState(
      tokenStore: TokenStore()..setTokens(access: 'a', refresh: 'r'),
      apiClient: _accountApi(client),
      capture: _FakeCapture(),
      playback: _FakePlayback(),
    );

    await tester.pumpWidget(MaterialApp(home: AccountScreen(appState: appState)));
    await tester.pumpAndSettle();

    final accentField = find.byKey(const Key('settings-target-accent'));
    await tester.ensureVisible(accentField);
    await tester.tap(accentField);
    await tester.pumpAndSettle();
    await tester.tap(find.text('British').last);
    await tester.pumpAndSettle();

    await tester.ensureVisible(find.text('Save profile'));
    await tester.tap(find.text('Save profile'));
    await tester.pumpAndSettle();

    expect(putBody, isNotNull);
    expect(putBody!['target_accent'], 'British');
    expect(find.text('Profile saved'), findsOneWidget);
  });

  testWidgets('loads profile when GET me returns 404', (tester) async {
    final client = MockClient((request) async {
      if (request.method == 'GET' && request.url.path == pathMe) {
        return http.Response(
          jsonEncode({
            'error': {'code': 'NOT_FOUND', 'message': 'Not found'},
          }),
          404,
        );
      }
      if (request.method == 'GET' && request.url.path == pathProfile) {
        return http.Response(jsonEncode(_profileJson()), 200);
      }
      return http.Response('{}', 404);
    });
    final appState = AppState(
      tokenStore: TokenStore()..setTokens(access: 'a', refresh: 'r'),
      apiClient: _accountApi(client),
      capture: _FakeCapture(),
      playback: _FakePlayback(),
    );

    await tester.pumpWidget(MaterialApp(home: AccountScreen(appState: appState)));
    await tester.pumpAndSettle();

    expect(find.text('Alex'), findsWidgets);
    expect(find.byKey(const Key('settings-l1')), findsOneWidget);
  });

  testWidgets('account delete is not called until the field is DELETE', (tester) async {
    var deleteCalls = 0;
    final client = MockClient((request) async {
      if (request.method == 'GET' && request.url.path == pathMe) {
        return http.Response(jsonEncode(_meJson()), 200);
      }
      if (request.method == 'GET' && request.url.path == pathProfile) {
        return http.Response(jsonEncode(_profileJson()), 200);
      }
      if (request.method == 'DELETE' && request.url.path == pathMe) {
        deleteCalls++;
        return http.Response('', 204);
      }
      return http.Response('{}', 404);
    });
    final appState = AppState(
      tokenStore: TokenStore()..setTokens(access: 'a', refresh: 'r'),
      apiClient: _accountApi(client),
      capture: _FakeCapture(),
      playback: _FakePlayback(),
    );

    await tester.pumpWidget(MaterialApp(home: AccountScreen(appState: appState)));
    await tester.pumpAndSettle();

    final deleteButton = find.widgetWithText(FilledButton, 'Delete account');
    await tester.ensureVisible(deleteButton);
    await tester.tap(deleteButton);
    await tester.pump();
    expect(deleteCalls, 0);

    await tester.enterText(find.byKey(const Key('settings-delete-confirm')), 'DELETE');
    await tester.pump();
    await tester.ensureVisible(deleteButton);
    await tester.tap(deleteButton);
    await tester.pumpAndSettle();
    expect(deleteCalls, 1);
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