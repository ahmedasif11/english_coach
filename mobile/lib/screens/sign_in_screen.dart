import 'package:flutter/material.dart';

import '../app_state.dart';
import '../config/api_config.dart';

class SignInScreen extends StatefulWidget {
  const SignInScreen({super.key, required this.appState});

  final AppState appState;

  @override
  State<SignInScreen> createState() => _SignInScreenState();
}

class _SignInScreenState extends State<SignInScreen> {
  final _tokenController = TextEditingController();
  String? _error;
  bool _busy = false;

  @override
  Widget build(BuildContext context) {
    if (!ApiConfig.hasBase) {
      return Scaffold(
        appBar: AppBar(title: const Text('Sign in')),
        body: const Padding(
          padding: EdgeInsets.all(16),
          child: Text(
            'API_BASE is not set. Build with --dart-define=API_BASE=https://your-host',
          ),
        ),
      );
    }

    return Scaffold(
      appBar: AppBar(title: const Text('Sign in')),
      body: Padding(
        padding: const EdgeInsets.all(16),
        child: Column(
          crossAxisAlignment: CrossAxisAlignment.stretch,
          children: [
            const Text('Paste the Google-shaped ID token for hosted sign-in.'),
            TextField(
              controller: _tokenController,
              decoration: const InputDecoration(labelText: 'ID token'),
              maxLines: 3,
            ),
            if (_error != null) ...[
              const SizedBox(height: 8),
              Text(_error!, style: TextStyle(color: Theme.of(context).colorScheme.error)),
            ],
            const SizedBox(height: 16),
            FilledButton(
              onPressed: _busy ? null : () => _signIn(),
              child: Text(_busy ? 'Signing in…' : 'Sign in'),
            ),
          ],
        ),
      ),
    );
  }

  Future<void> _signIn() async {
    setState(() {
      _busy = true;
      _error = null;
    });
    try {
      await widget.appState.api.loginWithIdToken(_tokenController.text.trim());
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