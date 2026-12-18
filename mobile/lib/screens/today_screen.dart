import 'package:flutter/material.dart';

import '../api/api_errors.dart';
import '../app_state.dart';
import '../theme/app_theme.dart';
import '../theme/tokens.dart';
import '../widgets/state_view.dart';
import '../widgets/studio_parts.dart';
import 'practice_screen.dart';
import 'talk_screen.dart';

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
    const weekdays = [
      'Monday',
      'Tuesday',
      'Wednesday',
      'Thursday',
      'Friday',
      'Saturday',
      'Sunday',
    ];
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
    return '${weekdays[parsed.weekday - 1]}, ${months[parsed.month - 1]} ${parsed.day}';
  }

  @override
  Widget build(BuildContext context) {
    final items = _plan?['items'] as List<dynamic>? ?? [];
    final planItems = items.whereType<Map>().take(3).toList();
    final planDateLabel = _formatPlanDate(_plan?['plan_date']?.toString());
    final leadIndex = planItems.indexWhere(
      (m) => _PlanItemRow.isStartable(m) && m['status']?.toString() != 'skipped',
    );
    var totalMin = 0;
    for (final m in planItems) {
      final v = m['est_min'];
      if (v is num && m['status']?.toString() != 'skipped') totalMin += v.toInt();
    }

    return Scaffold(
      backgroundColor: AppColors.canvas,
      appBar: widget.embedded
          ? null
          : AppBar(
              title: const Text('Today'),
            ),
      body: SafeArea(
        bottom: false,
        child: Align(
          alignment: Alignment.topCenter,
          child: ConstrainedBox(
            constraints: const BoxConstraints(maxWidth: _contentMaxWidth),
            child: ListView(
              padding: const EdgeInsets.fromLTRB(
                AppSpacing.space24 - 4,
                AppSpacing.space24,
                AppSpacing.space24 - 4,
                AppSpacing.space32,
              ),
              children: [
                ScreenHeading(
                  eyebrow: planDateLabel,
                  title: _greeting(),
                  size: 32,
                ),
                const SizedBox(height: AppSpacing.space32),
                if (_loading) const StateView.loading(message: 'Loading your plan'),
                if (_error != null)
                  StateView.error(errorMessage: _error, onRetry: _reload),
                if (_actionError != null) ...[
                  StateView.error(errorMessage: _actionError),
                  const SizedBox(height: AppSpacing.space16),
                ],
                if (!_loading && _error == null) ...[
                  if (planItems.isEmpty)
                    StateView.empty(
                      emptyMessage: 'You\'re all caught up for today.',
                      emptyActionLabel: 'Start a Talk',
                      onEmptyAction: () => _push(TalkScreen(appState: widget.appState)),
                    )
                  else ...[
                    GroupLabel(
                      'Today\'s plan',
                      trailing: totalMin > 0 ? '$totalMin min' : null,
                    ),
                    const SizedBox(height: AppSpacing.space8),
                    for (var i = 0; i < planItems.length; i++)
                      _PlanItemRow(
                        index: i + 1,
                        raw: planItems[i],
                        lead: i == leadIndex,
                        busyId: _busyId,
                        onAccept: _accept,
                        onSkip: _skip,
                        onStartConversation: () =>
                            _push(TalkScreen(appState: widget.appState)),
                        onStartPractice: _openPractice,
                        onStartLexiconPractice: _openLexiconPractice,
                      ),
                  ],
                ],
              ],
            ),
          ),
        ),
      ),
    );
  }
}

class _PlanItemRow extends StatelessWidget {
  const _PlanItemRow({
    required this.index,
    required this.raw,
    required this.lead,
    required this.busyId,
    required this.onAccept,
    required this.onSkip,
    required this.onStartConversation,
    required this.onStartPractice,
    required this.onStartLexiconPractice,
  });

  final int index;
  final Map<dynamic, dynamic> raw;
  final bool lead;
  final int? busyId;
  final Future<void> Function(int itemId) onAccept;
  final Future<void> Function(int itemId) onSkip;
  final VoidCallback onStartConversation;
  final void Function(String conceptId, int recommendationId) onStartPractice;
  final void Function(int lexiconItemId, int recommendationId) onStartLexiconPractice;

  /// Whether the item has something the Start button can open.
  static bool isStartable(Map<dynamic, dynamic> raw) {
    final activity = raw['activity']?.toString() ?? '';
    final id = raw['id'];
    final conceptId = raw['concept_id']?.toString();
    final lexiconItemId = raw['lexicon_item_id'];
    final practiceOk =
        activity == 'practice' && conceptId != null && conceptId.isNotEmpty;
    final lexiconOk = activity == 'lexicon' && lexiconItemId is int && id is int;
    return activity == 'conversation' || (practiceOk && id is int) || lexiconOk;
  }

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
    final canStart = isStartable(raw);
    final busy = id != null && busyId == id;
    final skipped = status == 'skipped';
    final showStatus = status != 'open';
    final statusUi = _statusUi(status);

