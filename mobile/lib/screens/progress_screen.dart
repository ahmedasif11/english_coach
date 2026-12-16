import 'package:flutter/material.dart';

import '../api/api_errors.dart';
import '../app_state.dart';
import '../mastery_labels.dart';
import '../theme/tokens.dart';
import '../widgets/state_view.dart';
import 'account_screen.dart';
import 'history_screen.dart';
import 'week_screen.dart';
import 'words_screen.dart';

class ProgressScreen extends StatefulWidget {
  const ProgressScreen({super.key, required this.appState});

  final AppState appState;

  @override
  State<ProgressScreen> createState() => _ProgressScreenState();
}

class _ProgressScreenState extends State<ProgressScreen> {
  bool _loading = true;
  String? _error;
  List<dynamic> _mastery = [];
  Map<String, dynamic>? _metrics;

  @override
  void initState() {
    super.initState();
    _load();
  }

  Future<void> _load() async {
    setState(() {
      _loading = true;
      _error = null;
    });
    try {
      final results = await Future.wait([
        widget.appState.api.getLearnerMastery(),
        widget.appState.api.getLearnerMetrics(range: '30d'),
      ]);
      if (mounted) {
        setState(() {
          _mastery = results[0] as List<dynamic>;
          _metrics = Map<String, dynamic>.from(results[1] as Map);
          _loading = false;
        });
      }
    } catch (e) {
      if (mounted) {
        setState(() {
          _loading = false;
          _error = e is ApiException ? e.message : 'Could not load progress.';
        });
      }
    }
  }

  void _push(Widget screen) {
    Navigator.of(context).push(
      MaterialPageRoute<void>(builder: (_) => screen),
    );
  }

  @override
  Widget build(BuildContext context) {
    final theme = Theme.of(context);
    final sessions = _metrics?['sessions'] as List<dynamic>? ?? [];
    final practiceMinutes = _metrics?['practice_minutes'];
    final masteryRows = _mastery.whereType<Map>().toList();

    return Scaffold(
      appBar: AppBar(title: const Text('You')),
      body: StudioContent(
        child: ListView(
          children: [
            if (_loading) const StateView.loading(message: 'Loading'),
            if (_error != null)
              StateView.error(errorMessage: _error, onRetry: _load),
            if (!_loading && _error == null) ...[
              Text(
                'Mastery overview',
                style: theme.textTheme.titleMedium?.copyWith(
                  color: AppColors.inkMuted,
                  fontWeight: AppTypography.labelWeight,
                ),
              ),
              const SizedBox(height: AppSpacing.space12),
              if (masteryRows.isEmpty)
                StateView.empty(
                  emptyMessage: 'No concepts tracked yet.',
                  emptyActionLabel: 'Reload',
                  onEmptyAction: _load,
                )
              else
                ...masteryRows.map((raw) {
                  final row = Map<String, dynamic>.from(raw);
                  return Padding(
                    padding: const EdgeInsets.only(bottom: AppSpacing.space8),
                    child: _MasteryConceptRow(row: row),
                  );
                }),
              const SizedBox(height: AppSpacing.space24),
              Text(
                'Last 30 days',
                style: theme.textTheme.titleMedium?.copyWith(
                  color: AppColors.inkMuted,
                  fontWeight: AppTypography.labelWeight,
                ),
              ),
              const SizedBox(height: AppSpacing.space12),
              _MetricsSummary(
                practiceMinutes: practiceMinutes,
                sessions: sessions,
              ),
              const SizedBox(height: AppSpacing.space24),
              Text(
                'Explore',
                style: theme.textTheme.titleMedium?.copyWith(
                  color: AppColors.inkMuted,
                  fontWeight: AppTypography.labelWeight,
                ),
              ),
              const SizedBox(height: AppSpacing.space8),
              _HubNavTile(
                icon: Icons.history_outlined,
                label: 'History',
                subtitle: 'Past sessions and reviews',
                onTap: () => _push(HistoryScreen(appState: widget.appState)),
              ),
              _HubNavTile(
                icon: Icons.menu_book_outlined,
                label: 'Words',
                subtitle: 'Lexicon and practice',
                onTap: () => _push(WordsScreen(appState: widget.appState)),
              ),
              _HubNavTile(
                icon: Icons.calendar_view_week_outlined,
                label: 'Week',
                subtitle: 'Weekly summary',
                onTap: () => _push(WeekScreen(appState: widget.appState)),
              ),
              _HubNavTile(
                icon: Icons.settings_outlined,
                label: 'Settings',
                subtitle: 'Account and sign out',
                onTap: () => _push(AccountScreen(appState: widget.appState)),
              ),
            ],
          ],
        ),
      ),
    );
  }
}

