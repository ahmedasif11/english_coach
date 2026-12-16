import 'package:flutter/material.dart';
import 'package:flutter_test/flutter_test.dart';

import 'package:english_coach_mobile/api/api_client.dart';
import 'package:english_coach_mobile/api/token_store.dart';
import 'package:english_coach_mobile/app_state.dart';
import 'package:english_coach_mobile/screens/sign_in_screen.dart';

void main() {
  testWidgets('Continue with Google is a visible no-op', (tester) async {
    final appState = AppState(
      apiClient: ApiClient(tokens: TokenStore(), baseUrl: 'https://coach.test'),
    );
    await tester.pumpWidget(
      MaterialApp(home: SignInScreen(appState: appState)),
    );

    // The button is visible (D-19: Google sign-in is shown but unwired).
    final googleButton = find.widgetWithText(OutlinedButton, 'Continue with Google');
    expect(googleButton, findsOneWidget);

    // Tapping it must NOT sign the user in or leave the sign-in screen.
    await tester.tap(googleButton);
    await tester.pump();
    expect(appState.tokens.isSignedIn, isFalse);
    expect(find.byType(SignInScreen), findsOneWidget);
  });
}
