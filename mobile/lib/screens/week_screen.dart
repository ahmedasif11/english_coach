import 'package:flutter/material.dart';

import '../api/api_errors.dart';
import '../app_state.dart';
import '../theme/app_theme.dart';
import '../theme/tokens.dart';
import '../widgets/state_view.dart';

class WeekScreen extends StatefulWidget {
  const WeekScreen({super.key, required this.appState});

  final AppState appState;

  @override
  State<WeekScreen> createState() => _WeekScreenState();
}

class _WeekScreenState extends State<WeekScreen> {
  final _weekStartController = TextEditingController();
  bool _loading = true;
  String? _error;
  Map<String, dynamic>? _summary;

  @override
  void initState() {
    super.initState();
    _reload();
  }

  @override
  void dispose() {
    _weekStartController.dispose();
    super.dispose();
  }

  Future<void> _reload() async {
    setState(() {
      _loading = true;
      _error = null;
    });
    try {
      final start = _weekStartController.text.trim();
      final summary = await widget.appState.api.getWeeklySummary(
        weekStart: start.isEmpty ? null : start,
      );
      if (mounted) {
        setState(() {
          _summary = summary;
          _loading = false;
        });
      }
    } catch (e) {
      if (mounted) {
        setState(() {
          _loading = false;
          _error = e is ApiException ? e.message : 'Could not load weekly summary.';
        });
      }
    }
  }

  @override
  Widget build(BuildContext context) {
    final facts = _summary?['facts'] is Map
        ? Map<String, dynamic>.from(_summary!['facts'] as Map)
        : null;
    final prose = _summary?['prose']?.toString() ?? '';
    final proseEmpty = prose.trim().isEmpty;
    final weekStart = _summary?['week_start']?.toString();
    final proseSource = _summary?['prose_source']?.toString();

    return Scaffold(
      appBar: AppBar(title: const Text('Week')),
      body: StudioContent(
        child: ListView(
          children: [
            TextField(
              controller: _weekStartController,
              decoration: const InputDecoration(
                labelText: 'Week start (optional, YYYY-MM-DD)',
              ),
              onSubmitted: (_) => _reload(),
            ),
            const SizedBox(height: AppSpacing.space12),
            Align(
              alignment: Alignment.centerLeft,
              child: FilledButton.icon(
                onPressed: _reload,
                icon: const Icon(Icons.refresh_outlined),
                label: const Text('Load week'),
              ),
            ),
            const SizedBox(height: AppSpacing.space24),
            if (_loading) const StateView.loading(message: 'Loading'),
            if (_error != null)
              StateView.error(errorMessage: _error, onRetry: _reload),
            if (!_loading && _error == null && _summary != null) ...[
              if (weekStart != null && weekStart.isNotEmpty)
                Text(
                  _formatWeekHeading(weekStart),
                  style: TextStyle(
                    fontSize: AppTypography.titleSize,
                    fontWeight: AppTypography.titleWeight,
                    color: AppColors.ink,
                    height: AppTypography.lineHeight,
                  ),
                ),
              const SizedBox(height: AppSpacing.space24),
              if (!proseEmpty)
                Container(
                  width: double.infinity,
                  padding: const EdgeInsets.all(AppSpacing.space16),
                  decoration: BoxDecoration(
                    color: AppColors.surface,
                    borderRadius: BorderRadius.circular(AppRadius.radiusMd),
                    border: Border.all(color: AppColors.hairline),
                  ),
                  child: Column(
                    crossAxisAlignment: CrossAxisAlignment.start,
                    children: [
                      Text(prose, style: AppTheme.quoteStyle()),
                      if (proseSource != null && proseSource.isNotEmpty) ...[
                        const SizedBox(height: AppSpacing.space12),
                        Row(
                          children: [
                            Icon(
                              Icons.info_outline,
                              size: 16,
                              color: AppColors.inkMuted,
                            ),
                            const SizedBox(width: AppSpacing.space4),
                            Text(
                              'Summary source: $proseSource',
                              style: TextStyle(
                                fontSize: AppTypography.captionSize,
                                color: AppColors.inkMuted,
                                height: AppTypography.lineHeight,
                              ),
                            ),
                          ],
                        ),
                      ],
                    ],
                  ),
                )
              else
                StateView.empty(
                  emptyMessage: 'No summary prose for this week yet.',
                ),
              const SizedBox(height: AppSpacing.space24),
              Text(
                'Facts',
                style: TextStyle(
                  fontSize: AppTypography.labelSize,
                  fontWeight: AppTypography.labelWeight,
                  color: AppColors.inkMuted,
                  height: AppTypography.lineHeight,
                ),
              ),
              const SizedBox(height: AppSpacing.space8),
              if (facts != null)
                Material(
                  color: AppColors.surfaceRaised,
                  shape: RoundedRectangleBorder(
                    borderRadius: BorderRadius.circular(AppRadius.radiusMd),
                    side: const BorderSide(color: AppColors.hairline),
                  ),
                  child: Padding(
                    padding: const EdgeInsets.all(AppSpacing.space16),
                    child: Column(
                      crossAxisAlignment: CrossAxisAlignment.stretch,
                      children: [
                        _FactLine(
                          icon: Icons.timer_outlined,
                          label: 'Minutes',
                          value: '${facts['minutes'] ?? '—'}',
                        ),
                        _FactLine(
                          icon: Icons.forum_outlined,
                          label: 'Sessions',
                          value: '${facts['sessions'] ?? '—'}',
                        ),
                        _FactLine(
                          icon: Icons.text_fields_outlined,
                          label: 'Words',
                          value: '${facts['words'] ?? '—'}',
                        ),
                        if (facts['lexicon_kept'] is Map)
                          _FactLine(
                            icon: Icons.bookmark_added_outlined,
                            label: 'Words kept',
                            value: '${(facts['lexicon_kept'] as Map)['count'] ?? '—'}',
                          ),
                        if (facts['lexicon_established'] is Map)
                          _FactLine(
                            icon: Icons.verified_outlined,
                            label: 'Words established',
                            value:
                                '${(facts['lexicon_established'] as Map)['count'] ?? '—'}',
                          ),
                        if (facts['top_grammar_category'] is Map) ...[
                          Builder(
                            builder: (context) {
                              final top = facts['top_grammar_category'] as Map;
                              return _FactLine(
                                icon: Icons.category_outlined,
                                label: 'Top grammar focus',
                                value: '${top['category_id']} (${top['count']})',
                              );
                            },
                          ),
                        ],
                        if (facts['next_focus'] is Map) ...[
                          const SizedBox(height: AppSpacing.space8),
                          Builder(
                            builder: (context) {
                              final nf = facts['next_focus'] as Map;
                              return Column(
                                crossAxisAlignment: CrossAxisAlignment.start,
                                children: [
                                  Row(
                                    children: [
                                      Icon(
                                        Icons.arrow_forward_outlined,
                                        size: 18,
                                        color: AppColors.accent,
                                      ),
                                      const SizedBox(width: AppSpacing.space8),
                                      Text(
                                        'Next focus',
                                        style: TextStyle(
                                          fontSize: AppTypography.labelSize,
                                          fontWeight: AppTypography.labelWeight,
                                          color: AppColors.ink,
                                          height: AppTypography.lineHeight,
                                        ),
                                      ),
                                    ],
                                  ),
                                  const SizedBox(height: AppSpacing.space4),
                                  Text(
                                    '${nf['title']} — ${nf['reason']}',
                                    style: TextStyle(
                                      fontSize: AppTypography.bodySize,
                                      color: AppColors.inkMuted,
                                      height: AppTypography.lineHeight,
                                    ),
                                  ),
                                ],
                              );
                            },
                          ),
                        ],
                      ],
                    ),
                  ),
                ),
            ],
          ],
        ),
      ),
    );
  }

