import 'package:flutter/material.dart';
import 'package:flutter/services.dart';

import '../api/api_errors.dart';
import '../app_state.dart';
import '../auth/google_sign_in_port.dart';
import '../theme/tokens.dart';
import '../widgets/state_view.dart';

const _unsetSentinel = '';
const _levels = ['A2', 'B1', 'B2', 'C1'];
const _accents = ['General American', 'British', 'either'];

class AccountScreen extends StatefulWidget {
  const AccountScreen({super.key, required this.appState});

  final AppState appState;

  @override
  State<AccountScreen> createState() => _AccountScreenState();
}

class _AccountScreenState extends State<AccountScreen> {
  final _confirmController = TextEditingController();
  final _displayNameController = TextEditingController();
  final _emailController = TextEditingController();
  final _emailPasswordController = TextEditingController();
  final _l1Controller = TextEditingController();
  final _goalController = TextEditingController();
  final _minutesController = TextEditingController();
  final _interestsController = TextEditingController();

  bool _busy = false;
  bool _logoutBusy = false;
  bool _loadBusy = true;
  bool _saveProfileBusy = false;
  bool _saveEmailBusy = false;
  String? _error;
  String? _loadError;
  String? _profileError;
  String? _youError;
  String? _liveSessionMessage;

  String _authKind = 'password';
  String? _headerEmail;
  String _accent = '';
  String _selfLevel = '';

  bool get _isPasswordAuth => _authKind == 'password';
  bool get _deleteEnabled => _confirmController.text == 'DELETE' && !_busy;

  @override
  void initState() {
    super.initState();
    _load();
  }

  @override
  void dispose() {
    _confirmController.dispose();
    _displayNameController.dispose();
    _emailController.dispose();
    _emailPasswordController.dispose();
    _l1Controller.dispose();
    _goalController.dispose();
    _minutesController.dispose();
    _interestsController.dispose();
    super.dispose();
  }

  Future<void> _load() async {
    setState(() {
      _loadBusy = true;
      _loadError = null;
    });

    Map<String, dynamic>? me;
    ApiException? meError;
    try {
      me = await widget.appState.api.getMe();
    } on ApiException catch (e) {
      if (e.status != 404) {
        meError = e;
      }
    } catch (_) {
      meError = ApiException(
        status: 0,
        code: 'LOAD_FAILED',
        message: 'Could not load account.',
      );
    }

    Map<String, dynamic>? profile;
    ApiException? profileError;
    try {
      profile = await widget.appState.api.getProfile();
    } on ApiException catch (e) {
      profileError = e;
    } catch (_) {
      profileError = ApiException(
        status: 0,
        code: 'LOAD_FAILED',
        message: 'Could not load profile.',
      );
    }

    if (!mounted) {
      return;
    }

    if (me == null && profile == null) {
      setState(() {
        _loadBusy = false;
        _loadError = profileError?.message ??
            meError?.message ??
            'Could not load settings.';
      });
      return;
    }

    setState(() {
      if (me != null) {
        _authKind = me['auth_kind'] as String? ?? 'password';
        _headerEmail = me['display_email'] as String?;
        _emailController.text = me['display_email'] as String? ?? '';
      }
      if (profile != null) {
        _displayNameController.text = profile['display_name'] as String? ?? '';
        _l1Controller.text = profile['l1'] as String? ?? '';
        final goals = profile['goals'];
        _goalController.text = goals is List && goals.isNotEmpty
            ? goals.first.toString()
            : '';
        _accent = profile['target_accent'] as String? ?? _unsetSentinel;
        if (!_accents.contains(_accent)) {
          _accent = _unsetSentinel;
        }
        _selfLevel = profile['self_level'] as String? ?? _unsetSentinel;
        if (!_levels.contains(_selfLevel)) {
          _selfLevel = _unsetSentinel;
        }
        final minutes = profile['available_min_per_day'];
        _minutesController.text =
            minutes == null ? '' : minutes.toString();
        final interests = profile['interests'];
        if (interests is List) {
          _interestsController.text =
              interests.map((e) => e.toString()).join(', ');
        } else {
          _interestsController.text = '';
        }
      }
      _loadBusy = false;
    });
  }

  String _displayInitial() {
    final name = _displayNameController.text.trim();
    if (name.isEmpty) {
      return '?';
    }
    return name.substring(0, 1).toUpperCase();
  }

