import 'package:flutter/material.dart';

import '../api/api_errors.dart';
import '../app_state.dart';

class AccountScreen extends StatefulWidget {
  const AccountScreen({super.key, required this.appState});

  final AppState appState;

  @override
  State<AccountScreen> createState() => _AccountScreenState();
}

class _AccountScreenState extends State<AccountScreen> {
  final _confirmController = TextEditingController();
  bool _busy = false;
  String? _error;
  String? _liveSessionMessage;

  bool get _deleteEnabled => _confirmController.text == 'DELETE' && !_busy;

  @override
  void dispose() {
    _confirmController.dispose();
    super.dispose();
  }

  Future<void> _deleteAccount() async {
    if (!_deleteEnabled) {
      return;
    }
    setState(() {
      _busy = true;
      _error = null;
      _liveSessionMessage = null;
    });
    try {
      await widget.appState.api.deleteAccount();
      widget.appState.signedOut();
      if (mounted) {
        Navigator.of(context).popUntil((r) => r.isFirst);
      }
    } on ApiException catch (e) {
      if (e.status == 409) {
        setState(() => _liveSessionMessage = 'A live session is in progress.');
      } else {
        setState(() => _error = e.message);
      }
    } catch (e) {
      setState(() => _error = e.toString());
    } finally {
      if (mounted) {
        setState(() => _busy = false);
      }
    }
  }

  @override
  Widget build(BuildContext context) {
    return Scaffold(
      appBar: AppBar(title: const Text('Account')),
      body: Padding(
        padding: const EdgeInsets.all(16),
        child: Column(
          crossAxisAlignment: CrossAxisAlignment.stretch,
          children: [
            const Text(
              'Permanently delete your account and personal data on the server. Type DELETE to confirm.',
            ),
            TextField(
              controller: _confirmController,
              decoration: const InputDecoration(labelText: 'Confirmation'),
              onChanged: (_) => setState(() {}),
            ),
            if (_error != null)
              Text(_error!, style: TextStyle(color: Theme.of(context).colorScheme.error)),
            if (_liveSessionMessage != null) Text(_liveSessionMessage!),
            const SizedBox(height: 16),
            FilledButton(
              onPressed: _deleteEnabled ? () => _deleteAccount() : null,
              child: Text(_busy ? 'Deleting…' : 'Delete account'),
            ),
          ],
        ),
      ),
    );
  }
}