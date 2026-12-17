import 'package:flutter/material.dart';

import '../api/api_errors.dart';
import '../app_state.dart';
import '../theme/app_theme.dart';
import '../theme/tokens.dart';
import '../widgets/state_view.dart';
import 'account_screen.dart';
import 'history_screen.dart';
import 'practice_screen.dart';
import 'progress_screen.dart';
import 'scenarios_screen.dart';
import 'talk_screen.dart';
import 'week_screen.dart';
import 'words_screen.dart';

class TodayScreen extends StatefulWidget {
  const TodayScreen({super.key, required this.appState, this.embedded = false});

  final AppState appState;
  final bool embedded;

  @override
  State<TodayScreen> createState() => _TodayScreenState();
}

class _TodayScreenState extends State<TodayScreen> {
  static const double _contentMaxWidth = 640;

  bool _loading = true;
  String? _error;
  String? _actionError;
  Map<String, dynamic>? _plan;
  int? _busyId;

  @override
  void initState() {
    super.initState();
    _reload();
  }

  Future<void> _reload() async {
    setState(() {
      _loading = true;
      _error = null;
    });
    try {
      final plan = await widget.appState.api.getPlanToday();
      if (mounted) {
        setState(() {
          _plan = plan;
          _loading = false;
        });
      }
    } catch (e) {
      if (mounted) {
        setState(() {
          _loading = false;
          _error = e is ApiException ? e.message : 'Could not load today\'s plan.';
        });
      }
    }
  }

  Future<void> _skip(int itemId) async {
    setState(() {
      _busyId = itemId;
      _actionError = null;
    });
    try {
      await widget.appState.api.skipPlanItem(itemId);
      await _reload();
    } catch (e) {
      setState(() {
        _actionError = e is ApiException ? e.message : 'Could not skip item.';
      });
    } finally {
      setState(() => _busyId = null);
    }
  }

  Future<void> _accept(int itemId) async {
    setState(() {
      _busyId = itemId;
      _actionError = null;
    });
    try {
      await widget.appState.api.acceptPlanItem(itemId);
      await _reload();
    } catch (e) {
      setState(() {
        _actionError = e is ApiException ? e.message : 'Could not accept item.';
      });
    } finally {
      setState(() => _busyId = null);
    }
  }

  void _openPractice(String conceptId, int recommendationId) {
    Navigator.of(context).push(
      MaterialPageRoute<void>(
        builder: (_) => PracticeScreen(
          appState: widget.appState,
          conceptId: conceptId,
          recommendationId: recommendationId,
        ),
      ),
    );
  }

  void _openLexiconPractice(int lexiconItemId, int recommendationId) {
    Navigator.of(context).push(
      MaterialPageRoute<void>(
        builder: (_) => PracticeScreen(
          appState: widget.appState,
          lexiconItemId: lexiconItemId,
          recommendationId: recommendationId,
        ),
      ),
    );
  }

  void _push(Widget screen) {
    Navigator.of(context).push(MaterialPageRoute<void>(builder: (_) => screen));
  }

  String _greeting() {
    final hour = DateTime.now().hour;
    if (hour < 12) return 'Good morning';
    if (hour < 17) return 'Good afternoon';
    return 'Good evening';
  }

  String? _formatPlanDate(String? raw) {
    if (raw == null || raw.isEmpty) return null;
    final parsed = DateTime.tryParse(raw);
    if (parsed == null) return raw;
    const months = [
      'January',
      'February',
      'March',
      'April',
      'May',
      'June',
      'July',
      'August',
      'September',
      'October',
      'November',
      'December',
    ];
    return '${months[parsed.month - 1]} ${parsed.day}, ${parsed.year}';
  }

