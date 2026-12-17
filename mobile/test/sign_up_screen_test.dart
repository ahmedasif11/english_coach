import 'dart:convert';

import 'package:english_coach_api/api_v1.dart';
import 'package:flutter/material.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:http/http.dart' as http;
import 'package:http/testing.dart';

import 'package:english_coach_mobile/api/api_client.dart';
import 'package:english_coach_mobile/api/token_store.dart';
import 'package:english_coach_mobile/app_state.dart';
import 'package:english_coach_mobile/screens/sign_in_screen.dart';
import 'package:english_coach_mobile/screens/sign_up_screen.dart';
import 'package:english_coach_mobile/widgets/console_scaffold.dart';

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

  testWidgets('email sign-up signs in without popping the route stack', (tester) async {
    final appState = AppState(
      apiClient: ApiClient(
        tokens: TokenStore(),
        baseUrl: base,
        httpClient: MockClient((request) async {
          if (request.url.path == pathAuthRegister) {
            return http.Response(
              jsonEncode({
                'access_token': 'access',
                'refresh_token': 'refresh',
                'token_type': 'bearer',
                'expires_in': 900,
              }),
              201,
            );
          }
          if (request.url.path == pathPlanToday) {
            return http.Response(
              jsonEncode({'plan_date': '2026-12-10', 'items': <dynamic>[]}),
              200,
            );
          }
          return http.Response('{}', 404);
        }),
      ),
    );
    await tester.pumpWidget(_AuthHarness(appState: appState));

    await tester.tap(find.text('Create account'));
    await tester.pumpAndSettle();

    await tester.enterText(find.byType(TextField).at(0), 'u@example.com');
    await tester.enterText(find.byType(TextField).at(1), 'password12');
    await tester.tap(find.widgetWithText(FilledButton, 'Create account'));
    await tester.pumpAndSettle();

    expect(appState.tokens.isSignedIn, isTrue);
    expect(find.byType(ConsoleScaffold), findsOneWidget);
  });
}

class _AuthHarness extends StatefulWidget {
  const _AuthHarness({required this.appState});

  final AppState appState;

  @override
  State<_AuthHarness> createState() => _AuthHarnessState();
}

class _AuthHarnessState extends State<_AuthHarness> {
  @override
  void initState() {
    super.initState();
    widget.appState.addListener(_onChange);
  }

  @override
  void dispose() {
    widget.appState.removeListener(_onChange);
    super.dispose();
  }

  void _onChange() => setState(() {});

  @override
  Widget build(BuildContext context) {
    final showConsole =
        widget.appState.tokens.isSignedIn && !widget.appState.authRequired;
    return MaterialApp(
      key: ValueKey(showConsole),
      home: showConsole
          ? ConsoleScaffold(appState: widget.appState)
          : SignInScreen(appState: widget.appState),
    );
  }
}