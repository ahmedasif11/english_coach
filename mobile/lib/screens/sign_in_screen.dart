import 'package:flutter/material.dart';

import '../app_state.dart';
import '../auth/google_sign_in_port.dart';
import '../config/api_config.dart';
import '../theme/tokens.dart';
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

  GoogleSignInPort _googlePort() {
    return widget.googleSignInPort ?? PluginGoogleSignInPort();
  }

  @override
  Widget build(BuildContext context) {
    final textTheme = Theme.of(context).textTheme;

    return Scaffold(
      backgroundColor: AppColors.canvas,
      body: SafeArea(
        child: Center(
          child: SingleChildScrollView(
            padding: const EdgeInsets.symmetric(
              horizontal: AppSpacing.space24,
              vertical: AppSpacing.space32,
            ),
            child: ConstrainedBox(
              constraints: const BoxConstraints(maxWidth: 400),
              child: Column(
                crossAxisAlignment: CrossAxisAlignment.stretch,
                children: [
                  Text(
                    'English Coach',
                    textAlign: TextAlign.center,
                    style: textTheme.displaySmall?.copyWith(
                      color: AppColors.ink,
                      fontWeight: AppTypography.displayWeight,
                    ),
                  ),
                  const SizedBox(height: AppSpacing.space8),
                  Text(
                    'Log in to continue',
                    textAlign: TextAlign.center,
                    style: textTheme.bodyMedium?.copyWith(color: AppColors.inkMuted),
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
                      child: Container(
                        padding: const EdgeInsets.all(AppSpacing.space12),
                        decoration: BoxDecoration(
                          color: StatusColors.errorTint(),
                          borderRadius: BorderRadius.circular(AppRadius.radiusMd),
                        ),
                        child: Row(
                          crossAxisAlignment: CrossAxisAlignment.start,
                          children: [
                            const Icon(
                              Icons.error_outline,
                              color: StatusColors.error,
                              size: 20,
                            ),
                            const SizedBox(width: AppSpacing.space8),
                            Expanded(
                              child: Text(
                                _error!,
                                style: textTheme.bodyMedium?.copyWith(
                                  color: StatusColors.error,
                                ),
                              ),
                            ),
                          ],
                        ),
                      ),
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
                  Semantics(
                    label: 'Continue with Google',
                    button: true,
                    child: OutlinedButton.icon(
                      onPressed: !_googleEnabled || _busy
                          ? null
                          : () => _continueWithGoogle(),
                      icon: const Icon(Icons.g_mobiledata, size: 28),
                      label: const Text('Continue with Google'),
                    ),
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

  Future<void> _continueWithGoogle() async {
    setState(() {
      _busy = true;
      _error = null;
    });
    try {
      final token = await _googlePort().idToken();
      if (token == null) {
        return;
      }
      await widget.appState.api.loginWithIdToken(token);
      widget.appState.signedIn();
    } catch (e) {
      setState(() => _error = e.toString());
    } finally {
      if (mounted) {
        setState(() => _busy = false);
      }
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
    } catch (e) {
      setState(() => _error = e.toString());
    } finally {
      if (mounted) {
        setState(() => _busy = false);
      }
    }
  }
}