  @override
  Widget build(BuildContext context) {
    final items = _plan?['items'] as List<dynamic>? ?? [];
    final planItems = items.whereType<Map>().take(3).toList();
    final planDateRaw = _plan?['plan_date']?.toString();
    final planDateLabel = _formatPlanDate(planDateRaw);

    return Scaffold(
      backgroundColor: AppColors.canvas,
      appBar: widget.embedded
          ? null
          : AppBar(
              title: const Text('Today'),
            ),
      body: Align(
        alignment: Alignment.topCenter,
        child: ConstrainedBox(
          constraints: const BoxConstraints(maxWidth: _contentMaxWidth),
          child: ListView(
            padding: const EdgeInsets.fromLTRB(
              AppSpacing.space16,
              AppSpacing.space16,
              AppSpacing.space16,
              AppSpacing.space32,
            ),
            children: [
              _TodayHeader(
                embedded: widget.embedded,
                greeting: _greeting(),
                planDateLabel: planDateLabel,
                onLogout: () async {
                  await widget.appState.api.logout();
                  await widget.appState.signedOut();
                },
                onSettings: () => _push(AccountScreen(appState: widget.appState)),
              ),
              const SizedBox(height: AppSpacing.space24),
              if (_loading) const StateView.loading(message: 'Loading your plan'),
              if (_error != null)
                StateView.error(errorMessage: _error, onRetry: _reload),
              if (_actionError != null) ...[
                _InlineActionError(message: _actionError!),
                const SizedBox(height: AppSpacing.space16),
              ],
              if (!_loading && _error == null) ...[
                if (planItems.isEmpty)
                  StateView.empty(
                    emptyMessage: 'You\'re all caught up for today.',
                    emptyActionLabel: 'Start a Talk',
                    onEmptyAction: () => _push(TalkScreen(appState: widget.appState)),
                  )
                else
                  ...planItems.map((raw) => _PlanItemCard(
                        raw: raw,
                        busyId: _busyId,
                        onAccept: _accept,
                        onSkip: _skip,
                        onStartConversation: () => _push(TalkScreen(appState: widget.appState)),
                        onStartPractice: _openPractice,
                        onStartLexiconPractice: _openLexiconPractice,
                      )),
              ],
              const SizedBox(height: AppSpacing.space32),
              _ExploreLinks(onNavigate: _push, appState: widget.appState),
            ],
          ),
        ),
      ),
    );
  }
}

class _TodayHeader extends StatelessWidget {
  const _TodayHeader({
    required this.embedded,
    required this.greeting,
    required this.planDateLabel,
    required this.onLogout,
    required this.onSettings,
  });

  final bool embedded;
  final String greeting;
  final String? planDateLabel;
  final VoidCallback onLogout;
  final VoidCallback onSettings;

  @override
  Widget build(BuildContext context) {
    final titleStyle = TextStyle(
      fontSize: AppTypography.displaySize,
      fontWeight: AppTypography.displayWeight,
      color: AppColors.ink,
      height: AppTypography.lineHeight,
    );
    final subtitleStyle = TextStyle(
      fontSize: AppTypography.labelSize,
      fontWeight: AppTypography.labelWeight,
      color: AppColors.inkMuted,
      height: AppTypography.lineHeight,
    );

    return Row(
      crossAxisAlignment: CrossAxisAlignment.start,
      children: [
        Expanded(
          child: Column(
            crossAxisAlignment: CrossAxisAlignment.start,
            children: [
              Text(greeting, style: titleStyle),
              if (planDateLabel != null) ...[
                const SizedBox(height: AppSpacing.space4),
                Text(planDateLabel!, style: subtitleStyle),
              ] else if (!embedded) ...[
                const SizedBox(height: AppSpacing.space4),
                Text('Today', style: subtitleStyle),
              ],
            ],
          ),
        ),
        if (embedded)
          Row(
            mainAxisSize: MainAxisSize.min,
            children: [
              IconButton(
                tooltip: 'Settings',
                onPressed: onSettings,
                icon: const Icon(Icons.settings_outlined),
                color: AppColors.inkMuted,
                style: IconButton.styleFrom(
                  minimumSize: const Size(48, 48),
                ),
              ),
              TextButton(
                onPressed: onLogout,
                style: TextButton.styleFrom(
                  minimumSize: const Size(48, 48),
                  foregroundColor: AppColors.inkMuted,
                ),
                child: const Text('Log out'),
              ),
            ],
          ),
      ],
    );
  }
}

