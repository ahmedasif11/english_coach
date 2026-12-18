import 'package:flutter/material.dart';

import '../api/api_errors.dart';
import '../app_state.dart';
import '../auth/google_sign_in_button.dart';
import '../auth/google_sign_in_port.dart';
import '../config/api_config.dart';
import '../theme/app_theme.dart';
import '../theme/tokens.dart';
import '../widgets/state_view.dart';
import 'sign_up_screen.dart';

class SignInScreen extends StatefulWidget {
  const SignInScreen({
    super.key,
    required this.appState,
    this.googleSignInPort,
  });

  final AppState appState;
  final GoogleSignInPort? googleSignInPort;

  @override
  State<SignInScreen> createState() => _SignInScreenState();
}

class _SignInScreenState extends State<SignInScreen> {
  final _emailController = TextEditingController();
  final _passwordController = TextEditingController();
  String? _error;
  bool _busy = false;

  @override
  void dispose() {
    _emailController.dispose();
    _passwordController.dispose();
    super.dispose();
  }

  bool get _googleEnabled =>
      ApiConfig.hasGoogleServerClientId || widget.googleSignInPort != null;

  @override
  Widget build(BuildContext context) {
    final textTheme = Theme.of(context).textTheme;

    return Scaffold(
      backgroundColor: AppColors.canvas,
      body: SafeArea(
        child: Align(
          alignment: Alignment.topCenter,
          child: SingleChildScrollView(
            padding: const EdgeInsets.fromLTRB(
              AppSpacing.space24 + 4,
              AppSpacing.space32 + AppSpacing.space24,
              AppSpacing.space24 + 4,
              AppSpacing.space32,
            ),
            child: ConstrainedBox(
              constraints: const BoxConstraints(maxWidth: 400),
              child: Column(
                crossAxisAlignment: CrossAxisAlignment.stretch,
                children: [
                  Text(
                    'English Coach',
                    style: AppTheme.serif(fontSize: 36, height: 1.15),
                  ),
                  const SizedBox(height: AppSpacing.space12),
                  Align(
                    alignment: Alignment.centerLeft,
                    child: Container(
                      width: 36,
                      height: 3,
                      color: AppColors.accent,
                    ),
                  ),
                  const SizedBox(height: AppSpacing.space12),
                  Text(
                    'Log in to continue',
                    style: textTheme.bodyLarge?.copyWith(color: AppColors.inkMuted),
                  ),
                  const SizedBox(height: AppSpacing.space32),
                  Semantics(
                    label: 'Email',
                    child: TextField(
                      controller: _emailController,
                      decoration: const InputDecoration(labelText: 'Email'),
                      keyboardType: TextInputType.emailAddress,
                      autocorrect: false,
                      textInputAction: TextInputAction.next,
                    ),
                  ),
                  const SizedBox(height: AppSpacing.space16),
                  Semantics(
                    label: 'Password',
                    child: TextField(
                      controller: _passwordController,
                      decoration: const InputDecoration(labelText: 'Password'),
                      obscureText: true,
                      textInputAction: TextInputAction.done,
                      onSubmitted: (_) {
                        if (!_busy) _logIn();
                      },
                    ),
                  ),
                  if (_error != null) ...[
                    const SizedBox(height: AppSpacing.space16),
                    Semantics(
                      liveRegion: true,
                      child: StateView.error(errorMessage: _error),
                    ),
                  ],
                  const SizedBox(height: AppSpacing.space24),
                  Semantics(
                    label: 'Log in',
                    button: true,
                    child: SizedBox(
                      width: double.infinity,
                      child: FilledButton(
                        onPressed: _busy ? null : () => _logIn(),
                        child: _busy
                            ? const SizedBox(
                                height: 22,
                                width: 22,
                                child: CircularProgressIndicator(
                                  strokeWidth: 2,
                                  color: AppColors.onAccent,
                                ),
                              )
                            : const Text('Log in'),
                      ),
                    ),
                  ),
                  const SizedBox(height: AppSpacing.space16),
                  CoachGoogleSignInButton(
                    variant: CoachGoogleButtonVariant.continueWith,
                    enabled: _googleEnabled,
                    busy: _busy,
                    googleSignInPort: widget.googleSignInPort,
                    onBusyChanged: (busy) => setState(() => _busy = busy),
                    onError: (message) => setState(() => _error = message),
                    onIdToken: _finishGoogleSignIn,
                  ),
                  const SizedBox(height: AppSpacing.space16),
                  Semantics(
                    label: 'Create account',
                    button: true,
                    child: TextButton(
                      onPressed: _busy
                          ? null
                          : () {
                              Navigator.of(context).push(
                                MaterialPageRoute<void>(
                                  builder: (context) => SignUpScreen(
                                    appState: widget.appState,
                                    googleSignInPort: widget.googleSignInPort,
                                  ),
                                ),
                              );
                            },
                      child: const Text('Create account'),
                    ),
                  ),
                ],
              ),
            ),
          ),
        ),
      ),
    );
  }

  Future<void> _finishGoogleSignIn(String token) async {
    setState(() => _error = null);
    try {
      await widget.appState.api.loginWithIdToken(token);
      widget.appState.signedIn();
    } on ApiException catch (e) {
      setState(() => _error = e.message);
    } catch (_) {
      setState(() => _error = 'Sign-in failed. Try again.');
    }
  }

  Future<void> _logIn() async {
    setState(() {
      _busy = true;
      _error = null;
    });
    try {
      await widget.appState.api.loginWithEmailPassword(
        _emailController.text.trim(),
        _passwordController.text,
      );
      widget.appState.signedIn();
    } on ApiException catch (e) {
      setState(() => _error = e.message);
    } catch (_) {
      setState(() => _error = 'Sign-in failed. Try again.');
    } finally {
      if (mounted) {
        setState(() => _busy = false);
      }
    }
  }
}