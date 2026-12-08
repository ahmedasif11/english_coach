import 'package:flutter/material.dart';

import 'app_state.dart';
import 'config/api_config.dart';
import 'screens/home_screen.dart';
import 'screens/sign_in_screen.dart';

void main() {
  runApp(EnglishCoachApp(appState: AppState()));
}

class EnglishCoachApp extends StatefulWidget {
  const EnglishCoachApp({super.key, required this.appState});

  final AppState appState;

  @override
  State<EnglishCoachApp> createState() => _EnglishCoachAppState();
}

class _EnglishCoachAppState extends State<EnglishCoachApp> {
  @override
  void initState() {
    super.initState();
    widget.appState.addListener(_onChange);
  }

  @override
  void dispose() {
    widget.appState.removeListener(_onChange);
    widget.appState.api.dispose();
    super.dispose();
  }

  void _onChange() => setState(() {});

  @override
  Widget build(BuildContext context) {
    final signedIn = widget.appState.tokens.isSignedIn;
    return MaterialApp(
      title: 'English Coach',
      theme: ThemeData(colorScheme: ColorScheme.fromSeed(seedColor: Colors.teal)),
      home: !ApiConfig.hasBase
          ? const _MissingApiBaseScreen()
          : signedIn && !widget.appState.authRequired
              ? HomeScreen(appState: widget.appState)
              : SignInScreen(appState: widget.appState),
    );
  }
}

class _MissingApiBaseScreen extends StatelessWidget {
  const _MissingApiBaseScreen();

  @override
  Widget build(BuildContext context) {
    return const Scaffold(
      body: Center(
        child: Padding(
          padding: EdgeInsets.all(24),
          child: Text(
            'API_BASE is required. Example:\n'
            'flutter run --dart-define=API_BASE=https://coach.example.com',
            textAlign: TextAlign.center,
          ),
        ),
      ),
    );
  }
}