class _InlineActionError extends StatelessWidget {
  const _InlineActionError({required this.message});

  final String message;

  @override
  Widget build(BuildContext context) {
    return Container(
      width: double.infinity,
      padding: const EdgeInsets.all(AppSpacing.space12),
      decoration: BoxDecoration(
        color: StatusColors.errorTint(),
        borderRadius: BorderRadius.circular(AppRadius.radiusMd),
        border: Border.all(color: StatusColors.error.withValues(alpha: 0.35)),
      ),
      child: Row(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          const Icon(Icons.error_outline, color: StatusColors.error, size: 20),
          const SizedBox(width: AppSpacing.space8),
          Expanded(
            child: Text(
              message,
              style: TextStyle(
                fontSize: AppTypography.bodySize,
                color: AppColors.ink,
                height: AppTypography.lineHeight,
              ),
            ),
          ),
        ],
      ),
    );
  }
}

class _PlanItemCard extends StatelessWidget {
  const _PlanItemCard({
    required this.raw,
    required this.busyId,
    required this.onAccept,
    required this.onSkip,
    required this.onStartConversation,
    required this.onStartPractice,
    required this.onStartLexiconPractice,
  });

  final Map<dynamic, dynamic> raw;
  final int? busyId;
  final Future<void> Function(int itemId) onAccept;
  final Future<void> Function(int itemId) onSkip;
  final VoidCallback onStartConversation;
  final void Function(String conceptId, int recommendationId) onStartPractice;
  final void Function(int lexiconItemId, int recommendationId) onStartLexiconPractice;

