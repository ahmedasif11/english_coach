import 'package:flutter/material.dart';

import '../api/api_errors.dart';
import '../app_state.dart';
import '../theme/app_theme.dart';
import '../theme/tokens.dart';
import '../widgets/state_view.dart';
import '../widgets/studio_parts.dart';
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
        padding: const EdgeInsets.fromLTRB(
          AppSpacing.space24 - 4,
          0,
          AppSpacing.space24 - 4,
          AppSpacing.space32,
        ),
        child: ListView(
          children: [
            _FilterBar(
              options: _statusOptions,
              selected: _statusFilter,
              onSelected: (value) {
                setState(() => _statusFilter = value);
                _reload();
              },
            ),
            const SizedBox(height: AppSpacing.space16),
            if (_loading) const StateView.loading(message: 'Loading'),
            if (_error != null)
              StateView.error(errorMessage: _error, onRetry: _reload),
            if (_actionError != null)
              StateView.error(errorMessage: _actionError),
            if (!_loading && _error == null) ...[
              if (_items.isEmpty)
                StateView.empty(
                  emptyMessage: _statusFilter.isEmpty
                      ? 'Words appear as Proposed after you finish a Talk and analysis completes. '
                          'Tap Keep on Review or here to move them to Learning.'
                      : 'No words in this list.',
                  emptyActionLabel: _statusFilter.isEmpty ? null : 'Show all',
                  onEmptyAction: _statusFilter.isEmpty
                      ? null
                      : () {
                          setState(() => _statusFilter = '');
                          _reload();
                        },
                )
              else
                for (var i = 0; i < _items.length; i++) _itemBlock(_items[i], first: i == 0),
            ],
          ],
        ),
      ),
    );
  }

  Widget _itemBlock(Map<String, dynamic> item, {required bool first}) {
    final id = (item['id'] as num?)?.toInt();
    final lemma = item['lemma']?.toString() ?? '';
    final status = item['status']?.toString() ?? '';
    final source = item['source']?.toString();
    final band = item['cefr_band']?.toString();
    final fsrsDue = item['fsrs_due']?.toString();
    final busy = id != null && _busyId == id;
    final practiceOk =
        status == 'learning' || status == 'used_unprompted' || status == 'established';
    final statusUi = _lexiconStatusUi(status);
    final meta = <String>[
      if (band != null && band.isNotEmpty) band,
      if (source != null && source.isNotEmpty) source,
      if (fsrsDue != null && fsrsDue.isNotEmpty) 'Due $fsrsDue',
    ].join(' · ');
    const compact = Size(88, 44);

    return RuledRow(
      topRule: first,
      padding: const EdgeInsets.symmetric(vertical: AppSpacing.space16),
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          Row(
            crossAxisAlignment: CrossAxisAlignment.baseline,
            textBaseline: TextBaseline.alphabetic,
            children: [
              Expanded(
                child: Text(lemma, style: AppTheme.serif(fontSize: 22)),
              ),
              const SizedBox(width: AppSpacing.space12),
              InlineStatus(
                icon: statusUi.icon,
                label: statusUi.label,
                color: statusUi.color,
                textSize: AppTypography.captionSize + 1,
              ),
            ],
          ),
          if (meta.isNotEmpty) ...[
            const SizedBox(height: AppSpacing.space4),
            Text(
              meta,
              style: const TextStyle(
                fontSize: AppTypography.labelSize,
                color: AppColors.inkMuted,
                height: AppTypography.lineHeight,
              ),
            ),
          ],
          if (status == 'proposed' && id != null) ...[
            const SizedBox(height: AppSpacing.space12),
            Row(
              children: [
                FilledButton(
                  style: FilledButton.styleFrom(minimumSize: compact),
                  onPressed: busy ? null : () => _keep(id),
                  child: Text(busy ? 'Working…' : 'Keep'),
                ),
                const SizedBox(width: AppSpacing.space8),
                OutlinedButton(
                  style: OutlinedButton.styleFrom(minimumSize: compact),
                  onPressed: busy ? null : () => _skip(id),
                  child: const Text('Skip'),
                ),
              ],
            ),
          ],
          if (practiceOk && id != null) ...[
            const SizedBox(height: AppSpacing.space4),
            TextButton(
              style: TextButton.styleFrom(
                padding: EdgeInsets.zero,
                minimumSize: const Size(48, 44),
                alignment: Alignment.centerLeft,
              ),
              onPressed: () => _practice(id),
              child: const Text('Practice this word'),
            ),
          ],
        ],
      ),
    );
  }
}

/// One-line status filter. The selected option is underlined, not boxed.
class _FilterBar extends StatelessWidget {
  const _FilterBar({
    required this.options,
    required this.selected,
    required this.onSelected,
  });

  final List<(String, String)> options;
  final String selected;
  final ValueChanged<String> onSelected;

  @override
  Widget build(BuildContext context) {
    return SingleChildScrollView(
      scrollDirection: Axis.horizontal,
      child: Row(
        children: [
          for (final opt in options)
            Semantics(
              button: true,
              selected: selected == opt.$1,
              label: opt.$2,
              child: InkWell(
                onTap: () => onSelected(opt.$1),
                child: Container(
                  constraints: const BoxConstraints(minHeight: 44),
                  padding: const EdgeInsets.only(right: AppSpacing.space16),
                  alignment: Alignment.center,
                  child: Container(
                    padding: const EdgeInsets.symmetric(vertical: 6),
                    decoration: BoxDecoration(
                      border: Border(
                        bottom: BorderSide(
                          color: selected == opt.$1
                              ? AppColors.accent
                              : Colors.transparent,
                          width: 2,
                        ),
                      ),
                    ),
                    child: Text(
                      opt.$2,
                      style: TextStyle(
                        fontSize: AppTypography.labelSize + 1,
                        fontWeight:
                            selected == opt.$1 ? FontWeight.w700 : FontWeight.w500,
                        color: selected == opt.$1
                            ? AppColors.ink
                            : AppColors.inkMuted,
                      ),
                    ),
                  ),
                ),
              ),
            ),
        ],
      ),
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