    final meta = <String>[
      if (estMin != null) '$estMin min',
      if (activity.isNotEmpty) _activityLabel(activity),
    ].join(' · ');

    void start() {
      if (activity == 'conversation') {
        onStartConversation();
      } else if (activity == 'practice' &&
          conceptId != null &&
          conceptId.isNotEmpty &&
          id != null) {
        onStartPractice(conceptId, id);
      } else if (activity == 'lexicon' && lexiconItemId != null && id != null) {
        onStartLexiconPractice(lexiconItemId, id);
      }
    }

    final startStyle = ButtonStyle(
      minimumSize: WidgetStateProperty.all(const Size(88, 44)),
    );

    return RuledRow(
      topRule: index == 1,
      padding: const EdgeInsets.symmetric(vertical: AppSpacing.space16),
      child: Opacity(
        opacity: skipped ? 0.6 : 1,
        child: Row(
          crossAxisAlignment: CrossAxisAlignment.start,
          children: [
            SizedBox(
              width: 30,
              child: Text(
                '$index',
                style: AppTheme.serif(
                  fontSize: 22,
                  fontWeight: FontWeight.w400,
                  color: lead ? AppColors.accent : AppColors.inkMuted,
                ),
              ),
            ),
            Expanded(
              child: Column(
                crossAxisAlignment: CrossAxisAlignment.start,
                children: [
                  Text(
                    title,
                    style: AppTheme.serif(fontSize: 20, height: 1.3),
                  ),
                  if (reasonText != null) ...[
                    const SizedBox(height: AppSpacing.space4),
                    Text(
                      reasonText,
                      style: AppTheme.quoteStyle(
                        color: AppColors.inkMuted,
                        fontSize: 15,
                      ),
                    ),
                  ],
                  const SizedBox(height: AppSpacing.space8),
                  Wrap(
                    spacing: AppSpacing.space12,
                    runSpacing: AppSpacing.space4,
                    crossAxisAlignment: WrapCrossAlignment.center,
                    children: [
                      if (meta.isNotEmpty)
                        Text(
                          meta,
                          style: const TextStyle(
                            fontSize: AppTypography.labelSize,
                            color: AppColors.inkMuted,
                            height: AppTypography.lineHeight,
                          ),
                        ),
                      if (showStatus)
                        InlineStatus(
                          icon: statusUi.icon,
                          label: statusUi.label,
                          color: statusUi.color,
                        ),
                    ],
                  ),
                  if (canStart || status == 'open' || status == 'accepted') ...[
                    const SizedBox(height: AppSpacing.space12),
                    Wrap(
                      spacing: AppSpacing.space8,
                      runSpacing: AppSpacing.space8,
                      crossAxisAlignment: WrapCrossAlignment.center,
                      children: [
                        if (canStart && lead)
                          FilledButton(
                            style: startStyle,
                            onPressed: busy ? null : start,
                            child: const Text('Start'),
                          )
                        else if (canStart)
                          OutlinedButton(
                            style: startStyle,
                            onPressed: busy ? null : start,
                            child: const Text('Start'),
                          ),
                        if (status == 'open' && id != null)
                          OutlinedButton(
                            style: startStyle,
                            onPressed: busy ? null : () => onAccept(id),
                            child: busy
                                ? const SizedBox(
                                    width: 18,
                                    height: 18,
                                    child: CircularProgressIndicator(
                                      strokeWidth: 2,
                                      color: AppColors.accent,
                                    ),
                                  )
                                : const Text('Accept'),
                          ),
                        if ((status == 'open' || status == 'accepted') && id != null)
                          TextButton(
                            onPressed: busy ? null : () => onSkip(id),
                            style: TextButton.styleFrom(
                              minimumSize: const Size(48, 44),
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
          ],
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
  });

  final IconData icon;
  final String label;
  final Color color;
}

_StatusUi _statusUi(String status) {
  switch (status) {
    case 'accepted':
      return const _StatusUi(
        icon: Icons.check_circle_outline,
        label: 'Accepted',
        color: StatusColors.positive,
      );
    case 'skipped':
      return const _StatusUi(
        icon: Icons.remove_circle_outline,
        label: 'Skipped',
        color: AppColors.inkMuted,
      );
    case 'open':
      return const _StatusUi(
        icon: Icons.radio_button_unchecked,
        label: 'Open',
        color: StatusColors.info,
      );
    default:
      return _StatusUi(
        icon: Icons.help_outline,
        label: status.isEmpty ? 'Unknown' : status,
        color: AppColors.inkMuted,
      );
  }
}