  @override
  Widget build(BuildContext context) {
    final item = Map<String, dynamic>.from(raw);
    final id = item['id'] as int?;
    final title = item['title']?.toString() ?? '';
    final activity = item['activity']?.toString() ?? '';
    final estMin = item['est_min'];
    final status = item['status']?.toString() ?? '';
    final conceptId = item['concept_id']?.toString();
    final lexiconItemId = item['lexicon_item_id'] as int?;
    final reason = item['reason'];
    String? reasonText;
    if (reason is Map && reason['text'] is String) {
      reasonText = reason['text'] as String;
    }
    final practiceOk = activity == 'practice' && conceptId != null && conceptId.isNotEmpty;
    final lexiconPracticeOk = activity == 'lexicon' && lexiconItemId != null && id != null;
    final canStart =
        activity == 'conversation' || (practiceOk && id != null) || lexiconPracticeOk;
    final busy = id != null && busyId == id;
    final statusUi = _statusUi(status);
    final muted = status == 'skipped';

    return Padding(
      padding: const EdgeInsets.only(bottom: AppSpacing.space16),
      child: Opacity(
        opacity: muted ? 0.72 : 1,
        child: DecoratedBox(
          decoration: BoxDecoration(
            color: AppColors.surface,
            borderRadius: BorderRadius.circular(AppRadius.radiusLg),
            border: Border.all(color: AppColors.hairline),
            boxShadow: [
              BoxShadow(
                color: AppColors.ink.withValues(alpha: 0.04),
                blurRadius: 12,
                offset: const Offset(0, 4),
              ),
            ],
          ),
          child: Padding(
            padding: const EdgeInsets.all(AppSpacing.space16),
            child: Column(
              crossAxisAlignment: CrossAxisAlignment.stretch,
              children: [
                Row(
                  crossAxisAlignment: CrossAxisAlignment.start,
                  children: [
                    Expanded(
                      child: Text(
                        title,
                        style: TextStyle(
                          fontSize: AppTypography.titleSize,
                          fontWeight: AppTypography.titleWeight,
                          color: AppColors.ink,
                          height: AppTypography.lineHeight,
                        ),
                      ),
                    ),
                    const SizedBox(width: AppSpacing.space8),
                    _StatusBadge(statusUi: statusUi),
                  ],
                ),
                if (reasonText != null) ...[
                  const SizedBox(height: AppSpacing.space8),
                  Text(
                    reasonText,
                    style: AppTheme.quoteStyle(
                      color: AppColors.inkMuted,
                      fontSize: AppTypography.bodySize,
                    ),
                  ),
                ],
                const SizedBox(height: AppSpacing.space12),
                Wrap(
                  spacing: AppSpacing.space8,
                  runSpacing: AppSpacing.space8,
                  children: [
                    _MetaChip(
                      icon: Icons.schedule,
                      label: estMin != null ? '$estMin min' : '—',
                    ),
                    if (activity.isNotEmpty)
                      _MetaChip(
                        icon: Icons.category_outlined,
                        label: _activityLabel(activity),
                      ),
                  ],
                ),
                if (canStart) ...[
                  const SizedBox(height: AppSpacing.space16),
                  FilledButton(
                    onPressed: busy
                        ? null
                        : () {
                            if (activity == 'conversation') {
                              onStartConversation();
                            } else if (practiceOk && id != null) {
                              onStartPractice(conceptId, id);
                            } else if (lexiconPracticeOk) {
                              onStartLexiconPractice(lexiconItemId, id);
                            }
                          },
                    child: const Text('Start'),
                  ),
                ],
                if (status == 'open' || status == 'accepted') ...[
                  const SizedBox(height: AppSpacing.space8),
                  Row(
                    children: [
                      if (status == 'open' && id != null)
                        OutlinedButton(
                          onPressed: busy ? null : () => onAccept(id),
                          child: busy
                              ? SizedBox(
                                  width: 18,
                                  height: 18,
                                  child: CircularProgressIndicator(
                                    strokeWidth: 2,
                                    color: AppColors.accent,
                                  ),
                                )
                              : const Text('Accept'),
                        ),
                      const Spacer(),
                      if (id != null)
                        TextButton(
                          onPressed: busy ? null : () => onSkip(id),
                          style: TextButton.styleFrom(
                            minimumSize: const Size(48, 48),
                            foregroundColor: AppColors.inkMuted,
                          ),
                          child: const Text('Skip'),
                        ),
                    ],
                  ),
                ],
              ],
            ),
          ),
        ),
      ),
    );
  }

  static String _activityLabel(String activity) {
    if (activity.isEmpty) return activity;
    return activity[0].toUpperCase() + activity.substring(1);
  }
}

class _StatusUi {
  const _StatusUi({
    required this.icon,
    required this.label,
    required this.color,
    required this.background,
  });

  final IconData icon;
  final String label;
  final Color color;
  final Color background;
}

_StatusUi _statusUi(String status) {
  switch (status) {
    case 'accepted':
      return _StatusUi(
        icon: Icons.check_circle_outline,
        label: 'Accepted',
        color: StatusColors.positive,
        background: StatusColors.positiveTint(),
      );
    case 'skipped':
      return _StatusUi(
        icon: Icons.notifications_off_outlined,
        label: 'Skipped',
        color: AppColors.inkMuted,
        background: AppColors.surfaceRaised,
      );
    case 'open':
      return _StatusUi(
        icon: Icons.radio_button_unchecked,
        label: 'Open',
        color: StatusColors.info,
        background: StatusColors.infoTint(),
      );
    default:
      final label = status.isEmpty ? 'Unknown' : status;
      return _StatusUi(
        icon: Icons.help_outline,
        label: label,
        color: AppColors.inkMuted,
        background: AppColors.surfaceRaised,
      );
  }
}

