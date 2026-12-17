import 'package:flutter/foundation.dart';
import 'package:flutter/material.dart';

import 'api/token_store.dart';
import 'api/token_vault.dart';
import 'app_state.dart';
import 'config/api_config.dart';
import 'screens/sign_in_screen.dart';
import 'theme/app_theme.dart';
import 'theme/tokens.dart';
import 'widgets/console_scaffold.dart';

Future<void> main() async {
  WidgetsFlutterBinding.ensureInitialized();
  final vault = kIsWeb ? MemoryTokenVault() : SecureTokenVault();
  final appState = AppState(tokenStore: TokenStore(vault: vault));
  await appState.restoreSession();
  runApp(EnglishCoachApp(appState: appState));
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
    final appState = widget.appState;
    if (appState.restoring) {
      return MaterialApp(
        title: 'English Coach',
        theme: AppTheme.light,
        home: const Scaffold(
          body: Center(child: CircularProgressIndicator()),
        ),
      );
    }
    final signedIn = appState.tokens.isSignedIn;
    final showConsole = signedIn && !appState.authRequired;
    return MaterialApp(
      key: ValueKey(showConsole),
      title: 'English Coach',
      theme: AppTheme.light,
      home: !ApiConfig.hasBase
          ? const _MissingApiBaseScreen()
          : showConsole
              ? ConsoleScaffold(appState: appState)
              : SignInScreen(appState: appState),
    );
  }
}

class _MissingApiBaseScreen extends StatelessWidget {
  const _MissingApiBaseScreen();

  @override
  Widget build(BuildContext context) {
    final textTheme = Theme.of(context).textTheme;
    return Scaffold(
      backgroundColor: AppColors.canvas,
      body: SafeArea(
        child: Center(
          child: Padding(
            padding: const EdgeInsets.all(AppSpacing.space24),
            child: ConstrainedBox(
              constraints: const BoxConstraints(maxWidth: 400),
              child: DecoratedBox(
                decoration: BoxDecoration(
                  color: AppColors.surface,
                  borderRadius: BorderRadius.circular(AppRadius.radiusMd),
                  border: Border.all(color: AppColors.hairline),
                ),
                child: Padding(
                  padding: const EdgeInsets.all(AppSpacing.space24),
                  child: Text(
                    'API_BASE is required. Example:\n'
                    'flutter run --dart-define=API_BASE=https://coach.example.com',
                    textAlign: TextAlign.center,
                    style: textTheme.bodyLarge?.copyWith(color: AppColors.ink),
                  ),
                ),
              ),
            ),
          ),
        ),
      ),
    );
  }
}