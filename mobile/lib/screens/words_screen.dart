import 'package:flutter/material.dart';

import '../api/api_errors.dart';
import '../app_state.dart';
import '../theme/tokens.dart';
import '../widgets/state_view.dart';
import 'practice_screen.dart';

class WordsScreen extends StatefulWidget {
  const WordsScreen({super.key, required this.appState});

  final AppState appState;

  @override
  State<WordsScreen> createState() => _WordsScreenState();
}

class _WordsScreenState extends State<WordsScreen> {
  static const _statusOptions = [
    ('', 'All'),
    ('proposed', 'Proposed'),
    ('learning', 'Learning'),
    ('used_unprompted', 'Used unprompted'),
    ('established', 'Established'),
    ('skipped', 'Skipped'),
  ];

  String _statusFilter = '';
  bool _loading = true;
  String? _error;
  String? _actionError;
  List<Map<String, dynamic>> _items = [];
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
      final raw = await widget.appState.api.listLexicon(
        status: _statusFilter.isEmpty ? null : _statusFilter,
      );
      if (mounted) {
        setState(() {
          _items = raw.whereType<Map>().map((m) => Map<String, dynamic>.from(m)).toList();
          _loading = false;
        });
      }
    } catch (e) {
      if (mounted) {
        setState(() {
          _loading = false;
          _error = e is ApiException ? e.message : 'Could not load words.';
        });
      }
    }
  }

  Future<void> _keep(int itemId) async {
    setState(() {
      _busyId = itemId;
      _actionError = null;
    });
    try {
      await widget.appState.api.keepLexiconItem(itemId);
      await _reload();
    } catch (e) {
      setState(() {
        _actionError = e is ApiException ? e.message : 'Could not keep word.';
      });
    } finally {
      setState(() => _busyId = null);
    }
  }

  Future<void> _skip(int itemId) async {
    setState(() {
      _busyId = itemId;
      _actionError = null;
    });
    try {
      await widget.appState.api.skipLexiconItem(itemId);
      await _reload();
    } catch (e) {
      setState(() {
        _actionError = e is ApiException ? e.message : 'Could not skip word.';
      });
    } finally {
      setState(() => _busyId = null);
    }
  }

  void _practice(int itemId) {
    Navigator.of(context).push(
      MaterialPageRoute<void>(
        builder: (_) => PracticeScreen(
          appState: widget.appState,
          lexiconItemId: itemId,
        ),
      ),
    );
  }

  @override
  Widget build(BuildContext context) {
    return Scaffold(
      appBar: AppBar(title: const Text('Words')),
      body: StudioContent(
        child: ListView(
          children: [
            Text(
              'Filter by status',
              style: TextStyle(
                fontSize: AppTypography.labelSize,
                fontWeight: AppTypography.labelWeight,
                color: AppColors.inkMuted,
                height: AppTypography.lineHeight,
              ),
            ),
            const SizedBox(height: AppSpacing.space8),
            Wrap(
              spacing: AppSpacing.space8,
              runSpacing: AppSpacing.space8,
              children: _statusOptions.map((opt) {
                final selected = _statusFilter == opt.$1;
                return FilterChip(
                  label: Text(opt.$2),
                  selected: selected,
                  onSelected: (_) {
                    setState(() => _statusFilter = opt.$1);
                    _reload();
                  },
                  showCheckmark: true,
                  checkmarkColor: AppColors.onAccent,
                  selectedColor: AppColors.accent.withValues(alpha: 0.18),
                  labelStyle: TextStyle(
                    fontSize: AppTypography.labelSize,
                    color: selected ? AppColors.accent : AppColors.ink,
                    fontWeight: selected ? FontWeight.w600 : AppTypography.labelWeight,
                  ),
                  side: BorderSide(
                    color: selected ? AppColors.accent : AppColors.hairline,
                  ),
                );
              }).toList(),
            ),
            const SizedBox(height: AppSpacing.space24),
            if (_loading) const StateView.loading(message: 'Loading'),
            if (_error != null)
              StateView.error(errorMessage: _error, onRetry: _reload),
            if (_actionError != null)
              StateView.error(errorMessage: _actionError),
            if (!_loading && _error == null) ...[
              if (_items.isEmpty)
                StateView.empty(
                  emptyMessage: 'No words in this list.',
                  emptyActionLabel: 'Show all',
                  onEmptyAction: () {
                    setState(() => _statusFilter = '');
                    _reload();
                  },
                )
              else
                ..._items.map(_itemBlock),
            ],
          ],
        ),
      ),
    );
  }

  Widget _itemBlock(Map<String, dynamic> item) {
    final id = item['id'] as int?;
    final lemma = item['lemma']?.toString() ?? '';
    final status = item['status']?.toString() ?? '';
    final source = item['source']?.toString();
    final band = item['cefr_band']?.toString();
    final fsrsDue = item['fsrs_due']?.toString();
    final busy = id != null && _busyId == id;
    final practiceOk =
        status == 'learning' || status == 'used_unprompted' || status == 'established';
    final statusUi = _lexiconStatusUi(status);

    return Padding(
      padding: const EdgeInsets.only(bottom: AppSpacing.space12),
      child: Material(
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
                lemma,
                style: TextStyle(
                  fontSize: AppTypography.bodySize + 2,
                  fontWeight: AppTypography.titleWeight,
                  color: AppColors.ink,
                  height: AppTypography.lineHeight,
                ),
              ),
              const SizedBox(height: AppSpacing.space12),
              Row(
                children: [
                  Icon(statusUi.icon, size: 18, color: statusUi.color),
                  const SizedBox(width: AppSpacing.space8),
                  Text(
                    statusUi.label,
                    style: TextStyle(
                      fontSize: AppTypography.labelSize,
                      fontWeight: AppTypography.labelWeight,
                      color: statusUi.color,
                      height: AppTypography.lineHeight,
                    ),
                  ),
                ],
              ),
              if ((band != null && band.isNotEmpty) ||
                  (source != null && source.isNotEmpty) ||
                  (fsrsDue != null && fsrsDue.isNotEmpty)) ...[
                const SizedBox(height: AppSpacing.space8),
                Wrap(
                  spacing: AppSpacing.space8,
                  runSpacing: AppSpacing.space4,
                  children: [
                    if (band != null && band.isNotEmpty) _MetaLabel(icon: Icons.school_outlined, text: band),
                    if (source != null && source.isNotEmpty)
                      _MetaLabel(icon: Icons.source_outlined, text: source),
                    if (fsrsDue != null && fsrsDue.isNotEmpty)
                      _MetaLabel(icon: Icons.event_outlined, text: 'Due $fsrsDue'),
                  ],
                ),
              ],
              if (status == 'proposed' && id != null) ...[
                const SizedBox(height: AppSpacing.space16),
                Row(
                  children: [
                    Expanded(
                      child: FilledButton.icon(
                        onPressed: busy ? null : () => _keep(id),
                        icon: const Icon(Icons.bookmark_add_outlined),
                        label: Text(busy ? 'Working…' : 'Keep'),
                      ),
                    ),
                    const SizedBox(width: AppSpacing.space12),
                    Expanded(
                      child: OutlinedButton.icon(
                        onPressed: busy ? null : () => _skip(id),
                        icon: const Icon(Icons.skip_next_outlined),
                        label: const Text('Skip'),
                      ),
                    ),
                  ],
                ),
              ],
              if (practiceOk && id != null)
                Align(
                  alignment: Alignment.centerLeft,
                  child: TextButton.icon(
                    onPressed: () => _practice(id),
                    icon: const Icon(Icons.play_circle_outline),
                    label: const Text('Practice this word'),
                  ),
                ),
            ],
          ),
        ),
      ),
    );
  }
}

