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
  bool _logoutBusy = false;
  String? _error;
  String? _liveSessionMessage;

  bool get _deleteEnabled => _confirmController.text == 'DELETE' && !_busy;

  @override
  void dispose() {
    _confirmController.dispose();
    super.dispose();
  }

  Future<void> _logout() async {
    setState(() => _logoutBusy = true);
    try {
      await widget.appState.api.logout();
      widget.appState.signedOut();
      if (mounted) {
        Navigator.of(context).popUntil((r) => r.isFirst);
      }
    } catch (e) {
      if (mounted) {
        setState(() {
          _error = e is ApiException ? e.message : 'Could not sign out.';
        });
      }
    } finally {
      if (mounted) {
        setState(() => _logoutBusy = false);
      }
    }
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
        child: ListView(
          children: [
            Text(
              'Session',
              style: TextStyle(
                fontSize: AppTypography.labelSize,
                fontWeight: AppTypography.labelWeight,
                color: AppColors.inkMuted,
                height: AppTypography.lineHeight,
              ),
            ),
            const SizedBox(height: AppSpacing.space8),
            Material(
              color: AppColors.surface,
              shape: RoundedRectangleBorder(
                borderRadius: BorderRadius.circular(AppRadius.radiusMd),
                side: const BorderSide(color: AppColors.hairline),
              ),
              clipBehavior: Clip.antiAlias,
              child: InkWell(
                onTap: _logoutBusy ? null : _logout,
                child: ConstrainedBox(
                  constraints: const BoxConstraints(minHeight: 48),
                  child: Padding(
                    padding: const EdgeInsets.symmetric(
                      horizontal: AppSpacing.space16,
                      vertical: AppSpacing.space12,
                    ),
                    child: Row(
                      children: [
                        Icon(Icons.logout, color: AppColors.accent),
                        const SizedBox(width: AppSpacing.space16),
                        Expanded(
                          child: Text(
                            _logoutBusy ? 'Signing out…' : 'Sign out',
                            style: TextStyle(
                              fontSize: AppTypography.bodySize,
                              fontWeight: AppTypography.titleWeight,
                              color: AppColors.ink,
                              height: AppTypography.lineHeight,
                            ),
                          ),
                        ),
                      ],
                    ),
                  ),
                ),
              ),
            ),
            const SizedBox(height: AppSpacing.space32),
            Text(
              'Account & data',
              style: TextStyle(
                fontSize: AppTypography.labelSize,
                fontWeight: AppTypography.labelWeight,
                color: AppColors.inkMuted,
                height: AppTypography.lineHeight,
              ),
            ),
            const SizedBox(height: AppSpacing.space8),
            Container(
              padding: const EdgeInsets.all(AppSpacing.space16),
              decoration: BoxDecoration(
                color: StatusColors.errorTint(0.08),
                borderRadius: BorderRadius.circular(AppRadius.radiusMd),
                border: Border.all(color: StatusColors.error.withValues(alpha: 0.35)),
              ),
              child: Column(
                crossAxisAlignment: CrossAxisAlignment.stretch,
                children: [
                  Row(
                    crossAxisAlignment: CrossAxisAlignment.start,
                    children: [
                      const Icon(
                        Icons.warning_amber_outlined,
                        color: StatusColors.error,
                      ),
                      const SizedBox(width: AppSpacing.space12),
                      Expanded(
                        child: Text(
                          'Permanently delete your account and personal data on the server. Type DELETE to confirm.',
                          style: TextStyle(
                            fontSize: AppTypography.labelSize,
                            color: AppColors.ink,
                            height: AppTypography.lineHeight,
                          ),
                        ),
                      ),
                    ],
                  ),
                  const SizedBox(height: AppSpacing.space16),
                  TextField(
                    controller: _confirmController,
                    decoration: const InputDecoration(labelText: 'Confirmation'),
                    onChanged: (_) => setState(() {}),
                  ),
                  if (_error != null) ...[
                    const SizedBox(height: AppSpacing.space12),
                    StateView.error(errorMessage: _error),
                  ],
                  if (_liveSessionMessage != null) ...[
                    const SizedBox(height: AppSpacing.space12),
                    Container(
                      padding: const EdgeInsets.all(AppSpacing.space12),
                      decoration: BoxDecoration(
                        color: StatusColors.attentionTint(),
                        borderRadius: BorderRadius.circular(AppRadius.radiusSm),
                      ),
                      child: Row(
                        children: [
                          const Icon(
                            Icons.mic_off_outlined,
                            color: StatusColors.attention,
                          ),
                          const SizedBox(width: AppSpacing.space8),
                          Expanded(
                            child: Text(
                              _liveSessionMessage!,
                              style: TextStyle(
                                fontSize: AppTypography.labelSize,
                                color: StatusColors.attention,
                                height: AppTypography.lineHeight,
                              ),
                            ),
                          ),
                        ],
                      ),
                    ),
                  ],
                  const SizedBox(height: AppSpacing.space16),
                  FilledButton(
                    style: FilledButton.styleFrom(
                      backgroundColor: StatusColors.error,
                      foregroundColor: AppColors.onAccent,
                      disabledBackgroundColor: AppColors.hairline,
                    ).copyWith(
                      backgroundColor: WidgetStateProperty.resolveWith((states) {
                        if (states.contains(WidgetState.disabled)) {
                          return AppColors.hairline;
                        }
                        if (states.contains(WidgetState.pressed)) {
                          return StatusColors.error.withValues(alpha: 0.85);
                        }
                        return StatusColors.error;
                      }),
                    ),
                    onPressed: _deleteEnabled ? () => _deleteAccount() : null,
                    child: Row(
                      mainAxisAlignment: MainAxisAlignment.center,
                      children: [
                        const Icon(Icons.delete_forever_outlined),
                        const SizedBox(width: AppSpacing.space8),
                        Text(_busy ? 'Deleting…' : 'Delete account'),
                      ],
                    ),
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