class _StatusBadge extends StatelessWidget {
  const _StatusBadge({required this.statusUi});

  final _StatusUi statusUi;

  @override
  Widget build(BuildContext context) {
    return Semantics(
      label: statusUi.label,
      child: Container(
        padding: const EdgeInsets.symmetric(
          horizontal: AppSpacing.space8,
          vertical: AppSpacing.space4,
        ),
        decoration: BoxDecoration(
          color: statusUi.background,
          borderRadius: BorderRadius.circular(AppRadius.radiusPill),
        ),
        child: Row(
          mainAxisSize: MainAxisSize.min,
          children: [
            Icon(statusUi.icon, size: 16, color: statusUi.color),
            const SizedBox(width: AppSpacing.space4),
            Text(
              statusUi.label,
              style: TextStyle(
                fontSize: AppTypography.captionSize,
                fontWeight: AppTypography.labelWeight,
                color: statusUi.color,
                height: AppTypography.lineHeight,
              ),
            ),
          ],
        ),
      ),
    );
  }
}

class _MetaChip extends StatelessWidget {
  const _MetaChip({required this.icon, required this.label});

  final IconData icon;
  final String label;

  @override
  Widget build(BuildContext context) {
    return Container(
      padding: const EdgeInsets.symmetric(
        horizontal: AppSpacing.space8,
        vertical: AppSpacing.space4,
      ),
      decoration: BoxDecoration(
        color: AppColors.surfaceRaised,
        borderRadius: BorderRadius.circular(AppRadius.radiusPill),
      ),
      child: Row(
        mainAxisSize: MainAxisSize.min,
        children: [
          Icon(icon, size: 14, color: AppColors.inkMuted),
          const SizedBox(width: AppSpacing.space4),
          Text(
            label,
            style: TextStyle(
              fontSize: AppTypography.captionSize,
              fontWeight: AppTypography.labelWeight,
              color: AppColors.inkMuted,
              height: AppTypography.lineHeight,
            ),
          ),
        ],
      ),
    );
  }
}

class _ExploreLinks extends StatelessWidget {
  const _ExploreLinks({required this.onNavigate, required this.appState});

  final void Function(Widget screen) onNavigate;
  final AppState appState;

  @override
  Widget build(BuildContext context) {
    final labelStyle = TextStyle(
      fontSize: AppTypography.captionSize,
      fontWeight: AppTypography.labelWeight,
      color: AppColors.inkMuted,
      height: AppTypography.lineHeight,
      letterSpacing: 0.4,
    );

    return Column(
      crossAxisAlignment: CrossAxisAlignment.start,
      children: [
        Text('Explore', style: labelStyle),
        const SizedBox(height: AppSpacing.space8),
        Wrap(
          spacing: AppSpacing.space4,
          runSpacing: AppSpacing.space4,
          children: [
            _exploreLink('Words', () => onNavigate(WordsScreen(appState: appState))),
            _exploreLink('Scenarios', () => onNavigate(ScenariosScreen(appState: appState))),
            _exploreLink(
              'Timed talk',
              () => onNavigate(TalkScreen(appState: appState, timedTalk: true)),
            ),
            _exploreLink('Week', () => onNavigate(WeekScreen(appState: appState))),
            _exploreLink('History', () => onNavigate(HistoryScreen(appState: appState))),
            _exploreLink('Progress', () => onNavigate(ProgressScreen(appState: appState))),
            _exploreLink('Settings', () => onNavigate(AccountScreen(appState: appState))),
          ],
        ),
      ],
    );
  }

  Widget _exploreLink(String label, VoidCallback onTap) {
    return TextButton(
      onPressed: onTap,
      style: TextButton.styleFrom(
        minimumSize: const Size(48, 40),
        padding: const EdgeInsets.symmetric(horizontal: AppSpacing.space12),
        foregroundColor: AppColors.ink,
      ),
      child: Text(label),
    );
  }
}