class _MetaLabel extends StatelessWidget {
  const _MetaLabel({required this.icon, required this.text});

  final IconData icon;
  final String text;

  @override
  Widget build(BuildContext context) {
    return Row(
      mainAxisSize: MainAxisSize.min,
      children: [
        Icon(icon, size: 14, color: AppColors.inkMuted),
        const SizedBox(width: AppSpacing.space4),
        Text(
          text,
          style: TextStyle(
            fontSize: AppTypography.captionSize,
            color: AppColors.inkMuted,
            height: AppTypography.lineHeight,
          ),
        ),
      ],
    );
  }
}

class _LexiconStatusUi {
  const _LexiconStatusUi({
    required this.label,
    required this.icon,
    required this.color,
  });

  final String label;
  final IconData icon;
  final Color color;
}

_LexiconStatusUi _lexiconStatusUi(String status) {
  switch (status) {
    case 'proposed':
      return const _LexiconStatusUi(
        label: 'Proposed',
        icon: Icons.lightbulb_outline,
        color: StatusColors.info,
      );
    case 'learning':
      return const _LexiconStatusUi(
        label: 'Learning',
        icon: Icons.auto_stories_outlined,
        color: StatusColors.attention,
      );
    case 'used_unprompted':
      return const _LexiconStatusUi(
        label: 'Used unprompted',
        icon: Icons.record_voice_over_outlined,
        color: StatusColors.info,
      );
    case 'established':
      return const _LexiconStatusUi(
        label: 'Established',
        icon: Icons.verified_outlined,
        color: StatusColors.positive,
      );
    case 'skipped':
      return const _LexiconStatusUi(
        label: 'Skipped',
        icon: Icons.remove_circle_outline,
        color: AppColors.inkMuted,
      );
    default:
      return _LexiconStatusUi(
        label: status.isEmpty ? 'Unknown' : status,
        icon: Icons.label_outline,
        color: AppColors.inkMuted,
      );
  }
}