  Map<String, dynamic> _profilePutBody() {
    final l1 = _l1Controller.text.trim();
    final goal = _goalController.text.trim();
    final body = <String, dynamic>{
      'display_name': _displayNameController.text.trim(),
      'l1': l1,
      'goals': [goal],
    };
    if (_accent.isNotEmpty) {
      body['target_accent'] = _accent;
    }
    if (_selfLevel.isNotEmpty) {
      body['self_level'] = _selfLevel;
    }
    final minutesText = _minutesController.text.trim();
    if (minutesText.isNotEmpty) {
      body['available_min_per_day'] = int.parse(minutesText);
    }
    final interestList = _interestsController.text
        .split(',')
        .map((s) => s.trim())
        .where((s) => s.isNotEmpty)
        .toList();
    if (interestList.isNotEmpty) {
      body['interests'] = interestList;
    }
    return body;
  }

  Future<void> _saveProfile() async {
    final l1 = _l1Controller.text.trim();
    final goal = _goalController.text.trim();
    if (l1.isEmpty || goal.isEmpty) {
      setState(() => _profileError = 'Native language and main goal are required.');
      return;
    }
    final minutesText = _minutesController.text.trim();
    if (minutesText.isNotEmpty) {
      final parsed = int.tryParse(minutesText);
      if (parsed == null || parsed < 0 || parsed > 1440) {
        setState(
          () => _profileError = 'Minutes per day must be a whole number from 0 to 1440.',
        );
        return;
      }
    }
    setState(() {
      _saveProfileBusy = true;
      _profileError = null;
    });
    try {
      await widget.appState.api.putProfile(_profilePutBody());
      if (mounted) {
        ScaffoldMessenger.of(context).showSnackBar(
          const SnackBar(content: Text('Profile saved')),
        );
      }
    } on ApiException catch (e) {
      setState(() => _profileError = e.message);
    } catch (e) {
      setState(() => _profileError = e.toString());
    } finally {
      if (mounted) {
        setState(() => _saveProfileBusy = false);
      }
    }
  }

  Future<void> _saveEmail() async {
    final email = _emailController.text.trim();
    final password = _emailPasswordController.text;
    if (email.isEmpty) {
      setState(() => _youError = 'Email is required.');
      return;
    }
    if (password.length < 8) {
      setState(() => _youError = 'Enter your current password (8 characters or more).');
      return;
    }
    setState(() {
      _saveEmailBusy = true;
      _youError = null;
    });
    try {
      final me = await widget.appState.api.patchMe(
        displayEmail: email,
        currentPassword: password,
      );
      if (mounted) {
        setState(() {
          _headerEmail = me['display_email'] as String?;
          _emailController.text = _headerEmail ?? email;
          _emailPasswordController.clear();
        });
        ScaffoldMessenger.of(context).showSnackBar(
          const SnackBar(content: Text('Email updated')),
        );
      }
    } on ApiException catch (e) {
      setState(() => _youError = e.message);
    } catch (e) {
      setState(() => _youError = e.toString());
    } finally {
      if (mounted) {
        setState(() => _saveEmailBusy = false);
      }
    }
  }

  Future<void> _showChangePasswordSheet() async {
    final ok = await showModalBottomSheet<bool>(
      context: context,
      isScrollControlled: true,
      backgroundColor: AppColors.surface,
      shape: const RoundedRectangleBorder(
        borderRadius: BorderRadius.vertical(top: Radius.circular(AppRadius.radiusLg)),
      ),
      builder: (ctx) => Padding(
        padding: EdgeInsets.only(bottom: MediaQuery.viewInsetsOf(ctx).bottom),
        child: _ChangePasswordSheet(
          changePassword: widget.appState.api.changePassword,
        ),
      ),
    );
    if (ok == true && mounted) {
      ScaffoldMessenger.of(context).showSnackBar(
        const SnackBar(content: Text('Password updated')),
      );
    }
  }

