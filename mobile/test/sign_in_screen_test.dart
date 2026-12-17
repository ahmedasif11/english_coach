import 'dart:convert';

import 'package:english_coach_api/api_v1.dart';
import 'package:flutter/material.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:http/http.dart' as http;
import 'package:http/testing.dart';

import 'package:english_coach_mobile/api/api_client.dart';
import 'package:english_coach_mobile/api/token_store.dart';
import 'package:english_coach_mobile/app_state.dart';
import 'package:english_coach_mobile/auth/google_sign_in_port.dart';
import 'package:english_coach_mobile/screens/sign_in_screen.dart';

class _FakeGooglePort implements GoogleSignInPort {
  _FakeGooglePort({this.token = 'test-id-token', this.cancel = false});

  final String? token;
  final bool cancel;

  @override
  Future<String?> idToken() async => cancel ? null : token;
}

void main() {
  const base = 'https://coach.test';

  testWidgets('Google sign-in enabled with default Web client id', (tester) async {
    final appState = AppState(
      apiClient: ApiClient(
        tokens: TokenStore(),
        baseUrl: base,
        httpClient: MockClient((request) async {
          return http.Response('{}', 200);
        }),
      ),
    );
    await tester.pumpWidget(
      MaterialApp(home: SignInScreen(appState: appState)),
    );

    final googleButton = find.widgetWithText(OutlinedButton, 'Continue with Google');
    expect(googleButton, findsOneWidget);
    final button = tester.widget<OutlinedButton>(googleButton);
    expect(button.onPressed, isNotNull);
  });

  testWidgets('Google sign-in succeeds with fake port and API mock', (tester) async {
    String? authUrl;
    final appState = AppState(
      apiClient: ApiClient(
        tokens: TokenStore(),
        baseUrl: base,
        httpClient: MockClient((request) async {
          authUrl = request.url.toString();
          return http.Response(
            jsonEncode({
              'access_token': 'access',
              'refresh_token': 'refresh',
              'token_type': 'bearer',
              'expires_in': 900,
            }),
            200,
          );
        }),
      ),
    );
    await tester.pumpWidget(
      MaterialApp(
        home: SignInScreen(
          appState: appState,
          googleSignInPort: _FakeGooglePort(),
        ),
      ),
    );

    await tester.tap(find.widgetWithText(OutlinedButton, 'Continue with Google'));
    await tester.pump();
    await tester.pumpAndSettle();

    expect(authUrl, '$base$pathAuthGoogle');
    expect(appState.tokens.isSignedIn, isTrue);
  });

  testWidgets('Injected google port uses OutlinedButton, not GIS', (tester) async {
    final appState = AppState(
      apiClient: ApiClient(
        tokens: TokenStore(),
        baseUrl: base,
        httpClient: MockClient((request) async {
          return http.Response('{}', 200);
        }),
      ),
    );
    await tester.pumpWidget(
      MaterialApp(
        home: SignInScreen(
          appState: appState,
          googleSignInPort: _FakeGooglePort(),
        ),
      ),
    );

    expect(find.byType(OutlinedButton), findsOneWidget);
  });

  testWidgets('Cancelled Google sign-in stays signed out', (tester) async {
    var calls = 0;
    final appState = AppState(
      apiClient: ApiClient(
        tokens: TokenStore(),
        baseUrl: base,
        httpClient: MockClient((request) async {
          calls += 1;
          return http.Response('{}', 200);
        }),
      ),
    );
    await tester.pumpWidget(
      MaterialApp(
        home: SignInScreen(
          appState: appState,
          googleSignInPort: _FakeGooglePort(cancel: true),
        ),
      ),
    );

    await tester.tap(find.widgetWithText(OutlinedButton, 'Continue with Google'));
    await tester.pump();
    expect(calls, 0);
    expect(appState.tokens.isSignedIn, isFalse);
  });
}