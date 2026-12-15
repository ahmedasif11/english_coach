import 'package:flutter/material.dart';

import '../api/api_errors.dart';
import '../app_state.dart';
import '../theme/tokens.dart';
import '../widgets/state_view.dart';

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
      appBar: AppBar(title: const Text('Settings')),
      body: StudioContent(
        child: Column(
          crossAxisAlignment: CrossAxisAlignment.stretch,
          children: [
            const SectionLabel('Account & data'),
            ConsolePanel(
              accentColor: StudioTokens.errorClay,
              child: Column(
                crossAxisAlignment: CrossAxisAlignment.stretch,
                children: [
                  Text(
                    'Permanently delete your account and personal data on the server. Type DELETE to confirm.',
                    style: StudioTokens.prose(context, fontSize: 14),
                  ),
                  const SizedBox(height: StudioTokens.spaceUnit * 2),
                  TextField(
                    controller: _confirmController,
                    decoration: const InputDecoration(labelText: 'Confirmation'),
                    onChanged: (_) => setState(() {}),
                  ),
                  if (_error != null)
                    Padding(
                      padding: const EdgeInsets.only(top: StudioTokens.spaceUnit),
                      child: StateView.error(errorMessage: _error),
                    ),
                  if (_liveSessionMessage != null)
                    Padding(
                      padding: const EdgeInsets.only(top: StudioTokens.spaceUnit),
                      child: Text(
                        _liveSessionMessage!,
                        style: StudioTokens.mono(context, color: StudioTokens.errorClay),
                      ),
                    ),
                  const SizedBox(height: StudioTokens.spaceUnit * 2),
                  FilledButton(
                    onPressed: _deleteEnabled ? () => _deleteAccount() : null,
                    child: Text(_busy ? 'Deleting…' : 'Delete account'),
                  ),
                ],
              ),
            ),
          ],
        ),
      ),
    );
  }
}