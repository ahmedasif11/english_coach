import 'package:flutter/material.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:http/http.dart' as http;
import 'package:http/testing.dart';

import 'package:english_coach_mobile/api/api_client.dart';
import 'package:english_coach_mobile/api/token_store.dart';
import 'package:english_coach_mobile/app_state.dart';
import 'package:english_coach_mobile/screens/sign_up_screen.dart';

void main() {
  const base = 'https://coach.test';

  testWidgets('Google sign-up enabled with default Web client id', (tester) async {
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
      MaterialApp(home: SignUpScreen(appState: appState)),
    );

    final googleButton = find.widgetWithText(OutlinedButton, 'Sign up with Google');
    expect(googleButton, findsOneWidget);
    final button = tester.widget<OutlinedButton>(googleButton);
    expect(button.onPressed, isNotNull);
  });
}