class _MasteryConceptRow extends StatelessWidget {
  const _MasteryConceptRow({required this.row});

  final Map<String, dynamic> row;

  @override
  Widget build(BuildContext context) {
    final theme = Theme.of(context);
    final title =
        row['title']?.toString() ?? row['concept_id']?.toString() ?? '';
    final stateKey = row['state']?.toString() ?? '';
    final stateLabel = masteryStateLabel(stateKey);
    final statusUi = _masteryStatusUi(stateKey);
    final regressed = row['regressed'] == true;
    final draft = row['card_reviewed'] == false;

    return Material(
      color: AppColors.surface,
      shape: RoundedRectangleBorder(
        borderRadius: BorderRadius.circular(AppRadius.radiusMd),
        side: const BorderSide(color: AppColors.hairline),
      ),
      child: Padding(
        padding: const EdgeInsets.all(AppSpacing.space16),
        child: Column(
          crossAxisAlignment: CrossAxisAlignment.start,
          children: [
            Text(
              title,
              style: theme.textTheme.titleMedium?.copyWith(
                color: AppColors.ink,
                fontWeight: AppTypography.titleWeight,
              ),
            ),
            const SizedBox(height: AppSpacing.space12),
            Row(
              children: [
                Icon(statusUi.icon, size: 18, color: statusUi.color),
                const SizedBox(width: AppSpacing.space8),
                Text(
                  stateLabel,
                  style: TextStyle(
                    fontSize: AppTypography.labelSize,
                    fontWeight: AppTypography.labelWeight,
                    color: statusUi.color,
                    height: AppTypography.lineHeight,
                  ),
                ),
              ],
            ),
            if (regressed || draft) ...[
              const SizedBox(height: AppSpacing.space8),
              Wrap(
                spacing: AppSpacing.space12,
                runSpacing: AppSpacing.space4,
                children: [
                  if (regressed) _SubtleFlag(
                    icon: Icons.trending_down,
                    label: 'Regressed',
                    color: StatusColors.attention,
                  ),
                  if (draft)
                    _SubtleFlag(
                      icon: Icons.edit_note_outlined,
                      label: 'Draft card',
                      color: AppColors.inkMuted,
                    ),
                ],
              ),
            ],
          ],
        ),
      ),
    );
  }
}

class _SubtleFlag extends StatelessWidget {
  const _SubtleFlag({
    required this.icon,
    required this.label,
    required this.color,
  });

  final IconData icon;
  final String label;
  final Color color;

  @override
  Widget build(BuildContext context) {
    return Row(
      mainAxisSize: MainAxisSize.min,
      children: [
        Icon(icon, size: 16, color: color.withValues(alpha: 0.85)),
        const SizedBox(width: AppSpacing.space4),
        Text(
          label,
          style: TextStyle(
            fontSize: AppTypography.captionSize,
            color: color.withValues(alpha: 0.85),
            height: AppTypography.lineHeight,
          ),
        ),
      ],
    );
  }
}

class _MetricsSummary extends StatelessWidget {
  const _MetricsSummary({
    required this.practiceMinutes,
    required this.sessions,
  });

  final dynamic practiceMinutes;
  final List<dynamic> sessions;

