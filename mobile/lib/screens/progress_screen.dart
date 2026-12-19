import 'package:flutter/material.dart';

import '../api/api_errors.dart';
import '../app_state.dart';
import '../mastery_labels.dart';
import '../theme/app_theme.dart';
import '../theme/tokens.dart';
import '../widgets/state_view.dart';
import '../widgets/studio_parts.dart';
import 'account_screen.dart';
import 'history_screen.dart';
import 'week_screen.dart';
import 'words_screen.dart';

class ProgressScreen extends StatefulWidget {
  const ProgressScreen({super.key, required this.appState});

  final AppState appState;

  @override
  State<ProgressScreen> createState() => ProgressScreenState();
}

class ProgressScreenState extends State<ProgressScreen> {
  /// Reload mastery and metrics (e.g. when You tab is selected after analysis).
  void reload() => _load();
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
    final sessions = _metrics?['sessions'] as List<dynamic>? ?? [];
    final practiceMinutes = _metrics?['practice_minutes'];
    final masteryRows = _mastery
        .whereType<Map>()
        .map((m) => Map<String, dynamic>.from(m))
        .toList();
    final loaded = !_loading && _error == null;

    return Scaffold(
      backgroundColor: AppColors.canvas,
      body: SafeArea(
        bottom: false,
        child: RefreshIndicator(
          onRefresh: _load,
          color: AppColors.accent,
          child: SingleChildScrollView(
            physics: const AlwaysScrollableScrollPhysics(),
            child: StudioContent(
              padding: const EdgeInsets.fromLTRB(
                AppSpacing.space24 - 4,
                AppSpacing.space24,
                AppSpacing.space24 - 4,
                AppSpacing.space32,
              ),
              child: Column(
                crossAxisAlignment: CrossAxisAlignment.stretch,
                children: [
                  const ScreenHeading(title: 'You', size: 32),
                  const SizedBox(height: AppSpacing.space24),
                  if (loaded) ...[
                    _StatsStrip(
                      practiceMinutes: practiceMinutes,
                      sessions: sessions,
                    ),
                    const SizedBox(height: AppSpacing.space24),
                  ],
                  NavRow(
                    topRule: true,
                    title: 'History',
                    subtitle: 'Past sessions and reviews',
                    onTap: () => _push(HistoryScreen(appState: widget.appState)),
                  ),
                  NavRow(
                    title: 'Words',
                    subtitle: 'Lexicon and practice',
                    onTap: () => _push(WordsScreen(appState: widget.appState)),
                  ),
                  NavRow(
                    title: 'Week',
                    subtitle: 'Weekly summary',
                    onTap: () => _push(WeekScreen(appState: widget.appState)),
                  ),
                  const SizedBox(height: AppSpacing.space32),
                  if (_loading) const StateView.loading(message: 'Loading'),
                  if (_error != null)
                    StateView.error(errorMessage: _error, onRetry: _load),
                  if (loaded) ...[
                    Text(
                      'Mastery',
                      style: AppTheme.serif(fontSize: 22),
                    ),
                    const SizedBox(height: AppSpacing.space12),
                    if (masteryRows.isEmpty)
                      const StateView.empty(
                        emptyMessage: 'No concepts tracked yet.',
                      )
                    else
                      _MasteryGroups(rows: masteryRows),
                    if (sessions.whereType<Map>().isNotEmpty) ...[
                      const SizedBox(height: AppSpacing.space32),
                      _ActivityList(sessions: sessions),
                    ],
                  ],
                  const SizedBox(height: AppSpacing.space32 + AppSpacing.space16),
                  NavRow(
                    topRule: true,
                    title: 'Settings',
                    subtitle: 'Account and sign out',
                    onTap: () => _push(AccountScreen(appState: widget.appState)),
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

const _masteryOrder = ['needs_practice', 'improving', 'unassessed', 'mastered'];

class _MasteryGroups extends StatelessWidget {
  const _MasteryGroups({required this.rows});

  final List<Map<String, dynamic>> rows;

  @override
  Widget build(BuildContext context) {
    final byState = <String, List<Map<String, dynamic>>>{};
    for (final row in rows) {
      byState.putIfAbsent(row['state']?.toString() ?? '', () => []).add(row);
    }
    final keys = <String>[
      ..._masteryOrder.where(byState.containsKey),
      ...byState.keys.where((k) => !_masteryOrder.contains(k)),
    ];

    return Column(
      crossAxisAlignment: CrossAxisAlignment.stretch,
      children: [
        for (final key in keys) ...[
          Padding(
            padding: const EdgeInsets.only(top: AppSpacing.space12),
            child: Row(
              crossAxisAlignment: CrossAxisAlignment.center,
              children: [
                InlineStatus(
                  icon: _masteryStatusUi(key).icon,
                  label: masteryStateLabel(key),
                  color: _masteryStatusUi(key).color,
                  size: 18,
                  textSize: AppTypography.bodySize,
                ),
                const SizedBox(width: AppSpacing.space8),
                Text(
                  '${byState[key]!.length}',
                  style: const TextStyle(
                    fontSize: AppTypography.labelSize,
                    color: AppColors.inkMuted,
                  ),
                ),
              ],
            ),
          ),
          const SizedBox(height: AppSpacing.space4),
          for (var i = 0; i < byState[key]!.length; i++)
            _MasteryConceptRow(row: byState[key]![i], first: i == 0),
        ],
      ],
    );
  }
}

class _MasteryConceptRow extends StatelessWidget {
  const _MasteryConceptRow({required this.row, required this.first});

  final Map<String, dynamic> row;
  final bool first;

  @override
  Widget build(BuildContext context) {
    final title =
        row['title']?.toString() ?? row['concept_id']?.toString() ?? '';
    final regressed = row['regressed'] == true;
    final draft = row['card_reviewed'] == false;

    return RuledRow(
      topRule: first,
      padding: const EdgeInsets.symmetric(vertical: 10),
      child: Row(
        children: [
          Expanded(
            child: Text(
              title,
              style: const TextStyle(
                fontSize: AppTypography.bodySize,
                color: AppColors.ink,
                height: AppTypography.lineHeight,
              ),
            ),
          ),
          if (regressed || draft) ...[
            const SizedBox(width: AppSpacing.space12),
            Wrap(
              spacing: AppSpacing.space12,
              children: [
                if (regressed)
                  const InlineStatus(
                    icon: Icons.trending_down,
                    label: 'Regressed',
                    color: StatusColors.attention,
                    size: 15,
                    textSize: AppTypography.captionSize,
                  ),
                if (draft)
                  const InlineStatus(
                    icon: Icons.edit_note_outlined,
                    label: 'Draft card',
                    color: AppColors.inkMuted,
                    size: 15,
                    textSize: AppTypography.captionSize,
                  ),
              ],
            ),
          ],
        ],
      ),
    );
  }
}

class _StatsStrip extends StatelessWidget {
  const _StatsStrip({
    required this.practiceMinutes,
    required this.sessions,
  });

  final dynamic practiceMinutes;
  final List<dynamic> sessions;

  @override
  Widget build(BuildContext context) {
    final sessionMaps =
        sessions.whereType<Map>().map((m) => Map<String, dynamic>.from(m)).toList();
    double? avgErrors;
    var sum = 0.0;
    var n = 0;
    for (final row in sessionMaps) {
      final e = row['errors_per_100w'];
      if (e is num) {
        sum += e.toDouble();
        n++;
      }
    }
    if (n > 0) avgErrors = sum / n;

    return Column(
      crossAxisAlignment: CrossAxisAlignment.start,
      children: [
        const GroupLabel('Last 30 days'),
        const SizedBox(height: AppSpacing.space12),
        Row(
          crossAxisAlignment: CrossAxisAlignment.start,
          children: [
            _Figure(value: '${practiceMinutes ?? 0}', unit: 'min', label: 'Practice'),
            _Figure(
              value: '${sessionMaps.length}',
              label: 'Session days',
            ),
            if (avgErrors != null)
              _Figure(
                value: avgErrors.toStringAsFixed(1),
                label: 'Errors / 100 words',
              ),
          ],
        ),
      ],
    );
  }
}

class _Figure extends StatelessWidget {
  const _Figure({required this.value, required this.label, this.unit});

  final String value;
  final String label;
  final String? unit;

  @override
  Widget build(BuildContext context) {
    return Expanded(
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          Text.rich(
            TextSpan(
              text: value,
              style: AppTheme.serif(fontSize: 28, fontWeight: FontWeight.w500),
              children: [
                if (unit != null)
                  TextSpan(
                    text: ' $unit',
                    style: const TextStyle(
                      fontSize: AppTypography.labelSize,
                      fontWeight: FontWeight.w400,
                      color: AppColors.inkMuted,
                    ),
                  ),
              ],
            ),
          ),
          Text(
            label,
            style: const TextStyle(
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

class _ActivityList extends StatelessWidget {
  const _ActivityList({required this.sessions});

  final List<dynamic> sessions;

  @override
  Widget build(BuildContext context) {
    final rows =
        sessions.whereType<Map>().map((m) => Map<String, dynamic>.from(m)).toList();
    var maxWords = 1;
    for (final row in rows) {
      final w = row['words'];
      if (w is num && w.toInt() > maxWords) maxWords = w.toInt();
    }
    return Column(
      crossAxisAlignment: CrossAxisAlignment.stretch,
      children: [
        const GroupLabel('Recent days'),
        const SizedBox(height: AppSpacing.space12),
        ...rows.take(14).map((row) => _SessionTrendRow(row: row, maxWords: maxWords)),
      ],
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
            width: 84,
            child: Text(
              date,
              style: const TextStyle(
                fontSize: AppTypography.captionSize,
                color: AppColors.inkMuted,
                height: AppTypography.lineHeight,
              ),
            ),
          ),
          Expanded(
            child: ClipRRect(
              borderRadius: BorderRadius.circular(2),
              child: LinearProgressIndicator(
                value: fraction,
                minHeight: 6,
                backgroundColor: AppColors.surfaceRaised,
                color: AppColors.accent.withValues(alpha: 0.6),
              ),
            ),
          ),
          const SizedBox(width: AppSpacing.space12),
          Text(
            '$words w · ${minutes}m · $errors e',
            style: const TextStyle(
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
