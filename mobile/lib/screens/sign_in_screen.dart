import 'package:flutter/material.dart';

import '../app_state.dart';
import '../theme/tokens.dart';
import 'sign_up_screen.dart';

class SignInScreen extends StatefulWidget {
  const SignInScreen({super.key, required this.appState});

  final AppState appState;

  @override
  State<SignInScreen> createState() => _SignInScreenState();
}

class _SignInScreenState extends State<SignInScreen> {
  final _emailController = TextEditingController();
  final _passwordController = TextEditingController();
  String? _error;
  bool _busy = false;

  @override
  Widget build(BuildContext context) {
    return Scaffold(
      appBar: AppBar(title: const Text('Log in')),
      body: StudioContent(
        child: Column(
          crossAxisAlignment: CrossAxisAlignment.stretch,
          children: [
            TextField(
              controller: _emailController,
              decoration: const InputDecoration(labelText: 'Email'),
              keyboardType: TextInputType.emailAddress,
              autocorrect: false,
            ),
            const SizedBox(height: StudioTokens.spaceUnit),
            TextField(
              controller: _passwordController,
              decoration: const InputDecoration(labelText: 'Password'),
              obscureText: true,
            ),
            if (_error != null) ...[
              const SizedBox(height: StudioTokens.spaceUnit),
              Text(_error!, style: TextStyle(color: Theme.of(context).colorScheme.error)),
            ],
            const SizedBox(height: StudioTokens.spaceUnit * 2),
            FilledButton(
              onPressed: _busy ? null : () => _logIn(),
              child: Text(_busy ? 'Signing in…' : 'Log in'),
            ),
            const SizedBox(height: StudioTokens.spaceUnit),
            OutlinedButton(
              onPressed: null,
              child: const Text('Sign up with Google'),
            ),
            Text(
              'Not available',
              textAlign: TextAlign.center,
              style: StudioTokens.mono(context, color: StudioTokens.muted, fontSize: 11),
            ),
            TextButton(
              onPressed: _busy
                  ? null
                  : () {
                      Navigator.of(context).push(
                        MaterialPageRoute<void>(
                          builder: (context) => SignUpScreen(appState: widget.appState),
                        ),
                      );
                    },
              child: const Text('Create an account'),
            ),
          ],
        ),
      ),
    );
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