  @override
  Widget build(BuildContext context) {
    final theme = Theme.of(context);
    final sessionMaps = sessions.whereType<Map>().map((m) => Map<String, dynamic>.from(m)).toList();
    final sessionCount = sessionMaps.length;
    double? avgErrors;
    if (sessionMaps.isNotEmpty) {
      var sum = 0.0;
      var n = 0;
      for (final row in sessionMaps) {
        final e = row['errors_per_100w'];
        if (e is num) {
          sum += e.toDouble();
          n++;
        }
      }
      if (n > 0) {
        avgErrors = sum / n;
      }
    }

    return Column(
      crossAxisAlignment: CrossAxisAlignment.stretch,
      children: [
        Wrap(
          spacing: AppSpacing.space8,
          runSpacing: AppSpacing.space8,
          children: [
            _StatBlock(
              icon: Icons.timer_outlined,
              label: 'Practice',
              value: '${practiceMinutes ?? 0} min',
            ),
            _StatBlock(
              icon: Icons.forum_outlined,
              label: 'Session days',
              value: '$sessionCount',
            ),
            if (avgErrors != null)
              _StatBlock(
                icon: Icons.rate_review_outlined,
                label: 'Avg errors / 100w',
                value: avgErrors.toStringAsFixed(1),
              ),
          ],
        ),
        if (sessionMaps.isEmpty) ...[
          const SizedBox(height: AppSpacing.space12),
          StateView.empty(
            emptyMessage: 'No conversation days recorded yet.',
          ),
        ] else ...[
          const SizedBox(height: AppSpacing.space16),
          Text(
            'Activity',
            style: theme.textTheme.labelLarge?.copyWith(color: AppColors.inkMuted),
          ),
          const SizedBox(height: AppSpacing.space8),
          ...sessionMaps.take(14).map((row) => _SessionTrendRow(row: row, maxWords: _maxWords(sessionMaps))),
        ],
      ],
    );
  }

  static int _maxWords(List<Map<String, dynamic>> rows) {
    var max = 1;
    for (final row in rows) {
      final w = row['words'];
      if (w is num && w.toInt() > max) {
        max = w.toInt();
      }
    }
    return max;
  }
}

class _StatBlock extends StatelessWidget {
  const _StatBlock({
    required this.icon,
    required this.label,
    required this.value,
  });

  final IconData icon;
  final String label;
  final String value;

  @override
  Widget build(BuildContext context) {
    return Container(
      constraints: const BoxConstraints(minWidth: 120),
      padding: const EdgeInsets.all(AppSpacing.space12),
      decoration: BoxDecoration(
        color: AppColors.surfaceRaised,
        borderRadius: BorderRadius.circular(AppRadius.radiusMd),
        border: Border.all(color: AppColors.hairline),
      ),
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          Row(
            children: [
              Icon(icon, size: 18, color: AppColors.accent),
              const SizedBox(width: AppSpacing.space8),
              Expanded(
                child: Text(
                  label,
                  style: TextStyle(
                    fontSize: AppTypography.captionSize,
                    color: AppColors.inkMuted,
                    height: AppTypography.lineHeight,
                  ),
                ),
              ),
            ],
          ),
          const SizedBox(height: AppSpacing.space4),
          Text(
            value,
            style: TextStyle(
              fontSize: AppTypography.bodySize,
              fontWeight: AppTypography.titleWeight,
              color: AppColors.ink,
              height: AppTypography.lineHeight,
            ),
          ),
        ],
      ),
    );
  }
}

class _SessionTrendRow extends StatelessWidget {
  const _SessionTrendRow({required this.row, required this.maxWords});

  final Map<String, dynamic> row;
  final int maxWords;