  static String _formatWeekHeading(String weekStart) {
    try {
      final dt = DateTime.parse(weekStart);
      const months = [
        'Jan',
        'Feb',
        'Mar',
        'Apr',
        'May',
        'Jun',
        'Jul',
        'Aug',
        'Sep',
        'Oct',
        'Nov',
        'Dec',
      ];
      return 'Week of ${months[dt.month - 1]} ${dt.day}, ${dt.year}';
    } catch (_) {
      return 'Week of $weekStart';
    }
  }
}

class _FactLine extends StatelessWidget {
  const _FactLine({
    required this.icon,
    required this.label,
    required this.value,
  });

  final IconData icon;
  final String label;
  final String value;

  @override
  Widget build(BuildContext context) {
    return Padding(
      padding: const EdgeInsets.only(bottom: AppSpacing.space8),
      child: Row(
        children: [
          Icon(icon, size: 18, color: AppColors.accent),
          const SizedBox(width: AppSpacing.space12),
          Expanded(
            child: Text(
              label,
              style: TextStyle(
                fontSize: AppTypography.labelSize,
                color: AppColors.inkMuted,
                height: AppTypography.lineHeight,
              ),
            ),
          ),
          Text(
            value,
            style: TextStyle(
              fontSize: AppTypography.labelSize,
              fontWeight: AppTypography.labelWeight,
              color: AppColors.ink,
              height: AppTypography.lineHeight,
            ),
          ),
        ],
      ),
    );
  }
}