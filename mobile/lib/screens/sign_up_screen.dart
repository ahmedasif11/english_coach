import 'package:flutter/material.dart';

import '../app_state.dart';
import '../auth/google_sign_in_port.dart';
import '../config/api_config.dart';
import '../theme/tokens.dart';

class SignUpScreen extends StatefulWidget {
  const SignUpScreen({
    super.key,
    required this.appState,
    this.googleSignInPort,
  });

  final AppState appState;
  final GoogleSignInPort? googleSignInPort;

  @override
  State<SignUpScreen> createState() => _SignUpScreenState();
}

class _SignUpScreenState extends State<SignUpScreen> {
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

  @override
  Widget build(BuildContext context) {
    final textTheme = Theme.of(context).textTheme;

    return Scaffold(
      backgroundColor: AppColors.canvas,
      appBar: AppBar(
        title: const Text('Create account'),
        leading: Semantics(
          label: 'Back',
          button: true,
          child: IconButton(
            icon: const Icon(Icons.arrow_back),
            onPressed: _busy ? null : () => Navigator.of(context).pop(),
          ),
        ),
      ),
      body: SafeArea(
        child: Center(
          child: SingleChildScrollView(
            padding: const EdgeInsets.symmetric(
              horizontal: AppSpacing.space24,
              vertical: AppSpacing.space16,
            ),
            child: ConstrainedBox(
              constraints: const BoxConstraints(maxWidth: 400),
              child: Column(
                crossAxisAlignment: CrossAxisAlignment.stretch,
                children: [
                  Text(
                    'Join English Coach',
                    style: textTheme.headlineSmall?.copyWith(color: AppColors.ink),
                  ),
                  const SizedBox(height: AppSpacing.space8),
                  Text(
                    'Email and password only — your data stays with your coach.',
                    style: textTheme.bodyMedium?.copyWith(color: AppColors.inkMuted),
                  ),
                  const SizedBox(height: AppSpacing.space24),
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
                        if (!_busy) _signUp();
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
                  const SizedBox(height: AppSpacing.space16),
                  Semantics(
                    label: 'Sign up with Google',
                    button: true,
                    child: OutlinedButton.icon(
                      onPressed: !_googleEnabled || _busy
                          ? null
                          : () => _signUpWithGoogle(),
                      icon: const Icon(Icons.g_mobiledata, size: 28),
                      label: const Text('Sign up with Google'),
                    ),
                  ),
                  const SizedBox(height: AppSpacing.space24),
                  Semantics(
                    label: 'Create account',
                    button: true,
                    child: SizedBox(
                      width: double.infinity,
                      child: FilledButton(
                        onPressed: _busy ? null : () => _signUp(),
                        child: _busy
                            ? const SizedBox(
                                height: 22,
                                width: 22,
                                child: CircularProgressIndicator(
                                  strokeWidth: 2,
                                  color: AppColors.onAccent,
                                ),
                              )
                            : const Text('Create account'),
                      ),
                    ),
                  ),
                  const SizedBox(height: AppSpacing.space8),
                  Semantics(
                    label: 'Back to log in',
                    button: true,
                    child: TextButton(
                      onPressed: _busy ? null : () => Navigator.of(context).pop(),
                      child: const Text('Back to log in'),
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

  bool get _googleEnabled =>
      ApiConfig.hasGoogleServerClientId || widget.googleSignInPort != null;

  GoogleSignInPort _googlePort() {
    return widget.googleSignInPort ?? PluginGoogleSignInPort();
  }

  Future<void> _signUpWithGoogle() async {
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
      if (mounted) {
        Navigator.of(context).pop();
      }
    } catch (e) {
      setState(() => _error = e.toString());
    } finally {
      if (mounted) {
        setState(() => _busy = false);
      }
    }
  }

  Future<void> _signUp() async {
    setState(() {
      _busy = true;
      _error = null;
    });
    try {
      await widget.appState.api.registerWithEmailPassword(
        _emailController.text.trim(),
        _passwordController.text,
      );
      widget.appState.signedIn();
      if (mounted) {
        Navigator.of(context).pop();
      }
    } catch (e) {
      setState(() => _error = e.toString());
    } finally {
      if (mounted) {
        setState(() => _busy = false);
      }
    }
  }
}