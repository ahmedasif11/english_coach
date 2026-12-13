import 'package:flutter/material.dart';
import 'package:flutter_test/flutter_test.dart';

import 'package:english_coach_mobile/api/api_client.dart';
import 'package:english_coach_mobile/api/token_store.dart';
import 'package:english_coach_mobile/app_state.dart';
import 'package:english_coach_mobile/screens/sign_in_screen.dart';

void main() {
  testWidgets('Sign up with Google button is disabled', (tester) async {
    final appState = AppState(
      apiClient: ApiClient(tokens: TokenStore(), baseUrl: 'https://coach.test'),
    );
    await tester.pumpWidget(
      MaterialApp(home: SignInScreen(appState: appState)),
    );
    final googleButton = tester.widget<OutlinedButton>(
      find.widgetWithText(OutlinedButton, 'Sign up with Google'),
    );
    expect(googleButton.onPressed, isNull);
  });
}