  @override
  Widget build(BuildContext context) {
    final date = row['date']?.toString() ?? '';
    final words = row['words'] is num ? (row['words'] as num).toInt() : 0;
    final minutes = row['minutes']?.toString() ?? '—';
    final errors = row['errors_per_100w']?.toString() ?? '—';
    final fraction = (words / maxWords).clamp(0.0, 1.0);

    return Padding(
      padding: const EdgeInsets.only(bottom: AppSpacing.space8),
      child: Row(
        children: [
          SizedBox(
            width: 88,
            child: Text(
              date,
              style: TextStyle(
                fontSize: AppTypography.captionSize,
                color: AppColors.inkMuted,
                height: AppTypography.lineHeight,
              ),
            ),
          ),
          Expanded(
            child: ClipRRect(
              borderRadius: BorderRadius.circular(AppRadius.radiusSm),
              child: LinearProgressIndicator(
                value: fraction,
                minHeight: 8,
                backgroundColor: AppColors.hairline,
                color: AppColors.accent.withValues(alpha: 0.55),
              ),
            ),
          ),
          const SizedBox(width: AppSpacing.space8),
          Text(
            '$words w · ${minutes}m · $errors e',
            style: TextStyle(
              fontSize: AppTypography.captionSize,
              color: AppColors.inkMuted,
              height: AppTypography.lineHeight,
            ),
          ),
        ],
      ),
    );
  }
}

class _HubNavTile extends StatelessWidget {
  const _HubNavTile({
    required this.icon,
    required this.label,
    required this.subtitle,
    required this.onTap,
  });

  final IconData icon;
  final String label;
  final String subtitle;
  final VoidCallback onTap;

  @override
  Widget build(BuildContext context) {
    return Padding(
      padding: const EdgeInsets.only(bottom: AppSpacing.space8),
      child: Material(
        color: AppColors.surface,
        shape: RoundedRectangleBorder(
          borderRadius: BorderRadius.circular(AppRadius.radiusMd),
          side: const BorderSide(color: AppColors.hairline),
        ),
        clipBehavior: Clip.antiAlias,
        child: InkWell(
          onTap: onTap,
          child: ConstrainedBox(
            constraints: const BoxConstraints(minHeight: 48),
            child: Padding(
              padding: const EdgeInsets.symmetric(
                horizontal: AppSpacing.space16,
                vertical: AppSpacing.space12,
              ),
              child: Row(
                children: [
                  Icon(icon, color: AppColors.accent),
                  const SizedBox(width: AppSpacing.space16),
                  Expanded(
                    child: Column(
                      crossAxisAlignment: CrossAxisAlignment.start,
                      children: [
                        Text(
                          label,
                          style: TextStyle(
                            fontSize: AppTypography.bodySize,
                            fontWeight: AppTypography.titleWeight,
                            color: AppColors.ink,
                            height: AppTypography.lineHeight,
                          ),
                        ),
                        Text(
                          subtitle,
                          style: TextStyle(
                            fontSize: AppTypography.captionSize,
                            color: AppColors.inkMuted,
                            height: AppTypography.lineHeight,
                          ),
                        ),
                      ],
                    ),
                  ),
                  Icon(
                    Icons.chevron_right,
                    color: AppColors.inkMuted.withValues(alpha: 0.7),
                  ),
                ],
              ),
            ),
          ),
        ),
      ),
    );
  }
}

class _MasteryStatusUi {
  const _MasteryStatusUi({required this.icon, required this.color});

  final IconData icon;
  final Color color;
}

_MasteryStatusUi _masteryStatusUi(String stateKey) {
  switch (stateKey) {
    case 'mastered':
      return const _MasteryStatusUi(
        icon: Icons.check_circle_outline,
        color: StatusColors.positive,
      );
    case 'improving':
      return const _MasteryStatusUi(
        icon: Icons.trending_up,
        color: StatusColors.info,
      );
    case 'needs_practice':
      return const _MasteryStatusUi(
        icon: Icons.school_outlined,
        color: StatusColors.attention,
      );
    default:
      return const _MasteryStatusUi(
        icon: Icons.help_outline,
        color: AppColors.inkMuted,
      );
  }
}