  Future<void> _logout() async {
    setState(() => _logoutBusy = true);
    try {
      await widget.appState.api.logout();
    } finally {
      await widget.appState.signedOut();
      // ignore: unawaited_futures
      coachGoogleSignOut();
      if (mounted) {
        setState(() => _logoutBusy = false);
        Navigator.of(context).popUntil((r) => r.isFirst);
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

  Widget _sectionLabel(String text) {
    return Text(
      text,
      style: TextStyle(
        fontSize: AppTypography.labelSize,
        fontWeight: AppTypography.labelWeight,
        color: AppColors.inkMuted,
        height: AppTypography.lineHeight,
      ),
    );
  }

  Widget _quietCard({required List<Widget> children}) {
    return Material(
      color: AppColors.surface,
      shape: RoundedRectangleBorder(
        borderRadius: BorderRadius.circular(AppRadius.radiusMd),
        side: const BorderSide(color: AppColors.hairline),
      ),
      clipBehavior: Clip.antiAlias,
      child: Padding(
        padding: const EdgeInsets.all(AppSpacing.space16),
        child: Column(
          crossAxisAlignment: CrossAxisAlignment.stretch,
          children: children,
        ),
      ),
    );
  }

  Widget _buildHeader() {
    final displayName = _displayNameController.text.trim();
    return Column(
      children: [
        CircleAvatar(
          radius: 36,
          backgroundColor: AppColors.surfaceRaised,
          foregroundColor: AppColors.accent,
          child: Text(
            _displayInitial(),
            style: TextStyle(
              fontSize: AppTypography.titleSize,
              fontWeight: AppTypography.titleWeight,
            ),
          ),
        ),
        const SizedBox(height: AppSpacing.space12),
        Text(
          displayName.isEmpty ? 'Your account' : displayName,
          textAlign: TextAlign.center,
          style: TextStyle(
            fontSize: AppTypography.titleSize,
            fontWeight: AppTypography.titleWeight,
            color: AppColors.ink,
            height: AppTypography.lineHeight,
          ),
        ),
        if (_headerEmail != null && _headerEmail!.isNotEmpty) ...[
          const SizedBox(height: AppSpacing.space4),
          Text(
            _headerEmail!,
            textAlign: TextAlign.center,
            style: TextStyle(
              fontSize: AppTypography.labelSize,
              color: AppColors.inkMuted,
              height: AppTypography.lineHeight,
            ),
          ),
        ],
      ],
    );
  }

  Widget _buildYouSection() {
    return Column(
      crossAxisAlignment: CrossAxisAlignment.stretch,
      children: [
        _sectionLabel('You'),
        const SizedBox(height: AppSpacing.space8),
        _quietCard(
          children: [
            TextField(
              key: const Key('settings-display-name'),
              controller: _displayNameController,
              decoration: const InputDecoration(labelText: 'Display name'),
              textInputAction: TextInputAction.next,
              onChanged: (_) => setState(() {}),
            ),
            const SizedBox(height: AppSpacing.space12),
            if (_isPasswordAuth) ...[
              TextField(
                key: const Key('settings-email'),
                controller: _emailController,
                decoration: const InputDecoration(labelText: 'Email'),
                keyboardType: TextInputType.emailAddress,
                autocorrect: false,
                textInputAction: TextInputAction.next,
              ),
              const SizedBox(height: AppSpacing.space12),
              TextField(
                key: const Key('settings-email-password'),
                controller: _emailPasswordController,
                decoration: const InputDecoration(
                  labelText: 'Current password (to change email)',
                ),
                obscureText: true,
                textInputAction: TextInputAction.done,
              ),
              const SizedBox(height: AppSpacing.space16),
              FilledButton(
                onPressed: _saveEmailBusy ? null : _saveEmail,
                child: Text(_saveEmailBusy ? 'Saving…' : 'Update email'),
              ),
              const SizedBox(height: AppSpacing.space12),
              Material(
                color: AppColors.surfaceRaised,
                shape: RoundedRectangleBorder(
                  borderRadius: BorderRadius.circular(AppRadius.radiusSm),
                ),
                child: InkWell(
                  onTap: _showChangePasswordSheet,
                  child: ConstrainedBox(
                    constraints: const BoxConstraints(minHeight: 48),
                    child: Padding(
                      padding: const EdgeInsets.symmetric(
                        horizontal: AppSpacing.space16,
                        vertical: AppSpacing.space12,
                      ),
                      child: Row(
                        children: [
                          Icon(Icons.lock_outline, color: AppColors.accent),
                          const SizedBox(width: AppSpacing.space12),
                          Expanded(
                            child: Text(
                              'Change password',
                              style: TextStyle(
                                fontSize: AppTypography.bodySize,
                                fontWeight: AppTypography.titleWeight,
                                color: AppColors.ink,
                              ),
                            ),
                          ),
                          Icon(Icons.chevron_right, color: AppColors.inkMuted),
                        ],
                      ),
                    ),
                  ),
                ),
              ),
            ] else ...[
              InputDecorator(
                decoration: const InputDecoration(
                  labelText: 'Email',
                  enabled: false,
                ),
                child: Text(
                  _headerEmail ?? _emailController.text,
                  style: TextStyle(
                    fontSize: AppTypography.bodySize,
                    color: AppColors.ink,
                  ),
                ),
              ),
              const SizedBox(height: AppSpacing.space4),
              Text(
                'Managed by Google',
                style: TextStyle(
                  fontSize: AppTypography.captionSize,
                  color: AppColors.inkMuted,
                ),
              ),
            ],
            if (_youError != null) ...[
              const SizedBox(height: AppSpacing.space12),
              StateView.error(errorMessage: _youError),
            ],
          ],
        ),
      ],
    );
  }

  Widget _buildLearningSection() {
    return Column(
      crossAxisAlignment: CrossAxisAlignment.stretch,
      children: [
        _sectionLabel('Learning'),
        const SizedBox(height: AppSpacing.space8),
        _quietCard(
          children: [
            TextField(
              key: const Key('settings-l1'),
              controller: _l1Controller,
              decoration: const InputDecoration(
                labelText: 'Native language',
              ),
              textInputAction: TextInputAction.next,
            ),
            const SizedBox(height: AppSpacing.space12),
            TextField(
              key: const Key('settings-goal'),
              controller: _goalController,
              decoration: const InputDecoration(labelText: 'Main goal'),
              maxLines: 3,
              textInputAction: TextInputAction.next,
            ),
            const SizedBox(height: AppSpacing.space12),
            DropdownButtonFormField<String>(
              key: const Key('settings-target-accent'),
              value: _accent,
              decoration: const InputDecoration(labelText: 'Target accent'),
              items: [
                const DropdownMenuItem<String>(
                  value: _unsetSentinel,
                  child: Text('Either / not sure'),
                ),
                for (final a in _accents)
                  DropdownMenuItem(value: a, child: Text(a)),
              ],
              onChanged: (v) => setState(() => _accent = v ?? _unsetSentinel),
            ),
            const SizedBox(height: AppSpacing.space12),
            DropdownButtonFormField<String>(
              key: const Key('settings-self-level'),
              value: _selfLevel,
              decoration: const InputDecoration(labelText: 'Self level'),
              items: [
                const DropdownMenuItem<String>(
                  value: _unsetSentinel,
                  child: Text('Not set'),
                ),
                for (final level in _levels)
                  DropdownMenuItem(value: level, child: Text(level)),
              ],
              onChanged: (v) => setState(() => _selfLevel = v ?? _unsetSentinel),
            ),
            const SizedBox(height: AppSpacing.space12),
            TextField(
              controller: _minutesController,
              decoration: const InputDecoration(
                labelText: 'Minutes per day',
              ),
              keyboardType: TextInputType.number,
              inputFormatters: [FilteringTextInputFormatter.digitsOnly],
            ),
            const SizedBox(height: AppSpacing.space12),
            TextField(
              controller: _interestsController,
              decoration: const InputDecoration(
                labelText: 'Interests (comma-separated)',
              ),
              textInputAction: TextInputAction.done,
            ),
            if (_profileError != null) ...[
              const SizedBox(height: AppSpacing.space12),
              StateView.error(errorMessage: _profileError),
            ],
            const SizedBox(height: AppSpacing.space16),
            FilledButton(
              onPressed: _saveProfileBusy ? null : _saveProfile,
              child: Text(_saveProfileBusy ? 'Saving…' : 'Save profile'),
            ),
          ],
        ),
      ],
    );
  }

  @override
  Widget build(BuildContext context) {
    return Scaffold(
      appBar: AppBar(title: const Text('Settings')),
      body: StudioContent(
        child: _loadBusy
            ? const StateView.loading(message: 'Loading settings')
            : _loadError != null
                ? StateView.error(errorMessage: _loadError, onRetry: _load)
                : SingleChildScrollView(
                    child: Column(
                    crossAxisAlignment: CrossAxisAlignment.stretch,
                    children: [
                      _buildHeader(),
                      const SizedBox(height: AppSpacing.space32),
                      _buildYouSection(),
                      const SizedBox(height: AppSpacing.space32),
                      _buildLearningSection(),
                      const SizedBox(height: AppSpacing.space32),
                      _sectionLabel('Session'),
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
                      _sectionLabel('Account & data'),
                      const SizedBox(height: AppSpacing.space8),
                      Container(
                        padding: const EdgeInsets.all(AppSpacing.space16),
                        decoration: BoxDecoration(
                          color: StatusColors.errorTint(0.08),
                          borderRadius: BorderRadius.circular(AppRadius.radiusMd),
                          border: Border.all(
                            color: StatusColors.error.withValues(alpha: 0.35),
                          ),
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
                              key: const Key('settings-delete-confirm'),
                              controller: _confirmController,
                              decoration: const InputDecoration(
                                labelText: 'Confirmation',
                              ),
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
                                  borderRadius:
                                      BorderRadius.circular(AppRadius.radiusSm),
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
                                backgroundColor:
                                    WidgetStateProperty.resolveWith((states) {
                                  if (states.contains(WidgetState.disabled)) {
                                    return AppColors.hairline;
                                  }
                                  if (states.contains(WidgetState.pressed)) {
                                    return StatusColors.error.withValues(alpha: 0.85);
                                  }
                                  return StatusColors.error;
                                }),
                              ),
                              onPressed: _deleteEnabled ? _deleteAccount : null,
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
      ),
    );
  }
}

class _ChangePasswordSheet extends StatefulWidget {
  const _ChangePasswordSheet({required this.changePassword});

  final Future<void> Function({
    required String currentPassword,
    required String newPassword,
  }) changePassword;

  @override
  State<_ChangePasswordSheet> createState() => _ChangePasswordSheetState();
}

class _ChangePasswordSheetState extends State<_ChangePasswordSheet> {
  final _currentController = TextEditingController();
  final _newController = TextEditingController();
  bool _busy = false;
  String? _error;

  @override
  void dispose() {
    _currentController.dispose();
    _newController.dispose();
    super.dispose();
  }

  Future<void> _submit() async {
    final current = _currentController.text;
    final newPass = _newController.text;
    if (current.length < 8 || current.length > 128) {
      setState(() => _error = 'Current password must be 8–128 characters.');
      return;
    }
    if (newPass.length < 8 || newPass.length > 128) {
      setState(() => _error = 'New password must be 8–128 characters.');
      return;
    }
    setState(() {
      _busy = true;
      _error = null;
    });
    try {
      await widget.changePassword(
        currentPassword: current,
        newPassword: newPass,
      );
      if (mounted) {
        Navigator.of(context).pop(true);
      }
    } on ApiException catch (e) {
      setState(() => _error = e.message);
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
    return SafeArea(
      child: Padding(
        padding: const EdgeInsets.all(AppSpacing.space24),
        child: Column(
          mainAxisSize: MainAxisSize.min,
          crossAxisAlignment: CrossAxisAlignment.stretch,
          children: [
            Text(
              'Change password',
              style: TextStyle(
                fontSize: AppTypography.titleSize,
                fontWeight: AppTypography.titleWeight,
                color: AppColors.ink,
              ),
            ),
            const SizedBox(height: AppSpacing.space16),
            TextField(
              controller: _currentController,
              decoration: const InputDecoration(labelText: 'Current password'),
              obscureText: true,
              textInputAction: TextInputAction.next,
            ),
            const SizedBox(height: AppSpacing.space12),
            TextField(
              controller: _newController,
              decoration: const InputDecoration(labelText: 'New password'),
              obscureText: true,
              textInputAction: TextInputAction.done,
              onSubmitted: (_) => _busy ? null : _submit(),
            ),
            if (_error != null) ...[
              const SizedBox(height: AppSpacing.space12),
              StateView.error(errorMessage: _error),
            ],
            const SizedBox(height: AppSpacing.space16),
            FilledButton(
              onPressed: _busy ? null : _submit,
              child: Text(_busy ? 'Saving…' : 'Update password'),
            ),
          ],
        ),
      ),
    );
  }
}