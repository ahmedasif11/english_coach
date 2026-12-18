import 'package:flutter/material.dart';

import '../api/api_errors.dart';
import '../app_state.dart';
import '../theme/app_theme.dart';
import '../theme/tokens.dart';
import '../widgets/state_view.dart';
import '../widgets/studio_parts.dart';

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
              decoration: InputDecoration(
                labelText: 'Week start (optional, YYYY-MM-DD)',
                suffixIcon: IconButton(
                  tooltip: 'Load week',
                  icon: const Icon(Icons.refresh_outlined),
                  onPressed: _reload,
                ),
              ),
              textInputAction: TextInputAction.done,
              onSubmitted: (_) => _reload(),
            ),
            const SizedBox(height: AppSpacing.space24),
            if (_loading) const StateView.loading(message: 'Loading'),
            if (_error != null)
              StateView.error(errorMessage: _error, onRetry: _reload),
            if (!_loading && _error == null && _summary != null) ...[
              if (weekStart != null && weekStart.isNotEmpty)
                Text(
                  _formatWeekHeading(weekStart),
                  style: AppTheme.serif(fontSize: 26),
                ),
              const SizedBox(height: AppSpacing.space16),
              if (!proseEmpty)
                Container(
                  width: double.infinity,
                  padding: const EdgeInsets.only(left: AppSpacing.space16),
                  decoration: const BoxDecoration(
                    border: Border(
                      left: BorderSide(color: AppColors.accent, width: 3),
                    ),
                  ),
                  child: Column(
                    crossAxisAlignment: CrossAxisAlignment.start,
                    children: [
                      Text(
                        prose,
                        style: AppTheme.quoteStyle(fontSize: 18).copyWith(height: 1.5),
                      ),
                      if (proseSource != null && proseSource.isNotEmpty) ...[
                        const SizedBox(height: AppSpacing.space8),
                        Text(
                          'Summary source: $proseSource',
                          style: const TextStyle(
                            fontSize: AppTypography.captionSize,
                            color: AppColors.inkMuted,
                            height: AppTypography.lineHeight,
                          ),
                        ),
                      ],
                    ],
                  ),
                )
              else
                const StateView.empty(
                  emptyMessage: 'No summary prose for this week yet.',
                ),
              const SizedBox(height: AppSpacing.space32),
              const GroupLabel('Facts'),
              const SizedBox(height: AppSpacing.space8),
              if (facts != null) ...[
                _FactLine(
                  first: true,
                  label: 'Minutes',
                  value: '${facts['minutes'] ?? '—'}',
                ),
                _FactLine(
                  label: 'Sessions',
                  value: '${facts['sessions'] ?? '—'}',
                ),
                _FactLine(
                  label: 'Words',
                  value: '${facts['words'] ?? '—'}',
                ),
                if (facts['lexicon_kept'] is Map)
                  _FactLine(
                    label: 'Words kept',
                    value: '${(facts['lexicon_kept'] as Map)['count'] ?? '—'}',
                  ),
                if (facts['lexicon_established'] is Map)
                  _FactLine(
                    label: 'Words established',
                    value: '${(facts['lexicon_established'] as Map)['count'] ?? '—'}',
                  ),
                if (facts['top_grammar_category'] is Map)
                  _FactLine(
                    label: 'Top grammar focus',
                    value:
                        '${(facts['top_grammar_category'] as Map)['category_id']} (${(facts['top_grammar_category'] as Map)['count']})',
                  ),
                if (facts['next_focus'] is Map) ...[
                  const SizedBox(height: AppSpacing.space24),
                  const GroupLabel('Next focus'),
                  const SizedBox(height: AppSpacing.space4),
                  Text(
                    '${(facts['next_focus'] as Map)['title']} — ${(facts['next_focus'] as Map)['reason']}',
                    style: AppTheme.serif(
                      fontSize: 18,
                      fontWeight: FontWeight.w400,
                      height: 1.4,
                    ),
                  ),
                ],
              ],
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
    required this.label,
    required this.value,
    this.first = false,
  });

  final String label;
  final String value;
  final bool first;

  @override
  Widget build(BuildContext context) {
    return RuledRow(
      topRule: first,
      padding: const EdgeInsets.symmetric(vertical: 12),
      child: Row(
        crossAxisAlignment: CrossAxisAlignment.baseline,
        textBaseline: TextBaseline.alphabetic,
        children: [
          Expanded(
            child: Text(
              label,
              style: const TextStyle(
                fontSize: AppTypography.bodySize,
                color: AppColors.inkMuted,
                height: AppTypography.lineHeight,
              ),
            ),
          ),
          Text(value, style: AppTheme.serif(fontSize: 20, fontWeight: FontWeight.w500)),
        ],
      ),
    );
  }
}
